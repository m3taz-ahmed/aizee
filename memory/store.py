#!/usr/bin/env python3
"""Temporal memory store with episodic/semantic/fact layers."""

from __future__ import annotations

import contextlib
import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any, ClassVar

import config
from runtime.repository import (
    BaseRepository,  # LAYERING NOTE: memory->runtime cross-layer dep; tracked for refactor
)

from . import provenance
from .hybrid import HybridSearcher
from .schema_contract import verify_schema_integrity
from .vector import VectorMemory

logger = logging.getLogger(__name__)

# Identity keys that must NOT be set via caller metadata (from mem0).
# These are security-sensitive: allowing callers to set them via metadata
# enables tenant-scoping attacks where malicious metadata places memories
# into unauthorized scopes.
_IDENTITY_KEYS: frozenset[str] = frozenset({
    "user_id", "agent_id", "run_id", "session_id", "tenant_id", "actor_id",
})

# ---------------------------------------------------------------------------
# Integrity (OWASP ASI06 - Memory Poisoning defense)
# ---------------------------------------------------------------------------
# Every memory entry is signed with HMAC-SHA256 over a canonical representation
# of its core content. The signing key is derived from the AIZEE_INTEGRITY_KEY
# environment variable when present, otherwise from a per-root key file
# (state/integrity.key) generated on first use. Signing is additive: legacy
# entries without a signature are still loaded, just flagged as "unsigned".

_INTEGRITY_KEY_ENV = "AIZEE_INTEGRITY_KEY"
_INTEGRITY_KEY_RELATIVE = Path("state") / "integrity.key"


