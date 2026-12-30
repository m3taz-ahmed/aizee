#!/usr/bin/env python3
"""Memory provenance + mutation history (mem0/graphiti adoption).

mem0 and graphiti treat every fact as *attributed*: it carries where it
came from (episode, document, conversation) and how confident the
extraction was. They also never lose the past: when a fact is corrected,
the superseded version remains queryable — "what did we believe last
week?" is a first-class question.

aiZee already stores bi-temporal validity windows; this module adds the
two missing additive tables:

- ``memory_provenance`` — one row per attribution. A memory corroborated
  by several episodes keeps all of them.
- ``memory_history`` — append-only event log per memory. Every mutation
  records the post-mutation snapshot labeled with the event kind, so the
  chain read backwards reconstructs every prior state.

Both are additive-only (CREATE IF NOT EXISTS) per the migration policy —
old databases grow the tables on first open, nothing is dropped or
rewritten.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

PROVENANCE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS memory_provenance (
    id TEXT PRIMARY KEY,
    mem_id TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_ref TEXT,
    extractor TEXT,
    confidence REAL,
    observed_at TEXT NOT NULL
)
"""

HISTORY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS memory_history (
    id TEXT PRIMARY KEY,
    mem_id TEXT NOT NULL,
    event TEXT NOT NULL,
    content TEXT,
    meta TEXT,
    valid_from TEXT,
    valid_to TEXT,
    reason TEXT,
    actor TEXT,
    recorded_at TEXT NOT NULL
)
"""

PROVENANCE_INDEX_SQL = (
    "CREATE INDEX IF NOT EXISTS idx_prov_mem ON memory_provenance(mem_id)"
)
HISTORY_INDEX_SQL = (
    "CREATE INDEX IF NOT EXISTS idx_hist_mem ON memory_history(mem_id, recorded_at)"
)

# Event kinds — kept as module constants so callers never typo a magic string.
EVENT_CREATED = "created"
EVENT_INVALIDATED = "invalidated"
EVENT_META_UPDATED = "meta_updated"
EVENT_DELETED = "deleted"
EVENT_RESTORED = "restored"

_VALID_EVENTS = {
    EVENT_CREATED,
    EVENT_INVALIDATED,
    EVENT_META_UPDATED,
    EVENT_DELETED,
    EVENT_RESTORED,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_event(
    conn: sqlite3.Connection,
    mem_id: str,
    event: str,
    *,
    content: str | None = None,
    meta: str | None = None,
    valid_from: str | None = None,
    valid_to: str | None = None,
    reason: str = "",
    actor: str = "",
) -> str:
    """Append a history event for *mem_id*; returns the event row id.

    The snapshot fields capture the post-mutation state so the newest row
    always equals the live row and walking backwards yields every prior
    version. ``event`` must be one of the module constants — a free-form
    event taxonomy would rot into unqueryable noise.
    """
    if event not in _VALID_EVENTS:
        raise ValueError(f"unknown history event {event!r} — use memory.provenance constants")
    row_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO memory_history
            (id, mem_id, event, content, meta, valid_from, valid_to, reason, actor, recorded_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (row_id, mem_id, event, content, meta, valid_from, valid_to, reason, actor, _now()),
    )
    return row_id


def add_provenance(
    conn: sqlite3.Connection,
    mem_id: str,
    source_type: str,
    source_ref: str = "",
    *,
    extractor: str = "",
    confidence: float | None = None,
    observed_at: str | None = None,
) -> str:
    """Record one attribution of a memory to its origin; returns the row id.

    Multiple rows per memory are the point: corroboration is additive.
    ``confidence`` is optional because not every pipeline can score; when
    present it is clamped into [0, 1] so a buggy extractor cannot poison
    downstream ranking with out-of-range values.
    """
    if confidence is not None:
        confidence = max(0.0, min(1.0, float(confidence)))
    row_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO memory_provenance
            (id, mem_id, source_type, source_ref, extractor, confidence, observed_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (row_id, mem_id, source_type, source_ref, extractor, confidence, observed_at or _now()),
    )
    return row_id


def history_for(
    conn: sqlite3.Connection, mem_id: str, limit: int = 100
) -> list[dict[str, Any]]:
    """Return the mutation chain for a memory, newest first."""
    rows = conn.execute(
        """
        SELECT event, content, meta, valid_from, valid_to, reason, actor, recorded_at
        FROM memory_history WHERE mem_id = ?
        ORDER BY recorded_at DESC, rowid DESC LIMIT ?
        """,
        (mem_id, limit),
    ).fetchall()
    return [dict(row) for row in rows]


def provenance_for(conn: sqlite3.Connection, mem_id: str) -> list[dict[str, Any]]:
    """Return every attribution of a memory, oldest first (corroboration order)."""
    rows = conn.execute(
        """
        SELECT source_type, source_ref, extractor, confidence, observed_at
        FROM memory_provenance WHERE mem_id = ?
        ORDER BY observed_at ASC, rowid ASC
        """,
        (mem_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def provenance_json_safe(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize a provenance row for JSON consumers (confidence rounding)."""
    out = dict(row)
    if out.get("confidence") is not None:
        out["confidence"] = round(float(out["confidence"]), 6)
    return out


def parse_history_meta(row: dict[str, Any]) -> dict[str, Any]:
    """Decode the JSON meta snapshot of a history row in place-copy form."""
    out = dict(row)
    meta = out.get("meta")
    if isinstance(meta, str) and meta:
        try:
            out["meta"] = json.loads(meta)
        except (ValueError, TypeError):
            out["meta"] = {}
    return out
