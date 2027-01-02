#!/usr/bin/env python3
"""Schema versioning and migration framework for aiZee.

Tracks schema versions in a `_schema_version` table and provides
a migration registry for applying incremental schema changes.

Usage::

    from runtime.migrations import MigrationRunner

    runner = MigrationRunner(db_path)
    runner.run_migrations()
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import shutil
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import cast

from runtime.schemas import AizeeError, ErrorSeverity

logger = logging.getLogger(__name__)

# Current schema version
CURRENT_VERSION = 2

# Migration functions keyed by (from_version, to_version)
MigrationFn = Callable[[sqlite3.Connection], None]
_MIGRATIONS: dict[int, MigrationFn] = {}

# Rollback functions keyed by version (reverses migration to that version).
_RollbackFn = Callable[[sqlite3.Connection], None]
_ROLLBACK_MIGRATIONS: dict[int, _RollbackFn] = {}


class MigrationIntegrityError(AizeeError):
    """Raised when a recorded migration identity does not match the registry."""

    def __init__(self, message: str, context: dict[str, object] | None = None) -> None:
        super().__init__(
            "MIGRATION_INTEGRITY",
            message,
            ErrorSeverity.HIGH,
            context,
        )


@dataclass(frozen=True)
class MigrationIdentity:
    """Permanent identity of one migration edge.

    ``checksum`` is the canonical content hash of the migration definition,
    not a hash of whichever tables happen to exist in a database. Persisting
    it with the applied version makes later drift/tampering visible.
    """

    from_version: int
    to_version: int
    name: str
    checksum: str


_MIGRATION_IDENTITIES: dict[int, MigrationIdentity] = {}
_ROLLBACK_IDENTITIES: dict[int, MigrationIdentity] = {}
_VersionLedgerRow = tuple[int, int, str | None, str | None]


def migration_checksum(name: str, body: str, *, from_version: int, to_version: int) -> str:
    """Return a stable SHA-256 identity for a migration definition."""
    payload = {
        "from": from_version,
        "to": to_version,
        "name": name,
        "body": body,
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def register_migration_identity(
    from_version: int,
    to_version: int,
    name: str,
    checksum: str,
    *,
    rollback: bool = False,
) -> None:
    """Register the immutable identity expected for one migration edge."""
    identity = MigrationIdentity(from_version, to_version, name, checksum)
    registry = _ROLLBACK_IDENTITIES if rollback else _MIGRATION_IDENTITIES
    registry[from_version] = identity


def migration_identity(from_version: int, *, rollback: bool = False) -> MigrationIdentity | None:
    """Return the registered immutable identity for an edge, if known."""
    registry = _ROLLBACK_IDENTITIES if rollback else _MIGRATION_IDENTITIES
    return registry.get(from_version)


# ---------------------------------------------------------------------------
# Hash-verified migration edges (additive, backward compatible)
# ---------------------------------------------------------------------------

@dataclass
class MigrationEdge:
    """A migration edge with an optional expected post-migration schema hash.

    Attributes:
        from_version: Source schema version.
        to_version: Target schema version.
        expected_hash: Optional SHA-256 of the schema contract expected after
            applying this migration. When set, ``run_migrations`` verifies the
            resulting schema matches; a mismatch logs a warning (non-blocking).
    """

    from_version: int
    to_version: int
    expected_hash: str = ""


# Edges keyed by from_version. Existing numeric version numbers are preserved
# so legacy callers continue to work unchanged.
_HASH_EDGES: dict[int, MigrationEdge] = {}


def register_hash_edge(from_version: int, to_version: int, expected_hash: str) -> None:
    """Register a hash-verified migration edge (additive, optional)."""
    _HASH_EDGES[from_version] = MigrationEdge(from_version, to_version, expected_hash)


def hash_edge(from_version: int) -> MigrationEdge | None:
    """Return the registered hash edge for a version, if any."""
    return _HASH_EDGES.get(from_version)


# Default hash edges (verification opt-in: empty expected_hash skips the
# check but keeps the edge registry wired so the verification path is live).
register_hash_edge(0, 1, "")
register_hash_edge(1, 2, "")


def compute_schema_hash(conn: sqlite3.Connection) -> str:
    """Compute a SHA-256 hash of the current table+index DDL in a database."""
    payload: dict[str, dict[str, str]] = {"tables": {}, "indexes": {}}
    for row in conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table'"):
        name, sql = row
        if name.startswith("sqlite_"):
            continue
        payload["tables"][name] = sql or ""
    for row in conn.execute("SELECT name, sql FROM sqlite_master WHERE type='index'"):
        name, sql = row
        if not sql:
            continue
        payload["indexes"][name] = sql
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def migration(from_version: int) -> Callable[[MigrationFn], MigrationFn]:
    """Decorator to register a migration from a given version to from_version+1."""

    def decorator(fn: MigrationFn) -> MigrationFn:
        _MIGRATIONS[from_version] = fn
        return fn

    return decorator


def rollback(to_version: int) -> Callable[[_RollbackFn], _RollbackFn]:
    """Decorator to register a rollback from to_version+1 back to to_version."""

    def decorator(fn: _RollbackFn) -> _RollbackFn:
        _ROLLBACK_MIGRATIONS[to_version] = fn
        return fn

    return decorator


# --- Built-in migrations ---

_MIGRATION_0_BODY = """
    CREATE INDEX IF NOT EXISTS idx_mem_kind ON memories(kind);
    CREATE INDEX IF NOT EXISTS idx_mem_source ON memories(source);
    CREATE INDEX IF NOT EXISTS idx_mem_valid_to ON memories(valid_to);