def _integrity_canonical(
    content: str,
    kind: str,
    source: str,
    meta: str,
    created_at: str,
) -> str:
    """Build the canonical, deterministic signing payload for a memory entry."""
    return json.dumps(
        {
            "content": content,
            "kind": kind,
            "source": source,
            "meta": meta,
            "created_at": created_at,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _sign_memory(
    content: str,
    kind: str,
    source: str,
    meta: str,
    created_at: str,
    key: str,
) -> str:
    """Compute the HMAC-SHA256 integrity signature for a memory entry."""
    payload = _integrity_canonical(content, kind, source, meta, created_at).encode("utf-8")
    return hmac.new(key.encode("utf-8"), payload, sha256).hexdigest()


def _deterministic_id(
    content: str,
    kind: str,
    source: str = "",
    user_id: str | None = None,
    agent_id: str | None = None,
    session_id: str | None = None,
    bank: str = "global",
) -> str:
    """WS-F W1: Generate a deterministic ID from content hash.

    Uses SHA-256 of (kind, source, tenant ids, bank, content) to produce a
    stable ID. Tenant ids are part of the hash so user B re-adding user A's
    content gets a distinct row (no cross-tenant collision / stale valid_to
    return). The default ``global`` bank is hashed as empty so pre-bank IDs
    stay stable.
    """
    bank_key = "" if bank == "global" else bank
    h = sha256(f"{kind}|{source}|{user_id or ''}|{agent_id or ''}|{session_id or ''}|{bank_key}|{content}".encode()).hexdigest()[:16]
    return f"mem_{h}"


def _extract_facts(content: str) -> list[str]:
    """WS-F W3: Extract simple facts from content.

    Extracts sentences that look like factual statements (contain a verb
    and a subject). This is a lightweight heuristic - not a full NLP
    pipeline. Returns a list of fact strings.
    """
    # Split into sentences
    sentences = re.split(r"[.!?]+", content)
    facts: list[str] = []
    # Simple heuristic: sentences with 5+ words that contain a copula or
    # common verbs are likely factual statements
    _verbs = {"is", "are", "was", "were", "has", "have", "uses",
              "requires", "depends", "contains", "includes", "supports"}
    for s in sentences:
        s = s.strip()
        if len(s.split()) < 5:
            continue
        words = set(s.lower().split())
        if words & _verbs:
            facts.append(s)
    return facts


def _strip_identity_keys(metadata: dict[str, Any]) -> dict[str, Any]:
    """Remove identity keys from caller metadata (from mem0 security pattern).

    Prevents tenant-scoping attacks where malicious metadata could place
    memories into unauthorized scopes. Identity keys must be passed as
    explicit parameters, not buried in metadata.
    """
    return {k: v for k, v in metadata.items() if k not in _IDENTITY_KEYS}


@dataclass
class Memory:
    id: str
    kind: str  # episodic | semantic | factual | procedural
    content: str
    source: str
    meta: str
    created_at: str
    valid_from: str
    valid_to: str | None
    integrity_sig: str | None = None  # HMAC-SHA256 over canonical content
    integrity: str = "unsigned"  # ok | tampered | unsigned
    pinned: bool = False  # pinned entries are exempt from decay/purge
    deleted_at: str | None = None  # soft-delete tombstone (ISO-8601)
    bank: str = "global"  # memory bank namespace (hindsight-style isolation)


@dataclass
class ReflectResult:
    """Outcome of ``MemoryStore.reflect`` — hindsight-style synthesized recall.

    Attributes:
        query: The question asked.
        bank: Bank scope the reflect ran against (None = all banks).
        answer: Synthesized answer text (extractive or LLM-generated).
        supporting: Ranked memories the answer was built from.
        synthesized: True when an ``llm_fn`` produced the answer; False for
            the deterministic extractive fallback.
    """

    query: str
    bank: str | None
    answer: str
    supporting: list[Memory] = field(default_factory=list)
    synthesized: bool = False


class _DecayHelper:
    """Decay-scoring helpers extracted from MemoryStore (CODE-03)."""

    _decay_table_sql: ClassVar[list[str]] = [
        """
        CREATE TABLE IF NOT EXISTS memory_decay (
            mem_id TEXT PRIMARY KEY,
            decay_score REAL NOT NULL DEFAULT 1.0,
            last_accessed TEXT NOT NULL,
            access_count INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (mem_id) REFERENCES memories(id) ON DELETE CASCADE
        )
        """,
    ]

    def __init__(self, store: MemoryStore) -> None:
        self._store = store

    def _ensure_decay_table(self) -> None:
        """Create the decay table if it doesn't exist (W5)."""
        with self._store._conn() as conn:
            for sql in self._decay_table_sql:
                conn.execute(sql)

    def record_access(self, mem_id: str) -> None:
        """WS-F W5: Record an access event for decay scoring.

        Updates the decay table: increments access count and updates
        last_accessed timestamp. Creates the row if it doesn't exist.
        No-op when ``memory.decay_enabled`` is false in settings.
        """
        if not self._store.decay_active():
            return
        self._ensure_decay_table()
        now = datetime.now(timezone.utc).isoformat()
        with self._store._conn() as conn:
            conn.execute(
                """
                INSERT INTO memory_decay (mem_id, decay_score, last_accessed, access_count)
                VALUES (?, 1.0, ?, 1)
                ON CONFLICT(mem_id) DO UPDATE SET
                    access_count = access_count + 1,
                    last_accessed = ?,
                    decay_score = MIN(1.0, decay_score + 0.1)
                """,
                (mem_id, now, now),
            )

    def get_decay_score(self, mem_id: str) -> float:
        """WS-F W5: Get the decay score for a memory (0.0-1.0).

        Returns 1.0 if no decay tracking exists (new or untracked memory).
        """
        self._ensure_decay_table()
        with self._store._conn() as conn:
            row = conn.execute(
                "SELECT decay_score FROM memory_decay WHERE mem_id = ?",
                (mem_id,),
            ).fetchone()
        return float(row["decay_score"]) if row else 1.0

    def apply_decay(self, decay_rate: float = 0.01) -> int:
        """WS-F W5: Apply time-based decay to all tracked memories.

        Reduces decay_score by decay_rate for all memories. Memories that
        haven't been accessed recently decay faster. Returns the number
        of memories updated. No-op (returns 0) when ``memory.decay_enabled``
        is false in settings.
        """
        if not self._store.decay_active():
            return 0
        self._ensure_decay_table()
        with self._store._conn() as conn:
            cur = conn.execute(
                """
                UPDATE memory_decay
                SET decay_score = MAX(0.0, decay_score - ?)
                WHERE decay_score > 0.0
                """,
                (decay_rate,),
            )
            return cur.rowcount


class _SearchHelper:
    """Search helpers extracted from MemoryStore (CODE-03)."""

    _MAX_FTS_TOKEN_LEN: int = 64

    def __init__(self, store: MemoryStore) -> None:
        self._store = store

    def _fts_query(self, query: str) -> str:
        """Sanitize a query for FTS5 MATCH by quoting each token.

        Escapes double quotes, removes FTS5 boolean operators and wildcards,
        and caps token length to avoid injection and long queries.
        Returns "" when nothing searchable remains (callers must skip MATCH).
        """
        tokens = query.split()
        if not tokens:
            return ""
        sanitized = []
        for token in tokens:
            token = re.sub(r'["*()\-]', "", token)
            token = re.sub(r"\b(AND|OR|NOT)\b", "", token, flags=re.IGNORECASE)
            token = token[: self._MAX_FTS_TOKEN_LEN]
            if token:
                sanitized.append(f'"{token}"')
        return " ".join(sanitized)

    def search(
        self,
        query: str,
        kind: str | None = None,
        limit: int = 10,
        bank: str | None = None,
    ) -> list[Memory]:
        """Search memory using FTS5 and optional kind/bank filter; excludes invalidated memories."""
        q = self._fts_query(query)
        if not q:
            return []
        now = datetime.now(timezone.utc).isoformat()
        conditions = [
            "memories_fts MATCH ?",
            "(m.valid_to IS NULL OR m.valid_to > ?)",
            "m.deleted_at IS NULL",
        ]
        params: list[Any] = [q, now]
        if kind:
            conditions.append("m.kind = ?")
            params.append(kind)
        if bank:
            conditions.append("m.bank = ?")
            params.append(bank)
        where = " AND ".join(conditions)
        with self._store._conn() as conn:
            rows = conn.execute(
                f"""
                SELECT m.* FROM memories m
                JOIN memories_fts fts ON m.rowid = fts.rowid
                WHERE {where}
                ORDER BY m.pinned DESC, rank
                LIMIT ?
                """,
                (*params, limit),
            ).fetchall()
        return [self._store._row_to_memory(row) for row in rows]

    def search_vector(
        self, query: str, k: int = 5, kind: str | None = None, source: str | None = None
    ) -> list[dict[str, Any]]:
        """Search using vector index, optionally filtered by kind/source and temporal validity."""
        vec = self._store.vector
        if vec is None or not self._store.vector_active():
            return []
        ids: list[str] | None = None
        if kind or source:
            now = datetime.now(timezone.utc).isoformat()
            conditions: list[str] = ["(valid_to IS NULL OR valid_to > ?)", "deleted_at IS NULL"]
            params: list[Any] = [now]
            if kind:
                conditions.append("kind = ?")
                params.append(kind)
            if source:
                conditions.append("source = ?")
                params.append(source)
            where = " AND ".join(conditions)
            with self._store._conn() as conn:
                # Capped allowlist: unbounded id lists blow up vector-search
                # memory on large DBs. Most-recent-first keeps it relevant.
                rows = conn.execute(
                    f"SELECT id FROM memories WHERE {where} ORDER BY created_at DESC LIMIT 10000",
                    params,
                ).fetchall()
            ids = [row["id"] for row in rows]
            if not ids:
                return []
        return vec.search(query, k=k, ids=ids)

    def search_hybrid(
        self, query: str, k: int = 5, kind: str | None = None,
        source: str | None = None, explain: bool = False
    ) -> list[dict[str, Any]]:
        """Hybrid search combining FTS, vector, and entity boosting."""
        if not self._store.vector_active():
            return [
                {"id": m.id, "kind": m.kind, "source": m.source,
                 "content": m.content, "score": None}
                for m in self.search(query, kind=kind, limit=k)
            ]
        return HybridSearcher(self._store).search(
            query, k=k, kind=kind, source=source, explain=explain)

    def _temporal_sql(
        self, start: str, end: str, kind: str | None, limit: int,
        bank: str | None = None,
    ) -> tuple[str, list[Any]]:
        """Build the SQL query and params for temporal range search."""
        now = datetime.now(timezone.utc).isoformat()
        sql = (
            "SELECT * FROM memories "
            "WHERE valid_from >= ? AND valid_from <= ? "
            "AND (valid_to IS NULL OR valid_to > ?) "
            "AND deleted_at IS NULL"
        )
        params: list[Any] = [start, end, now]
        if kind:
            sql += " AND kind = ?"
            params.append(kind)
        if bank:
            sql += " AND bank = ?"
            params.append(bank)
        sql += " ORDER BY valid_from DESC LIMIT ?"
        params.append(limit)
        return sql, params

    def search_temporal(
        self,
        start: str,
        end: str,
        kind: str | None = None,
        limit: int = 50,
        bank: str | None = None,
    ) -> list[Memory]:
        """WS-F W4: Search memories by temporal range.

        Returns memories whose valid_from falls within [start, end].
        Both bounds are ISO-8601 strings.
        """
        sql, params = self._temporal_sql(start, end, kind, limit, bank)
        with self._store._conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._store._row_to_memory(row) for row in rows]

    def search_as_of(
        self,
        as_of: str | None = None,
        valid_at: str | None = None,
        kind: str | None = None,
        limit: int = 100,
        bank: str | None = None,
    ) -> list[Memory]:
        """Bi-temporal point-in-time query (P2.3).

        Two clocks:

        - **transaction time** (``as_of``): rows entered at or before the
          instant — ``created_at <= as_of`` — and not yet tombstoned at
          that instant — ``deleted_at IS NULL OR deleted_at > as_of``.
        - **valid time** (``valid_at``): rows whose validity interval
          covers the instant — ``valid_from <= valid_at AND
          (valid_to IS NULL OR valid_to > valid_at)``.

        Omitting a clock means "no bound" on that axis, so
        ``as_of(now)`` reproduces the normal live view.
        """
        conditions: list[str] = []
        params: list[Any] = []
        if as_of:
            conditions.append("created_at <= ?")
            params.append(as_of)
            conditions.append("(deleted_at IS NULL OR deleted_at > ?)")
            params.append(as_of)
        else:
            conditions.append("deleted_at IS NULL")
        if valid_at:
            conditions.append("valid_from <= ?")
            params.append(valid_at)
            conditions.append("(valid_to IS NULL OR valid_to > ?)")
            params.append(valid_at)
        if kind:
            conditions.append("kind = ?")
            params.append(kind)
        if bank:
            conditions.append("bank = ?")
            params.append(bank)
        where = " AND ".join(conditions)
        with self._store._conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM memories WHERE {where} "
                "ORDER BY pinned DESC, created_at DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        return [self._store._row_to_memory(row) for row in rows]

    def search_safe(
        self, query: str, kind: str | None = None, limit: int = 10,
        bank: str | None = None,
    ) -> list[Memory]:
        """WS-F W6: Hardened search with additional sanitization.

        Wraps the standard search with:
        - Input length limiting (max 500 chars)
        - Null byte removal
        - SQL keyword stripping (extra defense beyond FTS5 sanitization)
        - Result count limiting (max 100)
        """
        if len(query) > 500:
            query = query[:500]
        query = re.sub(r"[\x00-\x1f]", "", query)
        query = re.sub(r"\b(DROP|DELETE|INSERT|UPDATE|ALTER|CREATE|EXEC)\b", "", query, flags=re.IGNORECASE)
        limit = min(limit, 100)
        return self.search(query, kind=kind, limit=limit, bank=bank)

    def count(self, include_deleted: bool = False, bank: str | None = None) -> int:
        """Return number of memories (soft-deleted excluded by default)."""
        conditions: list[str] = []
        params: list[Any] = []
        if not include_deleted:
            conditions.append("deleted_at IS NULL")
        if bank:
            conditions.append("bank = ?")
            params.append(bank)
        sql = "SELECT COUNT(*) as cnt FROM memories"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        with self._store._conn() as conn:
            row = conn.execute(sql, params).fetchone()
        return int(row["cnt"]) if row else 0

    def list_all(
        self,
        kind: str | None = None,
        limit: int = 1000,
        *,
        include_deleted: bool = False,
        bank: str | None = None,
    ) -> list[Memory]:
        """List memories, optionally filtered by kind/bank, most recent first.

        Soft-deleted memories are hidden unless ``include_deleted=True``;
        pinned entries sort first.
        """
        conditions: list[str] = []
        params: list[Any] = []
        if kind:
            conditions.append("kind = ?")
            params.append(kind)
        if bank:
            conditions.append("bank = ?")
            params.append(bank)
        if not include_deleted:
            conditions.append("deleted_at IS NULL")
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        params.append(limit)
        with self._store._conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM memories {where} "
                "ORDER BY pinned DESC, created_at DESC LIMIT ?",
                params,
            ).fetchall()
        return [self._store._row_to_memory(row) for row in rows]


