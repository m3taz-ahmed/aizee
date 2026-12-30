"""Tests for crash-safe memory_decay migration and FTS self-healing.

Adopted patterns: opencode's additive-only migration discipline (atomic,
idempotent, data-preserving rebuilds) and self-healing FTS indexes that
detect drift instead of silently returning stale search results.
"""

from __future__ import annotations

import sqlite3

from memory.store import MemoryStore

MODERN_DECAY_DDL = """
CREATE TABLE memory_decay (
    mem_id TEXT PRIMARY KEY,
    decay_score REAL NOT NULL DEFAULT 1.0,
    last_accessed TEXT NOT NULL,
    access_count INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (mem_id) REFERENCES memories(id) ON DELETE CASCADE
)
"""

LEGACY_DECAY_DDL = """
CREATE TABLE memory_decay (
    mem_id TEXT PRIMARY KEY,
    decay_score REAL NOT NULL DEFAULT 1.0,
    last_accessed TEXT NOT NULL,
    access_count INTEGER NOT NULL DEFAULT 0
)
"""

MEMORIES_DDL = """
CREATE TABLE memories (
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
"""


def _make_store(tmp_path) -> MemoryStore:
    return MemoryStore(tmp_path, db_path=tmp_path / "brain" / "memory.db", enable_vector=False)


