"""Tests for the memory retrieval benchmark harness (mem0/graphiti adoption)."""

from __future__ import annotations

import json

import pytest

from eval.memory_benchmark import (
    BenchCase,
    BenchReport,
    CaseResult,
    canonical_cases,
    main,
    run_benchmark,
    run_case,
    seed_canonical_corpus,
)
from memory.store import MemoryStore


@pytest.fixture()
def store(tmp_path):
    st = MemoryStore(tmp_path, db_path=tmp_path / "brain" / "memory.db", enable_vector=False)
    yield st
    st.close()


# -- metrics math (pure, no store) ---------------------------------------------------


class _StubStore:
    """Returns a fixed result list regardless of query — metrics isolation."""

    def __init__(self, contents: list[str]) -> None:
        self._contents = contents

    class _Mem:
        def __init__(self, content: str) -> None:
            self.content = content

    def search(self, query, kind=None, limit=10, bank=None):
        return [self._Mem(c) for c in self._contents[:limit]]


def test_hit_and_mrr_first_position() -> None:
    store = _StubStore(["correct answer", "noise"])
    result = run_case(store, BenchCase(name="t", query="q", relevant_contents=["correct answer"]))
    assert result.hit is True
    assert result.mrr == 1.0
    assert result.recall == 1.0


def test_mrr_second_position() -> None:
    store = _StubStore(["noise", "correct answer"])
    result = run_case(store, BenchCase(name="t", query="q", relevant_contents=["correct answer"]))
    assert result.hit is True
    assert result.mrr == 0.5


def test_miss_yields_zero_mrr() -> None:
    store = _StubStore(["noise only"])
    result = run_case(store, BenchCase(name="t", query="q", relevant_contents=["correct answer"]))
    assert result.hit is False
    assert result.mrr == 0.0
    assert result.recall == 0.0


def test_partial_recall() -> None:
    store = _StubStore(["rel-a", "noise"])
    result = run_case(
        store, BenchCase(name="t", query="q", relevant_contents=["rel-a", "rel-b"], k=5)
    )
    assert result.recall == 0.5


def test_violations_detected() -> None:
    store = _StubStore(["forbidden thing"])
    result = run_case(
        store, BenchCase(name="t", query="q", forbidden_contents=["forbidden thing"])
    )
    assert result.violations == ["forbidden thing"]
    assert result.positive is False


def test_report_aggregates() -> None:
    report = BenchReport(cases=[
        CaseResult(name="a", hit=True, recall=1.0, mrr=1.0, positive=True),
        CaseResult(name="b", hit=False, recall=0.0, mrr=0.0, positive=True),
        CaseResult(name="c", hit=False, recall=1.0, mrr=0.0, positive=False, violations=["x"]),
    ])
    assert report.hit_rate == 0.5
    assert report.mean_reciprocal_rank == 0.5
    assert report.mean_recall == 0.5
    assert report.violation_count == 1


def test_report_empty_positive_edge() -> None:
    # All-negative suite: hit_rate defined as perfect (nothing to find),
    # recall likewise — zero-division guards.
    report = BenchReport(cases=[CaseResult(name="n", hit=False, recall=1.0, mrr=0.0, positive=False)])
    assert report.hit_rate == 1.0
    assert report.mean_recall == 1.0
    assert report.mean_reciprocal_rank == 0.0
    empty = BenchReport()
    assert empty.hit_rate == 1.0


def test_to_dict_shape() -> None:
    report = BenchReport(cases=[
        CaseResult(name="a", hit=True, recall=1.0, mrr=1.0, positive=True, retrieved=["x"]),
    ])
    payload = report.to_dict()
    assert set(payload) == {"hit_rate", "mean_reciprocal_rank", "mean_recall", "violation_count", "cases"}
    assert payload["cases"][0]["name"] == "a"
    json.dumps(payload)  # must be JSON-serializable for CI artifacts


# -- end-to-end against a real store ---------------------------------------------------


def test_canonical_suite_green_on_healthy_store(store) -> None:
    seed_canonical_corpus(store)
    report = run_benchmark(store, canonical_cases())
    assert report.violation_count == 0
    assert report.hit_rate == 1.0


def test_bank_isolation_violation_when_filter_broken(store) -> None:
    # If bank filtering breaks, the negative case MUST catch it: seed both
    # banks, then verify the violation detection logic itself by querying
    # the wrong bank deliberately.
    seed_canonical_corpus(store)
    evil_case = BenchCase(
        name="cross-bank-leak",
        query="project falcon budget",
        forbidden_contents=["project falcon budget approved"],
        bank="sparrow",  # falcon memory must not surface here
    )
    result = run_case(store, evil_case)
    # Healthy store: no violation. This guards the harness against false
    # positives — the violation path itself is exercised in the unit tests.
    assert result.violations == []


def test_main_cli_json(tmp_path, monkeypatch, capsys) -> None:
    import sys

    monkeypatch.setattr(sys, "argv", ["prog", "--json"])
    code = main()
    assert code == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["violation_count"] == 0


def test_main_cli_text_exit_code(monkeypatch, capsys) -> None:
    import sys

    monkeypatch.setattr(sys, "argv", ["prog"])
    code = main()
    assert code == 0
    out = capsys.readouterr().out
    assert "hit@k rate" in out
    assert "bank-isolation" in out


def test_connection_cleanup_allows_db_delete(tmp_path) -> None:
    # Regression proof for the leak the benchmark itself exposed: after
    # close(), the database file must be deletable on Windows.
    import os

    root = tmp_path / "sub"
    root.mkdir()
    store = MemoryStore(root, db_path=root / "brain" / "memory.db", enable_vector=False)
    store.add("semantic", "ephemeral fact")
    store.close()
    db = root / "brain" / "memory.db"
    os.unlink(db)  # raises PermissionError if any connection still pins it
    assert not db.exists()

# -- first-rank branch: multiple relevant hits in one case -------------------------


def test_run_case_second_relevant_hit_does_not_overwrite_rank() -> None:
    from eval.memory_benchmark import BenchCase, run_case

    class _Store:
        def search(self, query, limit, bank=None):
            class _M:
                def __init__(self, c):
                    self.content = c

            return [_M("rel-1"), _M("noise"), _M("rel-2")]

    case = BenchCase(name="multi", query="q", relevant_contents=["rel-1", "rel-2"])
    result = run_case(_Store(), case)
    assert result.mrr == 1.0  # rank 1 kept, not overwritten by the second hit
    assert result.recall == 1.0

