"""Tests for memory provenance + mutation history (mem0/graphiti adoption)."""

from __future__ import annotations

import pytest

from memory.provenance import (
    EVENT_CREATED,
    EVENT_DELETED,
    EVENT_INVALIDATED,
    EVENT_META_UPDATED,
    EVENT_RESTORED,
    add_provenance,
    provenance_json_safe,
    record_event,
)
from memory.store import MemoryStore


@pytest.fixture()
def store(tmp_path):
    st = MemoryStore(tmp_path, db_path=tmp_path / "brain" / "memory.db", enable_vector=False)
    yield st
    st.close()


# -- creation records ----------------------------------------------------------------


def test_add_records_created_event(store) -> None:
    mem = store.add("semantic", "the sky is blue", source="obs-1")
    events = [h["event"] for h in store.memory_history(mem.id)]
    assert EVENT_CREATED in events


def test_created_event_snapshots_state(store) -> None:
    mem = store.add("semantic", "fact content", source="obs-1")
    created = next(h for h in store.memory_history(mem.id) if h["event"] == EVENT_CREATED)
    assert created["content"] == "fact content"
    assert created["valid_from"]


def test_add_with_source_records_provenance(store) -> None:
    mem = store.add("semantic", "fact", source="episode-42")
    prov = store.memory_provenance(mem.id)
    assert len(prov) == 1
    assert prov[0]["source_type"] == "declared"
    assert prov[0]["source_ref"] == "episode-42"


def test_add_without_source_no_provenance(store) -> None:
    mem = store.add("semantic", "no source fact")
    assert store.memory_provenance(mem.id) == []


def test_dedup_readd_no_duplicate_events(store) -> None:
    first = store.add("semantic", "same content")
    second = store.add("semantic", "same content")
    assert first.id == second.id
    events = [h for h in store.memory_history(first.id) if h["event"] == EVENT_CREATED]
    assert len(events) == 1


# -- mutation chain ------------------------------------------------------------------


def test_update_meta_records_event(store) -> None:
    mem = store.add("semantic", "mutable fact")
    store.update_meta(mem.id, {"tag": "updated"})
    events = [h["event"] for h in store.memory_history(mem.id)]
    assert events[0] == EVENT_META_UPDATED  # newest first
    assert EVENT_CREATED in events


def test_update_meta_history_preserves_chain(store) -> None:
    # The core mem0 question: what did we believe before the correction?
    mem = store.add("semantic", "version one")
    store.update_meta(mem.id, {"rev": 1})
    store.update_meta(mem.id, {"rev": 2})
    chain = store.memory_history(mem.id)
    kinds = [h["event"] for h in chain]
    assert kinds.count(EVENT_META_UPDATED) == 2
    # Newest first: chain[0] is the latest state.
    import json

    latest_meta = json.loads(chain[0]["meta"]) if isinstance(chain[0]["meta"], str) else chain[0]["meta"]
    assert latest_meta.get("rev") == 2


def test_invalidate_records_event(store) -> None:
    mem = store.add("semantic", "expires soon")
    store.invalidate(mem.id)
    events = [h["event"] for h in store.memory_history(mem.id)]
    assert EVENT_INVALIDATED in events
    inv = next(h for h in store.memory_history(mem.id) if h["event"] == EVENT_INVALIDATED)
    assert inv["content"] == "expires soon"
    assert inv["valid_to"] is not None


def test_soft_delete_restore_cycle(store) -> None:
    mem = store.add("semantic", "deletable")
    store.soft_delete(mem.id)
    store.restore(mem.id)
    events = [h["event"] for h in store.memory_history(mem.id)]
    assert EVENT_DELETED in events
    assert EVENT_RESTORED in events
    # Order: newest first — restored is more recent than deleted.
    assert events.index(EVENT_RESTORED) < events.index(EVENT_DELETED)


def test_history_empty_for_unknown(store) -> None:
    assert store.memory_history("nonexistent-id") == []
    assert store.memory_provenance("nonexistent-id") == []


# -- provenance corroboration ----------------------------------------------------------


def test_corroboration_additive(store) -> None:
    mem = store.add("semantic", "corroborated fact", source="ep-1")
    store.add_provenance(mem.id, "episode", "ep-2", extractor="reflector", confidence=0.9)
    store.add_provenance(mem.id, "document", "doc-7", extractor="ingest", confidence=0.7)
    prov = store.memory_provenance(mem.id)
    assert len(prov) == 3
    refs = {p["source_ref"] for p in prov}
    assert refs == {"ep-1", "ep-2", "doc-7"}


def test_confidence_clamped(store) -> None:
    mem = store.add("semantic", "scored fact")
    store.add_provenance(mem.id, "episode", "ep-x", confidence=1.7)
    store.add_provenance(mem.id, "episode", "ep-y", confidence=-0.5)
    prov = store.memory_provenance(mem.id)
    confidences = sorted(p["confidence"] for p in prov)
    assert confidences == [0.0, 1.0]


# -- unit-level guards -----------------------------------------------------------------


def test_record_event_rejects_unknown_event(tmp_path) -> None:
    import sqlite3

    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE memory_history (id TEXT, mem_id TEXT, event TEXT, content TEXT,"
        " meta TEXT, valid_from TEXT, valid_to TEXT, reason TEXT, actor TEXT, recorded_at TEXT)"
    )
    with pytest.raises(ValueError, match="unknown history event"):
        record_event(conn, "m1", "invented-event")


def test_provenance_json_safe_rounding() -> None:
    row = {"confidence": 0.123456789, "source_ref": "x"}
    out = provenance_json_safe(row)
    assert out["confidence"] == round(0.123456789, 6)
    assert provenance_json_safe({"confidence": None})["confidence"] is None


def test_add_provenance_unit(tmp_path) -> None:
    import sqlite3

    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE memory_provenance (id TEXT, mem_id TEXT, source_type TEXT,"
        " source_ref TEXT, extractor TEXT, confidence REAL, observed_at TEXT)"
    )
    row_id = add_provenance(conn, "m1", "manual", "user-input", extractor="operator")
    assert row_id
    row = conn.execute("SELECT * FROM memory_provenance WHERE id = ?", (row_id,)).fetchone()
    assert row[2] == "manual"

# -- parse_history_meta branch coverage -------------------------------------------


def test_parse_history_meta_decodes_json() -> None:
    from memory.provenance import parse_history_meta

    row = {"id": "h1", "meta": '{"key": 42}'}
    out = parse_history_meta(row)
    assert out["meta"] == {"key": 42}
    assert row["meta"] == '{"key": 42}'  # copy semantics: input untouched


def test_parse_history_meta_bad_json_yields_empty() -> None:
    from memory.provenance import parse_history_meta

    assert parse_history_meta({"meta": "{not json"})["meta"] == {}
    assert parse_history_meta({"meta": ""})["meta"] == ""  # falsy passthrough
    assert parse_history_meta({"meta": None})["meta"] is None
    assert parse_history_meta({}).get("meta") is None


# -- store invalidation + FTS-heal edge branches -------------------------------------


def test_invalidate_nonexistent_records_nothing(store) -> None:
    """rowcount == 0: no history event, no vector removal, no error."""
    store.invalidate("does-not-exist")
    assert store.memory_history("does-not-exist") == []


def test_heal_fts_returns_early_without_fts_table(store) -> None:
    """When the FTS table (and with it the docsize shadow) is absent entirely,
    the heal probe has nothing to compare against and returns without rebuild."""
    with store._conn() as conn:
        conn.execute("DROP TABLE IF EXISTS memories_fts")
    store._heal_fts_index()  # must return cleanly instead of raising
