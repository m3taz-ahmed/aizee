"""Tests for runtime.sqlite_util - shared SQLite resilience pragmas."""

from __future__ import annotations

import sqlite3
import threading
import time

import pytest

from runtime.sqlite_util import DEFAULT_BUSY_TIMEOUT_MS, apply_resilience_pragmas


def _pragma(conn: sqlite3.Connection, name: str) -> str:
    row = conn.execute(f"PRAGMA {name}").fetchone()
    return str(row[0])


def test_defaults_applied(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "x.db"))
    apply_resilience_pragmas(conn)
    assert _pragma(conn, "busy_timeout") == str(DEFAULT_BUSY_TIMEOUT_MS)
    assert _pragma(conn, "journal_mode").lower() == "wal"
    # foreign_keys default is OFF: enforcement is semantic, not resilience.
    assert _pragma(conn, "foreign_keys") == "0"
    assert _pragma(conn, "synchronous") == "1"  # NORMAL
    conn.close()


def test_returns_same_connection(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "x.db"))
    assert apply_resilience_pragmas(conn) is conn
    conn.close()


def test_wal_disabled_skips_journal_and_synchronous(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "x.db"))
    apply_resilience_pragmas(conn, wal=False)
    # journal_mode untouched: stays at the default (delete) for a fresh db.
    assert _pragma(conn, "journal_mode").lower() == "delete"
    # synchronous untouched: default is FULL (2), not NORMAL (1).
    assert _pragma(conn, "synchronous") == "2"
    conn.close()


def test_foreign_keys_opt_in(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "x.db"))
    apply_resilience_pragmas(conn, foreign_keys=True)
    assert _pragma(conn, "foreign_keys") == "1"
    conn.close()


def test_custom_busy_timeout(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "x.db"))
    apply_resilience_pragmas(conn, busy_timeout_ms=1234)
    assert _pragma(conn, "busy_timeout") == "1234"
    conn.close()


@pytest.mark.slow
def test_busy_timeout_waits_out_writer_lock(tmp_path) -> None:
    # Production failure mode (DBOS/PyRIT): a second writer must wait for a
    # lock holder instead of failing fast with "database is locked".
    db = str(tmp_path / "contended.db")
    holder = sqlite3.connect(db)
    apply_resilience_pragmas(holder)
    holder.execute("CREATE TABLE t (x INTEGER)")
    holder.commit()
    holder.execute("BEGIN IMMEDIATE")
    holder.execute("INSERT INTO t VALUES (1)")

    errors: list[str] = []

    def delayed_writer() -> None:
        waiter = sqlite3.connect(db)
        apply_resilience_pragmas(waiter, busy_timeout_ms=3000)
        try:
            waiter.execute("INSERT INTO t VALUES (2)")
            waiter.commit()
        except sqlite3.Error as exc:  # pragma: no cover - asserts below
            errors.append(str(exc))
        finally:
            waiter.close()

    # Release the holder quickly: the waiter with a 3s budget must succeed.
    thread = threading.Thread(target=delayed_writer)
    start = time.monotonic()
    thread.start()
    time.sleep(0.3)
    holder.commit()
    holder.close()
    thread.join(timeout=10)
    assert not errors
    assert time.monotonic() - start < 5


def test_zero_busy_timeout_fails_fast(tmp_path) -> None:
    db = str(tmp_path / "contended.db")
    holder = sqlite3.connect(db)
    apply_resilience_pragmas(holder)
    holder.execute("CREATE TABLE t (x INTEGER)")
    holder.commit()
    holder.execute("BEGIN IMMEDIATE")
    holder.execute("INSERT INTO t VALUES (1)")
    try:
        waiter = sqlite3.connect(db)
        apply_resilience_pragmas(waiter, busy_timeout_ms=0)
        try:
            waiter.execute("INSERT INTO t VALUES (2)")
            waiter.commit()
            raised = False
        except sqlite3.OperationalError:
            raised = True
        assert raised is True
        waiter.close()
    finally:
        holder.rollback()
        holder.close()