def _bootstrap_legacy_db(db_path, decay_ddl: str) -> None:
    """Create a pre-migration database: memories + one memory + one decay row."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute(MEMORIES_DDL)
    conn.execute(decay_ddl)
    conn.execute(
        "INSERT INTO memories (id, kind, content, created_at, valid_from) "
        "VALUES ('m1', 'fact', 'legacy payload', '2024-01-01', '2024-01-01')"
    )
    conn.execute(
        "INSERT INTO memory_decay (mem_id, decay_score, last_accessed, access_count) "
        "VALUES ('m1', 0.7, '2024-01-01', 3)"
    )
    conn.commit()
    conn.close()


def _decay_sql(db_path) -> str | None:
    conn = sqlite3.connect(str(db_path))
    row = conn.execute("SELECT sql FROM sqlite_master WHERE name='memory_decay'").fetchone()
    conn.close()
    return row[0] if row else None


def _decay_rows(db_path) -> list[tuple]:
    conn = sqlite3.connect(str(db_path))
    rows = conn.execute("SELECT mem_id, decay_score, access_count FROM memory_decay").fetchall()
    conn.close()
    return rows


def _table_exists(db_path, name: str) -> bool:
    conn = sqlite3.connect(str(db_path))
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (name,)).fetchone()
    conn.close()
    return row is not None


# -- decay migration -----------------------------------------------------------


def test_legacy_decay_table_migrated_with_data_preserved(tmp_path) -> None:
    db = tmp_path / "brain" / "memory.db"
    _bootstrap_legacy_db(db, LEGACY_DECAY_DDL)
    store = _make_store(tmp_path)
    sql = _decay_sql(db)
    assert sql is not None and "ON DELETE CASCADE" in sql
    assert _decay_rows(db) == [("m1", 0.7, 3)]
    assert not _table_exists(db, "memory_decay_legacy")
    store.close_all()


def test_modern_decay_table_untouched(tmp_path) -> None:
    db = tmp_path / "brain" / "memory.db"
    _bootstrap_legacy_db(db, MODERN_DECAY_DDL)
    store = _make_store(tmp_path)
    assert _decay_rows(db) == [("m1", 0.7, 3)]
    store.close_all()


def test_orphan_legacy_table_recovered(tmp_path) -> None:
    # Crash window of the pre-fix migration: rename committed, the rest did
    # not - memory_decay is gone, memory_decay_legacy holds the live data.
    db = tmp_path / "brain" / "memory.db"
    _bootstrap_legacy_db(db, LEGACY_DECAY_DDL)
    conn = sqlite3.connect(str(db))
    conn.execute("ALTER TABLE memory_decay RENAME TO memory_decay_legacy")
    conn.commit()
    conn.close()
    store = _make_store(tmp_path)
    assert _decay_rows(db) == [("m1", 0.7, 3)]
    assert not _table_exists(db, "memory_decay_legacy")
    sql = _decay_sql(db)
    assert sql is not None and "ON DELETE CASCADE" in sql
    store.close_all()


def test_orphan_merge_prefers_modern_rows(tmp_path) -> None:
    # Both tables exist (second crash window): modern rows win, legacy-only
    # rows are absorbed rather than lost.
    db = tmp_path / "brain" / "memory.db"
    _bootstrap_legacy_db(db, MODERN_DECAY_DDL)
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE memory_decay_legacy (mem_id TEXT PRIMARY KEY, decay_score REAL, "
        "last_accessed TEXT, access_count INTEGER)"
    )
    conn.execute(
        "INSERT INTO memory_decay_legacy VALUES ('m1', 0.1, '2023-01-01', 99)"
    )
    conn.execute(
        "INSERT INTO memory_decay_legacy VALUES ('m2', 0.5, '2024-06-01', 2)"
    )
    conn.commit()
    conn.close()
    store = _make_store(tmp_path)
    rows = sorted(_decay_rows(db))
    # m1 keeps its modern-table values (0.7/3), m2 absorbed from the orphan.
    assert ("m1", 0.7, 3) in rows
    assert ("m2", 0.5, 2) in rows
    assert not _table_exists(db, "memory_decay_legacy")
    store.close_all()


def test_fresh_db_migration_is_noop(tmp_path) -> None:
    store = _make_store(tmp_path)
    db = tmp_path / "brain" / "memory.db"
    sql = _decay_sql(db)
    assert sql is not None and "ON DELETE CASCADE" in sql
    assert not _table_exists(db, "memory_decay_legacy")
    store.close_all()


def test_table_sql_helper(tmp_path) -> None:
    store = _make_store(tmp_path)
    with store._conn() as conn:
        assert MemoryStore._table_sql(conn, "memory_decay") is not None
        assert MemoryStore._table_sql(conn, "no_such_table") is None
    store.close_all()


# -- FTS self-healing ------------------------------------------------------------


def test_fts_drift_rebuilt_on_open(tmp_path) -> None:
    db = tmp_path / "brain" / "memory.db"
    store = _make_store(tmp_path)
    store.close_all()
    # Simulate rows written while the insert trigger was missing/broken.
    conn = sqlite3.connect(str(db))
    conn.execute("DROP TRIGGER memories_ai")
    conn.execute(
        "INSERT INTO memories (id, kind, content, created_at, valid_from) "
        "VALUES ('drift1', 'fact', 'unindexed drifted content xyzzy', '2024-01-01', '2024-01-01')"
    )
    conn.commit()
    conn.close()
    # Reopening the store must detect the count mismatch and rebuild. The
    # genuine index-side count lives in the FTS5 backing table docsize -
    # memories_fts itself passes reads through to the content table.
    store2 = _make_store(tmp_path)
    conn = sqlite3.connect(str(db))
    memories = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
    indexed = conn.execute("SELECT COUNT(*) FROM memories_fts_docsize").fetchone()[0]
    conn.close()
    assert memories == indexed
    results = store2.search("xyzzy")
    assert any("xyzzy" in (r.content if hasattr(r, "content") else str(r)) for r in results)
    store2.close_all()


def test_fts_no_drift_no_rebuild(tmp_path) -> None:
    store = _make_store(tmp_path)
    store.add("fact", "stable indexed content")
    db = tmp_path / "brain" / "memory.db"
    conn = sqlite3.connect(str(db))
    before = conn.execute("SELECT COUNT(*) FROM memories_fts_docsize").fetchone()[0]
    conn.close()
    store2 = _make_store(tmp_path)
    conn = sqlite3.connect(str(db))
    after = conn.execute("SELECT COUNT(*) FROM memories_fts_docsize").fetchone()[0]
    conn.close()
    assert before == after
    results = store2.search("stable")
    assert len(results) >= 1
    store.close_all()
    store2.close_all()