class _RelationHelper:
    """Graph relations + row conversion for MemoryStore."""

    def __init__(self, store: MemoryStore) -> None:
        self._store = store

    def relate(self, source_id: str, target_id: str, relation: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._store._conn() as conn:
            conn.execute(
                "INSERT INTO relations (id, source_id, target_id, relation, created_at) VALUES (?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), source_id, target_id, relation, now),
            )

    def related(self, mem_id: str, relation: str | None = None) -> list[tuple[Memory, str]]:
        with self._store._conn() as conn:
            if relation:
                rows = conn.execute(
                    "SELECT m.*, r.relation FROM relations r JOIN memories m ON m.id = r.target_id WHERE r.source_id = ? AND r.relation = ? AND m.deleted_at IS NULL",
                    (mem_id, relation),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT m.*, r.relation FROM relations r JOIN memories m ON m.id = r.target_id WHERE r.source_id = ? AND m.deleted_at IS NULL",
                    (mem_id,),
                ).fetchall()
        return [(self.row_to_memory(row), row["relation"]) for row in rows]

    def row_to_memory(self, row: sqlite3.Row) -> Memory:
        try:
            raw_sig = row["integrity_sig"]
        except IndexError:
            raw_sig = None
        sig: str | None = raw_sig if raw_sig else None
        content = row["content"]
        kind = row["kind"]
        source = row["source"] or ""
        meta = row["meta"] or ""
        created_at = row["created_at"]
        if sig is None:
            integrity = "unsigned"
        else:
            expected = _sign_memory(
                content, kind, source, meta, created_at, self._store._integrity_key
            )
            integrity = "ok" if hmac.compare_digest(expected, sig) else "tampered"
        try:
            pinned = bool(row["pinned"])
        except IndexError:
            pinned = False
        try:
            deleted_at = row["deleted_at"]
        except IndexError:
            deleted_at = None
        try:
            bank = row["bank"] or "global"
        except IndexError:
            bank = "global"
        return Memory(
            id=row["id"], kind=kind, content=content,
            source=source, meta=row["meta"], created_at=created_at,
            valid_from=row["valid_from"], valid_to=row["valid_to"],
            integrity_sig=sig, integrity=integrity,
            pinned=pinned, deleted_at=deleted_at, bank=bank,
        )


class MemoryStore(BaseRepository):
    """SQLite-backed memory with temporal validity, graph relations, and optional vector index."""

    _schema_sql: ClassVar[list[str]] = [
        """
        CREATE TABLE IF NOT EXISTS memories (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            content TEXT NOT NULL,
            source TEXT,
            meta TEXT,
            created_at TEXT NOT NULL,
            valid_from TEXT NOT NULL,
            valid_to TEXT,
            integrity_sig TEXT,
            pinned INTEGER NOT NULL DEFAULT 0,
            deleted_at TEXT,
            bank TEXT NOT NULL DEFAULT 'global'
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS relations (
            id TEXT PRIMARY KEY,
            source_id TEXT NOT NULL,
            target_id TEXT NOT NULL,
            relation TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
            content, content_rowid=rowid, content='memories'
        )
        """,
        """
        CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories
        BEGIN
            INSERT INTO memories_fts(rowid, content) VALUES (new.rowid, new.content);
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories
        BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, content) VALUES('delete', old.rowid, old.content);
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories
        BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, content) VALUES('delete', old.rowid, old.content);
            INSERT INTO memories_fts(rowid, content) VALUES (new.rowid, new.content);
        END
        """,
        """
        CREATE TABLE IF NOT EXISTS memory_decay (
            mem_id TEXT PRIMARY KEY,
            decay_score REAL NOT NULL DEFAULT 1.0,
            last_accessed TEXT NOT NULL,
            access_count INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (mem_id) REFERENCES memories(id) ON DELETE CASCADE
        )
        """,
        # mem0/graphiti adoption: attribution + immutable mutation log.
        # Additive-only — old databases grow these on first open.
        provenance.PROVENANCE_TABLE_SQL,
        provenance.HISTORY_TABLE_SQL,
    ]
    _index_sql: ClassVar[list[str]] = [
        "CREATE INDEX IF NOT EXISTS idx_mem_kind ON memories(kind)",
        "CREATE INDEX IF NOT EXISTS idx_mem_source ON memories(source)",
        provenance.PROVENANCE_INDEX_SQL,
        provenance.HISTORY_INDEX_SQL,
        "CREATE INDEX IF NOT EXISTS idx_mem_valid_to ON memories(valid_to)",
        "CREATE INDEX IF NOT EXISTS idx_mem_valid_from ON memories(valid_from)",
        "CREATE INDEX IF NOT EXISTS idx_mem_created_at ON memories(created_at)",
        "CREATE INDEX IF NOT EXISTS idx_rel_source ON relations(source_id)",
        "CREATE INDEX IF NOT EXISTS idx_rel_target ON relations(target_id)",
        "CREATE INDEX IF NOT EXISTS idx_decay_last_accessed ON memory_decay(last_accessed)",
    ]

    def __init__(
        self,
        root: Path | None = None,
        db_path: Path | None = None,
        enable_vector: bool = True,
        hooks: Any = None,
    ) -> None:
        self.root = root or config.discover_root()
        # Optional HookRegistry - ``memory.pre_write`` hooks can veto a
        # write by stopping the context (fail-closed; hook exceptions
        # propagate as HookError).
        self._hooks = hooks
        self.vector = VectorMemory(self.root) if enable_vector else None
        super().__init__(db_path or self.root / "brain" / "memory.db")
        self._decay = _DecayHelper(self)
        self._search = _SearchHelper(self)
        self._relations = _RelationHelper(self)
        # Load (or generate) the integrity signing key.
        self._integrity_key = self._load_integrity_key()
        # Auto-migrate legacy decay table (add ON DELETE CASCADE) without data loss.
        self._migrate_decay_table()
        # Additive migration: ensure the integrity_sig column exists on old DBs.
        self._ensure_integrity_column()
        # Additive migration: pinned / deleted_at lifecycle columns (P1.4).
        self._ensure_lifecycle_columns()
        # Additive migration: bank namespace column.
        self._ensure_bank_column()
        # Additive schema-integrity check: warn on drift, never block init.
        self._verify_schema()
        # Self-healing: rebuild the FTS index when it drifted from memories.
        self._heal_fts_index()

    def _memory_flag(self, name: str, default: bool = True) -> bool:
        """Read a ``memory`` settings-section flag live (settings override layer).

        Flags are read per operation so a dashboard toggle + restart takes
        effect without rebuilding the store. Fail-safe: any settings error
        yields the default (feature on). Stores rooted outside the OS root
        read their own root's settings file - when absent they get defaults,
        so the toggle governs the OS-root memory (the primary store).
        """
        try:
            from runtime.settings import get_settings_manager

            val = get_settings_manager(self.root).get_section("memory").get(name)
            return bool(val) if isinstance(val, bool) else default
        except Exception:
            return default

    def vector_active(self) -> bool:
        """True when vector search is both available AND enabled in settings."""
        if not self.vector or not self.vector.is_available():
            return False
        return self._memory_flag("vector_search", True)

    def decay_active(self) -> bool:
        """True when decay tracking is enabled in settings."""
        return self._memory_flag("decay_enabled", True)

    def _load_integrity_key(self) -> str:
        """Resolve the HMAC key for memory signing.

        Key resolution order:
        1. ``AIZEE_INTEGRITY_KEY`` env var (production - key never touches disk).
        2. ``AIZEE_INTEGRITY_KEY_FILE`` env var (path outside OS root).
        3. ``state/integrity.key`` under the root (dev fallback - warns loudly).
        """
        env_key = os.environ.get(_INTEGRITY_KEY_ENV)
        if env_key:
            return env_key
        # Check for external key file (production: key outside OS root)
        ext_key_file = os.environ.get("AIZEE_INTEGRITY_KEY_FILE")
        if ext_key_file:
            ext_path = Path(ext_key_file)
            if ext_path.exists():
                existing = ext_path.read_text(encoding="utf-8").strip()
                if existing:
                    return existing
        key_path = self.root / _INTEGRITY_KEY_RELATIVE
        if key_path.exists():
            existing = key_path.read_text(encoding="utf-8").strip()
            if existing:
                return existing
        new_key = secrets.token_hex(32)
        key_path.parent.mkdir(parents=True, exist_ok=True)
        # L6: write the HMAC key with restrictive permissions (0o600) so other
        # users on shared Unix hosts cannot read it. On Windows the mode is
        # effectively ignored (ACLs apply), but chmod is harmless.
        key_path.write_text(new_key, encoding="utf-8")
        # L6: restrict key file permissions (best-effort; harmless on Windows).
        with contextlib.suppress(OSError):
            os.chmod(key_path, 0o600)
        logger.warning(
            "SECURITY: AIZEE_INTEGRITY_KEY not set - auto-generated key at %s "
            "INSIDE the OS root. For production, set AIZEE_INTEGRITY_KEY env var "
            "or AIZEE_INTEGRITY_KEY_FILE to a path outside the OS root.",
            key_path,
        )
        return new_key

    def _ensure_integrity_column(self) -> None:
        """Additively add the integrity_sig column to existing memories tables."""
        try:
            with self._conn() as conn:
                conn.execute(
                    "ALTER TABLE memories ADD COLUMN integrity_sig TEXT"
                )
        except sqlite3.OperationalError:
            # Column already exists - safe to ignore (SQLite ALTER has no IF NOT EXISTS).
            pass

    def _ensure_lifecycle_columns(self) -> None:
        """Additively add ``pinned`` and ``deleted_at`` columns on old DBs."""
        with self._conn() as conn:
            for ddl in (
                "ALTER TABLE memories ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE memories ADD COLUMN deleted_at TEXT",
            ):
                # Column already exists - safe to ignore.
                with contextlib.suppress(sqlite3.OperationalError):
                    conn.execute(ddl)

    def _ensure_bank_column(self) -> None:
        """Additively add the ``bank`` namespace column on old DBs."""
        with self._conn() as conn:
            with contextlib.suppress(sqlite3.OperationalError):
                conn.execute(
                    "ALTER TABLE memories ADD COLUMN bank TEXT NOT NULL DEFAULT 'global'"
                )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_mem_bank ON memories(bank)"
            )

    def _migrate_decay_table(self) -> None:
        """Migrate legacy memory_decay to ON DELETE CASCADE - atomic and crash-safe.

        Two independent atomic steps, each correct for every reachable state:

        1. **Orphan completion**: a crash inside a pre-fix migration could
           strand ``memory_decay_legacy`` holding live data. Whenever the
           legacy table exists, its rows are copied (``OR IGNORE`` - rows
           already in the modern table win) and the copy dropped, inside one
           explicit transaction. This step is idempotent: re-running after a
           crash simply completes the copy.
        2. **Constraint rebuild**: with no legacy table present, a
           ``memory_decay`` lacking CASCADE is rebuilt by rename + recreate
           + copy + drop inside one explicit transaction.

        SQLite DDL is transactional, so each step either commits fully or
        rolls back - a process crash can no longer strand partial state, and
        databases already stranded by the pre-fix migration are healed.
        """
        try:
            # Separate blocks: each step is its own transaction (the context
            # commits at exit), so the second BEGIN never nests inside the first.
            with self._conn() as conn:
                self._complete_legacy_decay_copy(conn)
            with self._conn() as conn:
                self._rebuild_decay_if_needed(conn)
        except Exception as exc:  # pragma: no cover - best effort
            logger.warning("Failed to migrate memory_decay table: %s", exc)

    @staticmethod
    def _table_sql(conn: sqlite3.Connection, name: str) -> str | None:
        """DDL text of a table, or None when absent."""
        row = conn.execute("SELECT sql FROM sqlite_master WHERE name=?", (name,)).fetchone()
        return row["sql"] if row is not None else None

    def _complete_legacy_decay_copy(self, conn: sqlite3.Connection) -> None:
        """Absorb a stranded memory_decay_legacy table, if one exists."""
        if self._table_sql(conn, "memory_decay_legacy") is None:
            return
        conn.execute("BEGIN IMMEDIATE")
        # CREATE IF NOT EXISTS covers the crash window where the modern
        # table was never created; existing rows are authoritative (OR IGNORE).
        for ddl in _DecayHelper._decay_table_sql:
            conn.execute(ddl)
        conn.execute(
            "INSERT OR IGNORE INTO memory_decay (mem_id, decay_score, last_accessed, access_count) "
            "SELECT mem_id, decay_score, last_accessed, access_count FROM memory_decay_legacy"
        )
        conn.execute("DROP TABLE memory_decay_legacy")
        logger.info("Recovered stranded memory_decay_legacy data")

    def _rebuild_decay_if_needed(self, conn: sqlite3.Connection) -> None:
        """Rebuild memory_decay with CASCADE when it lacks the constraint."""
        sql = self._table_sql(conn, "memory_decay")
        if sql is None or "ON DELETE CASCADE" in sql:
            return
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("ALTER TABLE memory_decay RENAME TO memory_decay_legacy")
        for ddl in _DecayHelper._decay_table_sql:
            conn.execute(ddl)
        conn.execute(
            "INSERT OR IGNORE INTO memory_decay (mem_id, decay_score, last_accessed, access_count) "
            "SELECT mem_id, decay_score, last_accessed, access_count FROM memory_decay_legacy"
        )
        conn.execute("DROP TABLE memory_decay_legacy")
        logger.info("Migrated memory_decay table to add ON DELETE CASCADE")

    def _heal_fts_index(self) -> None:
        """Rebuild the FTS index when it has drifted from the memories table.

        The AFTER INSERT/DELETE/UPDATE triggers keep the index in sync in the
        steady state, but rows written while a trigger was missing or broken
        (interrupted upgrades, manual database surgery) produce no error -
        just silently stale search results.

        Drift detection must NOT count rows in ``memories_fts`` itself: this
        is an external-content FTS5 table, so reads pass straight through to
        the memories table and the counts always agree - even with a empty
        index. The genuine index-side count lives in the internal FTS5
        backing table ``memories_fts_docsize`` (one row per indexed
        document). A mismatch proves drift, and FTS5's built-in ``rebuild``
        then re-indexes from the content table. Best-effort: healing failure
        never blocks init.
        """
        try:
            with self._conn() as conn:
                if self._table_sql(conn, "memories_fts_docsize") is None:
                    return
                memories = conn.execute("SELECT COUNT(*) AS c FROM memories").fetchone()["c"]
                indexed = conn.execute("SELECT COUNT(*) AS c FROM memories_fts_docsize").fetchone()["c"]
                if memories != indexed:
                    conn.execute("INSERT INTO memories_fts(memories_fts) VALUES('rebuild')")
                    logger.warning(
                        "FTS index drifted from memories (%d rows vs %d indexed) - rebuilt",
                        memories,
                        indexed,
                    )
        except sqlite3.Error as exc:  # pragma: no cover - best effort
            logger.warning("FTS self-heal failed: %s", exc)

    def _verify_schema(self) -> None:
        """Warn (do not block) if the on-disk schema drifted from the contract."""
        try:
            is_valid, drift_desc = verify_schema_integrity(self.db_path)
            if not is_valid and drift_desc:
                logger.warning("Schema drift detected in %s: %s", self.db_path, drift_desc)
        except Exception as exc:  # pragma: no cover - defensive, never block init
            logger.warning("Schema integrity check failed for %s: %s", self.db_path, exc)

    def add(
        self,
        kind: str,
        content: str,
        source: str = "",
        meta: dict[str, Any] | None = None,
        valid_to: str | None = None,
        user_id: str | None = None,
        agent_id: str | None = None,
        session_id: str | None = None,
        bank: str = "global",
    ) -> Memory:
        """Add a memory with optional identity scoping.

        Identity keys (user_id, agent_id, session_id) are passed as explicit
        parameters and stored in metadata. Caller-provided metadata is
        stripped of identity keys to prevent tenant-scoping attacks (from mem0).

        WS-F W1: Uses deterministic IDs (content hash) instead of random UUIDs.
        WS-F W2: Deduplicates - if a memory with the same content already
            exists, returns the existing one instead of creating a duplicate.
        """
        mem_id = _deterministic_id(content, kind, source, user_id, agent_id, session_id, bank)
        existing = self.get(mem_id, include_deleted=True)
        if existing is not None:
            if existing.deleted_at is not None:
                # Re-adding a tombstoned memory resurrects it (dedup by
                # content hash means the row already exists).
                self.restore(mem_id)
            return existing
        safe_meta = self._build_safe_meta(meta, user_id, agent_id, session_id, content)
        mem = self._build_memory(mem_id, kind, content, source, safe_meta, valid_to, bank)
        persisted = self.add_batch([mem])
        if not persisted:
            from runtime.hook_lifecycle import HookError, HookPhase

            raise HookError(
                HookPhase.MEMORY_PRE_WRITE.value,
                "memory write vetoed by memory.pre_write hook",
                {"kind": kind, "mem_id": mem_id},
            )
        return mem

    def set_hooks(self, hooks: Any) -> None:
        """Attach (or replace) the HookRegistry used for memory.pre_write."""
        self._hooks = hooks

    def _vetoed_by_hooks(self, mem: Memory) -> bool:
        """Run ``memory.pre_write`` hooks; True means the write is vetoed."""
        if self._hooks is None:
            return False
        from runtime.hook_lifecycle import HookContext, HookPhase

        ctx = HookContext(
            action="memory.write",
            attributes={
                "id": mem.id,
                "kind": mem.kind,
                "content": mem.content,
                "source": mem.source,
            },
        )
        self._hooks.run_phase(HookPhase.MEMORY_PRE_WRITE, ctx)
        return ctx.stopped

    def _build_safe_meta(
        self,
        meta: dict[str, Any] | None,
        user_id: str | None,
        agent_id: str | None,
        session_id: str | None,
        content: str,
    ) -> dict[str, Any]:
        """Build sanitized metadata with identity keys and extracted facts."""
        safe_meta = _strip_identity_keys(meta or {})
        if user_id:
            safe_meta["user_id"] = user_id
        if agent_id:
            safe_meta["agent_id"] = agent_id
        if session_id:
            safe_meta["session_id"] = session_id
        facts = _extract_facts(content)
        if facts:
            safe_meta["extracted_facts"] = facts
        return safe_meta

    def _build_memory(
        self,
        mem_id: str,
        kind: str,
        content: str,
        source: str,
        safe_meta: dict[str, Any],
        valid_to: str | None,
        bank: str = "global",
    ) -> Memory:
        """Construct a Memory object from the given parameters."""
        now = datetime.now(timezone.utc).isoformat()
        meta_str = json.dumps(safe_meta)
        integrity_sig = _sign_memory(
            content, kind, source, meta_str, now, self._integrity_key
        )
        return Memory(
            id=mem_id,
            kind=kind,
            content=content,
            source=source,
            meta=meta_str,
            created_at=now,
            valid_from=now,
            valid_to=valid_to,
            integrity_sig=integrity_sig,
            integrity="ok",
            bank=bank,
        )

    def add_batch(self, memories: list[Memory]) -> list[Memory]:
        """Insert a batch of memories in a single SQLite transaction and vector index write.

        ``memory.pre_write`` hooks run per memory; vetoed entries are
        dropped and the returned list contains only persisted memories.
        """
        if self._hooks is not None:
            memories = [m for m in memories if not self._vetoed_by_hooks(m)]
        if not memories:
            return []
        rows = []
        for m in memories:
            sig = m.integrity_sig
            if sig is None:
                sig = _sign_memory(
                    m.content, m.kind, m.source or "", m.meta or "", m.created_at,
                    self._integrity_key,
                )
            rows.append(
                (m.id, m.kind, m.content, m.source, m.meta, m.created_at,
                 m.valid_from, m.valid_to, sig, m.bank)
            )
        with self._conn(immediate=True) as conn:
            # Check which IDs already exist BEFORE inserting.
            # This prevents faiss "id already present in index" crashes
            # when re-ingesting unchanged files (deterministic IDs collide).
            all_ids = [r[0] for r in rows]
            placeholders = ",".join("?" * len(all_ids))
            pre_existing = {
                row[0]
                for row in conn.execute(
                    f"SELECT id FROM memories WHERE id IN ({placeholders})",
                    all_ids,
                ).fetchall()
            }
            # OR IGNORE: check-then-insert in add() races under concurrency;
            # the PK makes the second writer a silent no-op instead of an
            # IntegrityError crash.
            conn.executemany(
                """
                INSERT OR IGNORE INTO memories (id, kind, content, source, meta, created_at, valid_from, valid_to, integrity_sig, bank)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            # mem0/graphiti adoption: creation events + attribution, written
            # in the SAME transaction so a memory can never exist without
            # its birth record. Only genuinely-new rows (not dedup no-ops)
            # produce events.
            by_id = {m.id: m for m in memories}
            for new_id in (r[0] for r in rows if r[0] not in pre_existing):
                m = by_id[new_id]
                provenance.record_event(
                    conn, m.id, provenance.EVENT_CREATED,
                    content=m.content, meta=m.meta,
                    valid_from=m.valid_from, valid_to=m.valid_to,
                )
                if m.source:
                    provenance.add_provenance(conn, m.id, "declared", m.source)
        # Only add to vector index the memories that were actually new.
        # Re-ingesting unchanged files produces duplicate IDs that SQLite
        # silently ignores (INSERT OR IGNORE), but faiss's add_with_ids
        # crashes on duplicate IDs ("id already present in index").
        # Gated on the ``memory.vector_search`` settings toggle: when vector
        # search is off, embedding cost on writes is skipped too. Caveat:
        # memories written while disabled are unindexed - re-ingest after
        # re-enabling to backfill the index.
        if self.vector is not None and self.vector_active():
            new_memories = [m for m in memories if m.id not in pre_existing]
            if new_memories:
                self.vector.add_batch(
                    [m.id for m in new_memories],
                    [m.content for m in new_memories],
                )
        return memories

    def _fts_query(self, query: str) -> str:
        return self._search._fts_query(query)

    def search(
        self,
        query: str,
        kind: str | None = None,
        limit: int = 10,
        bank: str | None = None,
    ) -> list[Memory]:
        return self._search.search(query, kind=kind, limit=limit, bank=bank)

    def get(self, mem_id: str, *, include_deleted: bool = False) -> Memory | None:
        sql = "SELECT * FROM memories WHERE id = ?"
        if not include_deleted:
            sql += " AND deleted_at IS NULL"
        with self._conn() as conn:
            row = conn.execute(sql, (mem_id,)).fetchone()
        return self._row_to_memory(row) if row else None

    def search_vector(
        self, query: str, k: int = 5, kind: str | None = None, source: str | None = None
    ) -> list[dict[str, Any]]:
        return self._search.search_vector(query, k=k, kind=kind, source=source)

    def search_hybrid(
        self, query: str, k: int = 5, kind: str | None = None,
        source: str | None = None, explain: bool = False
    ) -> list[dict[str, Any]]:
        return self._search.search_hybrid(query, k=k, kind=kind, source=source, explain=explain)

    def relate(self, source_id: str, target_id: str, relation: str) -> None:
        self._relations.relate(source_id, target_id, relation)

    def related(self, mem_id: str, relation: str | None = None) -> list[tuple[Memory, str]]:
        return self._relations.related(mem_id, relation)

    def _row_to_memory(self, row: sqlite3.Row) -> Memory:
        return self._relations.row_to_memory(row)

    def delete_by_source(self, source: str) -> None:
        self.delete_by_source_batch([source])

    def delete_by_source_batch(self, sources: list[str]) -> list[str]:
        """Delete all memories for a list of sources and remove their vectors and relations in one batch."""
        if not sources:
            return []
        # Validate all sources are strings to prevent placeholder manipulation.
        for src in sources:
            if not isinstance(src, str) or not src or len(src) > 1000:
                raise ValueError(f"Invalid source for deletion: {src!r}")
        placeholders = ",".join("?" for _ in sources)
        mem_ids: list[str] = []
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT id FROM memories WHERE source IN ({placeholders})", sources
            ).fetchall()
            mem_ids = [row["id"] for row in rows]
            # Chunk IN-lists (SQLite variable limit is 999 by default).
            for chunk in (mem_ids[i:i + 500] for i in range(0, len(mem_ids), 500)):
                id_placeholders = ",".join("?" for _ in chunk)
                conn.execute(
                    f"DELETE FROM relations WHERE source_id IN ({id_placeholders}) OR target_id IN ({id_placeholders})",
                    chunk + chunk,
                )
                # Explicit decay cleanup for existing DBs where FK cascade is NO ACTION
                conn.execute(
                    f"DELETE FROM memory_decay WHERE mem_id IN ({id_placeholders})",
                    chunk,
                )
            conn.execute(f"DELETE FROM memories WHERE source IN ({placeholders})", sources)
        if self.vector and self.vector.is_available() and mem_ids:
            self.vector.remove_batch(mem_ids)
        return mem_ids

    def invalidate(self, mem_id: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            cur = conn.execute("UPDATE memories SET valid_to = ? WHERE id = ?", (now, mem_id))
            conn.execute("DELETE FROM memory_decay WHERE mem_id = ?", (mem_id,))
            if cur.rowcount > 0:
                row = conn.execute(
                    "SELECT content, meta, valid_from FROM memories WHERE id = ?", (mem_id,)
                ).fetchone()
                provenance.record_event(
                    conn, mem_id, provenance.EVENT_INVALIDATED,
                    content=row["content"] if row else None,
                    meta=row["meta"] if row else None,
                    valid_from=row["valid_from"] if row else None,
                    valid_to=now,
                )
        if self.vector and self.vector.is_available():
            self.vector.remove(mem_id)

    def count(self, include_deleted: bool = False, bank: str | None = None) -> int:
        return self._search.count(include_deleted=include_deleted, bank=bank)

    def list_all(
        self,
        kind: str | None = None,
        limit: int = 1000,
        *,
        include_deleted: bool = False,
        bank: str | None = None,
    ) -> list[Memory]:
        return self._search.list_all(
            kind=kind, limit=limit, include_deleted=include_deleted, bank=bank
        )

    # --- P1.4: pin / soft-delete / contradiction resolution ---------------

    def pin(self, mem_id: str, pinned: bool = True) -> bool:
        """Pin (or unpin) a memory. Pinned entries are exempt from decay and
        deletion sweeps, and sort first in reads. Returns False if missing."""
        with self._conn() as conn:
            cur = conn.execute(
                "UPDATE memories SET pinned = ? WHERE id = ? AND deleted_at IS NULL",
                (1 if pinned else 0, mem_id),
            )
            return cur.rowcount > 0

    def unpin(self, mem_id: str) -> bool:
        return self.pin(mem_id, pinned=False)

    def update_meta(self, mem_id: str, patch: dict[str, Any]) -> bool:
        """Merge ``patch`` into a memory's metadata and re-sign the row.

        ``meta`` is covered by ``integrity_sig``, so any mutation must
        recompute the signature — callers never write ``meta`` directly.
        Identity keys in ``patch`` are stripped (tenant-scoping guard).
        Returns False for missing or tombstoned memories.
        """
        mem = self.get(mem_id)
        if mem is None or mem.deleted_at is not None:
            return False
        meta = json.loads(mem.meta) if mem.meta else {}
        meta.update(_strip_identity_keys(patch))
        meta_json = json.dumps(meta)
        sig = _sign_memory(
            mem.content, mem.kind, mem.source, meta_json, mem.created_at,
            self._integrity_key,
        )
        with self._conn() as conn:
            conn.execute(
                "UPDATE memories SET meta = ?, integrity_sig = ? WHERE id = ?",
                (meta_json, sig, mem_id),
            )
            provenance.record_event(
                conn, mem_id, provenance.EVENT_META_UPDATED,
                content=mem.content, meta=meta_json,
                valid_from=mem.valid_from, valid_to=mem.valid_to,
            )
        return True

    def list_pinned(self, limit: int = 100) -> list[Memory]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM memories WHERE pinned = 1 AND deleted_at IS NULL "
                "ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._row_to_memory(r) for r in rows]

    # --- mem0/graphiti adoption: provenance + history queries ------------

    def add_provenance(
        self,
        mem_id: str,
        source_type: str,
        source_ref: str = "",
        *,
        extractor: str = "",
        confidence: float | None = None,
    ) -> str:
        """Record an additional attribution for a memory (corroboration)."""
        with self._conn() as conn:
            return provenance.add_provenance(
                conn, mem_id, source_type, source_ref,
                extractor=extractor, confidence=confidence,
            )

    def memory_provenance(self, mem_id: str) -> list[dict[str, Any]]:
        """Every attribution of a memory, oldest first."""
        with self._conn() as conn:
            return provenance.provenance_for(conn, mem_id)

    def memory_history(self, mem_id: str, limit: int = 100) -> list[dict[str, Any]]:
        """The mutation chain of a memory, newest first.

        Walking the chain backwards reconstructs every prior state — the
        "what did we believe before the correction?" question mem0/graphiti
        answer as a first-class query.
        """
        with self._conn() as conn:
            return provenance.history_for(conn, mem_id, limit)

    def soft_delete(self, mem_id: str) -> bool:
        """Tombstone a memory: hidden from reads, row + signature preserved
        for audit/restore. Pinned memories refuse soft-delete."""
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            cur = conn.execute(
                "UPDATE memories SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL AND pinned = 0",
                (now, mem_id),
            )
            deleted = cur.rowcount > 0
            if deleted:
                # The tombstoned row itself preserves content/meta — the
                # event marker is what the history chain needs here.
                provenance.record_event(conn, mem_id, provenance.EVENT_DELETED)
        if deleted and self.vector and self.vector.is_available():
            self.vector.remove(mem_id)
        return deleted

    def restore(self, mem_id: str) -> bool:
        """Un-tombstone a soft-deleted memory."""
        with self._conn() as conn:
            cur = conn.execute(
                "UPDATE memories SET deleted_at = NULL WHERE id = ? AND deleted_at IS NOT NULL",
                (mem_id,),
            )
            restored = cur.rowcount > 0
            if restored:
                provenance.record_event(conn, mem_id, provenance.EVENT_RESTORED)
        if restored:
            mem = self.get(mem_id)
            if mem is not None and self.vector and self.vector.is_available():
                self.vector.add(mem.id, mem.content)
        return restored

    def purge_deleted(self) -> int:
        """Hard-delete every tombstoned memory (irreversible)."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id FROM memories WHERE deleted_at IS NOT NULL"
            ).fetchall()
            ids = [r["id"] for r in rows]
            for chunk in (ids[i:i + 500] for i in range(0, len(ids), 500)):
                ph = ",".join("?" * len(chunk))
                conn.execute(
                    f"DELETE FROM relations WHERE source_id IN ({ph}) OR target_id IN ({ph})",
                    chunk + chunk,
                )
                conn.execute(f"DELETE FROM memory_decay WHERE mem_id IN ({ph})", chunk)
            conn.execute("DELETE FROM memories WHERE deleted_at IS NOT NULL")
        return len(ids)

    # --- Contradiction resolution (P1.4) -----------------------------------
    # Strategies: latest_wins | source_priority | confidence | merge.
    # Losers are soft-deleted (recoverable), never hard-deleted.

    def detect_contradictions(self) -> list[list[str]]:
        """Group alive memories that share a ``meta.subject`` + ``kind`` -
        same subject, differing content = a contradiction candidate set."""
        groups: dict[tuple[str, str], list[str]] = {}
        for m in self.list_all(limit=10_000):
            try:
                subject = json.loads(m.meta).get("subject") if m.meta else None
            except (json.JSONDecodeError, TypeError):
                subject = None
            if not subject:
                continue
            groups.setdefault((m.kind, str(subject)), []).append(m.id)
        return [ids for ids in groups.values() if len(ids) > 1]

    def resolve_contradictions(
        self,
        mem_ids: list[str],
        strategy: str = "latest_wins",
        source_priority: list[str] | None = None,
    ) -> Memory | None:
        """Resolve a conflicting set to one survivor; losers are soft-deleted.

        - ``latest_wins``: newest ``created_at`` wins.
        - ``source_priority``: first source in ``source_priority`` wins
          (unlisted sources rank after listed ones, newest tiebreak).
        - ``confidence``: highest ``meta.confidence`` wins (default 0.5).
        - ``merge``: contents are line-merged into a fresh memory; all
          inputs are tombstoned and the merged entry is returned.
        """
        mems = [m for m in (self.get(i) for i in mem_ids) if m is not None]
        if not mems:
            return None
        if strategy == "merge":
            merged_content = self._merge_contents([m.content for m in mems])
            merged = self.add(
                kind=mems[0].kind,
                content=merged_content,
                source="contradiction-merge",
                meta={"merged_from": [m.id for m in mems]},
            )
            for m in mems:
                if m.id != merged.id:
                    self.soft_delete(m.id)
            return merged
        winner = self._pick_winner(mems, strategy, source_priority or [])
        for m in mems:
            if m.id != winner.id:
                self.soft_delete(m.id)
        return winner

    def _rowids_for(self, mem_ids: list[str]) -> dict[str, int]:
        if not mem_ids:
            return {}
        placeholders = ",".join("?" for _ in mem_ids)
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT id, rowid FROM memories WHERE id IN ({placeholders})",
                mem_ids,
            ).fetchall()
        return {r["id"]: r["rowid"] for r in rows}

    def _pick_winner(
        self, mems: list[Memory], strategy: str, source_priority: list[str]
    ) -> Memory:
        # created_at has ~15 ms granularity on some platforms - ties are real.
        # rowid is monotonic with insertion order, so it is the deterministic
        # "which is actually newest" tiebreak.
        seq = self._rowids_for([m.id for m in mems])
        if strategy == "source_priority":
            rank = {s: i for i, s in enumerate(source_priority)}
            # Newest-first order before min() => equal ranks pick the newest
            # (min is stable and returns the first minimum encountered).
            ordered = sorted(
                mems, key=lambda m: (m.created_at, seq.get(m.id, 0)), reverse=True
            )
            return min(ordered, key=lambda m: rank.get(m.source, len(rank)))
        if strategy == "confidence":
            def _conf(m: Memory) -> float:
                try:
                    return float(json.loads(m.meta).get("confidence", 0.5))
                except (json.JSONDecodeError, TypeError, ValueError, AttributeError):
                    return 0.5
            return max(mems, key=lambda m: (_conf(m), m.created_at, seq.get(m.id, 0)))
        # default: latest_wins
        return max(mems, key=lambda m: (m.created_at, seq.get(m.id, 0)))

    @staticmethod
    def _merge_contents(contents: list[str]) -> str:
        """Line-level merge of conflicting contents (dedup, order kept)."""
        seen: set[str] = set()
        lines: list[str] = []
        for c in contents:
            for line in c.splitlines():
                norm = line.strip()
                if norm and norm not in seen:
                    seen.add(norm)
                    lines.append(norm)
        return "\n".join(lines)

    def delete_hard(self, mem_id: str) -> bool:
        """Hard-delete a memory by ID (removes row + vector). Returns True if existed."""
        with self._conn() as conn:
            # Explicit decay cleanup for existing DBs without CASCADE
            conn.execute("DELETE FROM memory_decay WHERE mem_id = ?", (mem_id,))
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (mem_id,))
            existed = cur.rowcount > 0
        if existed and self.vector and self.vector.is_available():
            self.vector.remove(mem_id)
        return existed

    # --- WS-F W4: Temporal search ----------------------------------------

    def search_temporal(
        self,
        start: str,
        end: str,
        kind: str | None = None,
        limit: int = 50,
        bank: str | None = None,
    ) -> list[Memory]:
        return self._search.search_temporal(start, end, kind=kind, limit=limit, bank=bank)

    def as_of(
        self,
        as_of: str | None = None,
        valid_at: str | None = None,
        kind: str | None = None,
        limit: int = 100,
        bank: str | None = None,
    ) -> list[Memory]:
        """Bi-temporal query: state of memory at transaction time ``as_of``
        and/or valid time ``valid_at`` (ISO-8601 strings)."""
        return self._search.search_as_of(
            as_of=as_of, valid_at=valid_at, kind=kind, limit=limit, bank=bank
        )

    # --- WS-F W5: Decay persistence --------------------------------------

    def record_access(self, mem_id: str) -> None:
        self._decay.record_access(mem_id)

    def get_decay_score(self, mem_id: str) -> float:
        return self._decay.get_decay_score(mem_id)

    def apply_decay(self, decay_rate: float = 0.01) -> int:
        return self._decay.apply_decay(decay_rate)

    # --- WS-F W6: Search hardening ---------------------------------------

    def search_safe(
        self, query: str, kind: str | None = None, limit: int = 10,
        bank: str | None = None,
    ) -> list[Memory]:
        return self._search.search_safe(query, kind=kind, limit=limit, bank=bank)

    # --- Memory banks + reflect -------------------------------------------

    def banks(self) -> dict[str, int]:
        """Return ``{bank: live_memory_count}`` for all banks in the store."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT bank, COUNT(*) AS cnt FROM memories "
                "WHERE deleted_at IS NULL GROUP BY bank ORDER BY cnt DESC"
            ).fetchall()
        return {str(row["bank"]): int(row["cnt"]) for row in rows}

    def reflect(
        self,
        query: str,
        bank: str | None = None,
        limit: int = 8,
        llm_fn: Callable[[str], str] | None = None,
    ) -> ReflectResult:
        """Synthesize an answer from memory — hindsight's ``reflect`` op.

        Retrieval: FTS5-ranked recall scoped to ``bank`` (all banks when
        None). Synthesis: when ``llm_fn`` (a ``Callable[[str], str]``) is
        supplied the ranked context is passed through it; otherwise a
        deterministic extractive answer is built from the top supporting
        memories — deduped, pinned first.
        """
        hits = self.search(query, limit=limit, bank=bank)
        if not hits:
            hits = self.list_all(limit=limit, bank=bank)
        seen: set[str] = set()
        supporting: list[Memory] = []
        for mem in hits:
            key = mem.content.strip().lower()
            if key in seen:
                continue
            seen.add(key)
            supporting.append(mem)
        if llm_fn is not None and supporting:
            context = "\n".join(f"- {m.content}" for m in supporting)
            answer = str(llm_fn(
                f"Question: {query}\n\nRelevant memories:\n{context}\n\nAnswer:"
            ))
            return ReflectResult(
                query=query, bank=bank, answer=answer,
                supporting=supporting, synthesized=True,
            )
        if not supporting:
            return ReflectResult(query=query, bank=bank, answer="", supporting=[])
        bullets = "\n".join(f"- {m.content}" for m in supporting[:limit])
        return ReflectResult(
            query=query, bank=bank, answer=bullets, supporting=supporting,
        )