"""
_MIGRATION_1_BODY = """
    CREATE TABLE IF NOT EXISTS relations (
        id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL,
        target_id TEXT NOT NULL,
        relation TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_rel_source ON relations(source_id);
    CREATE INDEX IF NOT EXISTS idx_rel_target ON relations(target_id);
"""


@migration(0)
def _migrate_0_to_1(conn: sqlite3.Connection) -> None:
    """v0 -> v1: Add indexes for performance."""
    conn.executescript(_MIGRATION_0_BODY)


@migration(1)
def _migrate_1_to_2(conn: sqlite3.Connection) -> None:
    """v1 -> v2: Add relations table if not exists."""
    conn.executescript(_MIGRATION_1_BODY)


# --- Built-in rollbacks ---

_ROLLBACK_0_BODY = """
    DROP INDEX IF EXISTS idx_mem_kind;
    DROP INDEX IF EXISTS idx_mem_source;
    DROP INDEX IF EXISTS idx_mem_valid_to;
"""
_ROLLBACK_1_BODY = """
    DROP INDEX IF EXISTS idx_rel_source;
    DROP INDEX IF EXISTS idx_rel_target;
    DROP TABLE IF EXISTS relations;
"""


@rollback(0)
def _rollback_1_to_0(conn: sqlite3.Connection) -> None:
    """v1 -> v0: Remove performance indexes added in migration 0."""
    conn.executescript(_ROLLBACK_0_BODY)
    conn.commit()


@rollback(1)
def _rollback_2_to_1(conn: sqlite3.Connection) -> None:
    """v2 -> v1: Remove relations table added in migration 1."""
    conn.executescript(_ROLLBACK_1_BODY)
    conn.commit()


register_migration_identity(
    0,
    1,
    "0001_memory_indexes",
    migration_checksum("0001_memory_indexes", _MIGRATION_0_BODY, from_version=0, to_version=1),
)
register_migration_identity(
    1,
    2,
    "0002_relations_table",
    migration_checksum("0002_relations_table", _MIGRATION_1_BODY, from_version=1, to_version=2),
)
register_migration_identity(
    0,
    0,
    "rollback_0001_memory_indexes",
    migration_checksum(
        "rollback_0001_memory_indexes", _ROLLBACK_0_BODY, from_version=0, to_version=0
    ),
    rollback=True,
)
register_migration_identity(
    1,
    1,
    "rollback_0002_relations_table",
    migration_checksum(
        "rollback_0002_relations_table", _ROLLBACK_1_BODY, from_version=1, to_version=1
    ),
    rollback=True,
)


class MigrationRunner:
    """Run schema migrations on a SQLite database."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self._lock = threading.RLock()

    def peek_version(self) -> int:
        """Read-only version peek (opens SQLite with mode=ro)."""
        if not self.db_path.exists():
            return 0
        uri = f"file:{self.db_path}?mode=ro"
        try:
            with contextlib.closing(sqlite3.connect(uri, uri=True)) as conn:
                return self._get_version(conn)
        except sqlite3.Error:
            return 0

    def _get_version(self, conn: sqlite3.Connection) -> int:
        """Get the current schema version, or 0 if not tracked."""
        try:
            row = conn.execute(
                "SELECT version FROM _schema_version "
                "ORDER BY applied_at DESC, rowid DESC LIMIT 1"
            ).fetchone()
            return row[0] if row else 0
        except sqlite3.OperationalError:
            return 0

    @staticmethod
    def _ensure_version_table(conn: sqlite3.Connection) -> None:
        """Create/upgrade the migration ledger to the checksum schema."""
        conn.execute(
            "CREATE TABLE IF NOT EXISTS _schema_version "
            "(version INTEGER, name TEXT, checksum TEXT, applied_at TEXT)"
        )
        columns = {
            row[1]
            for row in conn.execute("PRAGMA table_info(_schema_version)").fetchall()
        }
        if "name" not in columns:
            conn.execute("ALTER TABLE _schema_version ADD COLUMN name TEXT")
        if "checksum" not in columns:
            conn.execute("ALTER TABLE _schema_version ADD COLUMN checksum TEXT")

    def _latest_row(self, conn: sqlite3.Connection) -> _VersionLedgerRow | None:
        """Return the newest ledger row with rowid for targeted backfill."""
        try:
            row = conn.execute(
                "SELECT rowid, version, name, checksum FROM _schema_version "
                "ORDER BY applied_at DESC, rowid DESC LIMIT 1"
            ).fetchone()
        except sqlite3.OperationalError:
            return None
        if row is None:
            return None
        return cast(_VersionLedgerRow, tuple(row))

    def _verify_or_backfill_latest(self, conn: sqlite3.Connection, version: int) -> None:
        """Check the newest applied migration's checksum, backfilling legacy rows.

        Databases created before the identity columns existed may hold NULL
        name/checksum values. They are upgraded in place to the registered
        identity; non-empty mismatches are tamper evidence and fail closed.
        """
        if version <= 0:
            return
        row = self._latest_row(conn)
        if row is None:
            return
        rowid, row_version, name, checksum = row
        if int(row_version) != version:
            raise MigrationIntegrityError(
                "schema version ledger is inconsistent",
                {"latest_row_version": row_version, "version": version},
            )
        identity = migration_identity(version - 1)
        if identity is None:
            return
        if name in (None, "") and checksum in (None, ""):
            conn.execute(
                "UPDATE _schema_version SET name=?, checksum=? WHERE rowid=?",
                (identity.name, identity.checksum, rowid),
            )
            return
        if name != identity.name or checksum != identity.checksum:
            raise MigrationIntegrityError(
                f"recorded migration identity for version {version} does not match registry",
                {
                    "version": version,
                    "recorded_name": name,
                    "expected_name": identity.name,
                    "recorded_checksum": checksum,
                    "expected_checksum": identity.checksum,
                },
            )

    def _set_version(
        self,
        conn: sqlite3.Connection,
        version: int,
        identity: MigrationIdentity,
    ) -> None:
        """Record a new schema version (caller owns the transaction)."""
        self._ensure_version_table(conn)
        conn.execute(
            "INSERT INTO _schema_version (version, name, checksum, applied_at) "
            "VALUES (?, ?, ?, ?)",
            (version, identity.name, identity.checksum, datetime.now(timezone.utc).isoformat()),
        )

    def run_migrations(self) -> int:
        """Run all pending migrations. Returns the final version.

        Check-then-insert is wrapped in a transaction/lock (BEGIN IMMEDIATE)
        so concurrent runners cannot interleave. Missing migration functions
        fail loudly (raise). Hash mismatches raise (fail-closed).
        """
        # ``with sqlite3.connect()`` manages the transaction but NEVER
        # closes the connection — without contextlib.closing the handle
        # leaks to the GC, and on Windows the database file stays locked
        # (undeletable) until a collection cycle happens to run.
        with self._lock, contextlib.closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._ensure_version_table(conn)
                version = self._get_version(conn)
                self._verify_or_backfill_latest(conn, version)
                if version >= CURRENT_VERSION:
                    logger.debug("Schema already at version %d", version)
                    conn.commit()
                    return version
                for v in range(version, CURRENT_VERSION):
                    fn = _MIGRATIONS.get(v)
                    if fn is None:
                        raise RuntimeError(f"No migration registered from version {v} to {v + 1}")
                    identity = migration_identity(v)
                    if identity is None:
                        raise MigrationIntegrityError(
                            f"No immutable identity registered for migration {v} to {v + 1}",
                            {"from_version": v, "to_version": v + 1},
                        )
                    logger.info("Migrating schema %d -> %d", v, v + 1)
                    fn(conn)
                    self._set_version(conn, v + 1, identity)
                    # Schema-contract verification (fail-closed when an edge is registered).
                    edge = hash_edge(v)
                    if edge and edge.expected_hash:
                        actual = compute_schema_hash(conn)
                        if actual != edge.expected_hash:
                            raise RuntimeError(
                                f"Schema hash mismatch after migration {v} -> {v + 1}: "
                                f"expected {edge.expected_hash}, got {actual}"
                            )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            return self._get_version(conn)

    def rollback(self, version: int) -> int:
        """Roll back the schema to *version*, reversing migrations in order.

        Reverses each migration step from the current version down to *version*.
        If no rollback exists for a step, raises a clear ``ValueError``.
        Rolling back to a future version (> CURRENT_VERSION) raises
        ``NotImplementedError``. Returns the resulting schema version.
        """
        if version > CURRENT_VERSION:
            raise NotImplementedError(
                f"Cannot roll back to future version {version} (current max {CURRENT_VERSION})"
            )
        # ``with conn`` provides the transaction (commit/rollback); the
        # outer closing() releases the handle deterministically — plain
        # ``with sqlite3.connect()`` never closes (stdlib gotcha).
        with contextlib.closing(sqlite3.connect(self.db_path)) as conn, conn:
            self._ensure_version_table(conn)
            current = self._get_version(conn)
            self._verify_or_backfill_latest(conn, current)
            if current <= version:
                logger.debug("Schema already at or below version %d", version)
                return current
            for v in range(current, version, -1):
                fn = _ROLLBACK_MIGRATIONS.get(v - 1)
                if fn is None:
                    raise ValueError(
                        f"No rollback registered for migration to version {v} "
                        f"(cannot reverse {v} -> {v - 1})"
                    )
                identity = migration_identity(v - 1, rollback=True)
                if identity is None:
                    raise MigrationIntegrityError(
                        f"No immutable identity registered for rollback {v} to {v - 1}",
                        {"from_version": v, "to_version": v - 1},
                    )
                logger.info("Rolling back schema %d -> %d", v, v - 1)
                fn(conn)
                self._set_version(conn, v - 1, identity)
            return self._get_version(conn)


def backup_database(db_path: Path, backup_dir: Path, max_backups: int = 5) -> Path | None:
    """Create a timestamped backup of a SQLite database.

    Keeps at most ``max_backups`` backups, deleting the oldest.
    Returns the backup path, or None if the source doesn't exist.
    """
    if not db_path.exists():
        return None
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = backup_dir / f"{db_path.stem}_backup_{timestamp}.db"
    # Append counter if timestamp collides with an existing backup
    counter = 2
    while backup_path.exists():
        backup_path = backup_dir / f"{db_path.stem}_backup_{timestamp}_{counter}.db"
        counter += 1
    shutil.copy2(db_path, backup_path)

    # Retention: keep only the latest max_backups (0 means keep-none).
    backups = sorted(
        backup_dir.glob(f"{db_path.stem}_backup_*.db"),
        key=lambda p: (p.stat().st_mtime, p.name),
    )
    if max_backups <= 0:
        for old in backups:
            old.unlink()
    elif len(backups) > max_backups:
        for old in backups[:-max_backups]:
            old.unlink()
    return backup_path
