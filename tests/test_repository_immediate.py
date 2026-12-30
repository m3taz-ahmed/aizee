"""Tests for BEGIN IMMEDIATE write-intent transactions (DBOS adoption)."""

from __future__ import annotations

import sqlite3
import threading

import pytest

from runtime.repository import BaseRepository

_SCHEMA = ["CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, n INTEGER)"]


class _Repo(BaseRepository):
    _schema_sql = _SCHEMA


@pytest.fixture()
def repo(tmp_path):
    r = _Repo(tmp_path / "t.db")
    yield r
    r.close()


def test_immediate_transaction_writes(repo) -> None:
    with repo._conn(immediate=True) as conn:
        conn.execute("INSERT INTO items VALUES ('a', 1)")
    with repo._conn() as conn:
        row = conn.execute("SELECT n FROM items WHERE id = 'a'").fetchone()
    assert row["n"] == 1


def test_immediate_transaction_rollback(repo) -> None:
    with pytest.raises(RuntimeError, match="boom"), repo._conn(immediate=True) as conn:
        conn.execute("INSERT INTO items VALUES ('b', 2)")
        raise RuntimeError("boom")
    with repo._conn() as conn:
        row = conn.execute("SELECT n FROM items WHERE id = 'b'").fetchone()
    assert row is None  # nothing committed


def test_immediate_acquires_write_lock_upfront(repo) -> None:
    """Proof of write-intent semantics: while an immediate transaction is
    open, a second writer on a raw connection is rejected immediately —
    with DEFERRED the first transaction would still be a mere reader and
    the second writer could slip in, setting up the upgrade deadlock."""
    entered = threading.Event()
    release = threading.Event()
    outcome: dict[str, str] = {}

    def holder() -> None:
        with repo._conn(immediate=True) as conn:
            entered.set()
            release.wait(timeout=5)
            conn.execute("INSERT INTO items VALUES ('h', 1)")

    thread = threading.Thread(target=holder)
    thread.start()
    assert entered.wait(timeout=5)

    probe = sqlite3.connect(repo.db_path, timeout=0)
    probe.execute("PRAGMA busy_timeout=0")
    try:
        try:
            probe.execute("BEGIN IMMEDIATE")
            outcome["probe"] = "acquired"
            probe.execute("ROLLBACK")
        except sqlite3.OperationalError as exc:
            outcome["probe"] = f"blocked: {exc}"
    finally:
        probe.close()
    release.set()
    thread.join(timeout=5)
    assert "blocked" in outcome["probe"], (
        f"second writer slipped past an open IMMEDIATE transaction: {outcome['probe']}"
    )


def test_read_transactions_stay_deferred(repo) -> None:
    # Immediate mode is opt-in: plain _conn must not serialize readers
    # against writers the way BEGIN IMMEDIATE would.
    with repo._conn() as conn:
        conn.execute("INSERT INTO items VALUES ('r', 1)")
    with repo._conn() as conn:
        rows = conn.execute("SELECT COUNT(*) AS c FROM items").fetchone()
    assert rows["c"] == 1
