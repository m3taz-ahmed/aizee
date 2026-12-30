#!/usr/bin/env python3
"""Shared SQLite resilience pragmas for every aiZee database connection.

Patterns adopted from DBOS (``_sys_db_sqlite``) and PyRIT (``sqlite_memory``),
both of which document the same production failure: SQLite's default 5-second
busy timeout is shorter than real lock contention on slow disks or concurrent
writers, surfacing as spurious ``database is locked`` errors. Both pin a
30-second busy timeout; PyRIT additionally shows why WAL + foreign keys must
be set on *every* connection, not just the writer that created the database,
because pragmas are per-connection state.

Before this module, aiZee connections were inconsistent: ``BaseRepository``
used 5 s, some memory modules relied on the ``timeout`` connect parameter,
and ``memory/checkpoint.py`` set no busy timeout at all. One helper applied
everywhere closes that drift.

``synchronous=NORMAL`` is safe under WAL (the mode every write connection
here uses): commits stay durable across application crashes and only the
weaker across-power-loss guarantee relaxes, which is the standard WAL
tradeoff recommended by the SQLite documentation. It is applied only when
WAL is enabled.
"""

from __future__ import annotations

import sqlite3

__all__ = ["DEFAULT_BUSY_TIMEOUT_MS", "apply_resilience_pragmas"]

#: 30 seconds, per DBOS/PyRIT production evidence: long enough to ride out
#: legitimate writer contention, short enough to surface real deadlocks.
DEFAULT_BUSY_TIMEOUT_MS = 30_000


def apply_resilience_pragmas(
    conn: sqlite3.Connection,
    *,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    wal: bool = True,
    foreign_keys: bool = False,
) -> sqlite3.Connection:
    """Apply the standard resilience pragmas to *conn* and return it.

    Args:
        conn: An open SQLite connection (any mode).
        busy_timeout_ms: Milliseconds to wait on a locked database before
            raising ``sqlite3.OperationalError``. Zero restores the fail-fast
            behavior for tests that exercise contention.
        wal: Enable WAL journaling. Skipped for read-only/immutable
            connections, where a write attempt on the journal pragma is
            pointless (callers pass ``wal=False`` there).
        foreign_keys: Enforce declared foreign keys. OFF by default on
            purpose: enforcement is a semantic behavior change, not a
            resilience setting. aiZee's existing databases were built
            without it (orphan rows can legitimately exist, and silent
            INSERT OR IGNORE skips under enforcement are worse than lazy
            cascades), so callers opt in only where the schema was designed
            for enforcement from the start.
    """
    conn.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
    if wal:
        conn.execute("PRAGMA journal_mode=WAL")
        # synchronous=NORMAL is the documented-safe fast mode under WAL:
        # durability across process crashes is preserved; only power-loss
        # durability relaxes to the last checkpoint.
        conn.execute("PRAGMA synchronous=NORMAL")
    if foreign_keys:
        conn.execute("PRAGMA foreign_keys=ON")
    return conn
