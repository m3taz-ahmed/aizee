#!/usr/bin/env python3
"""Memory retrieval benchmark harness (mem0/graphiti adoption).

mem0 and graphiti both treat memory quality as *measured*, never assumed:
they ship benchmarks that seed a corpus, run queries with known
ground-truth relevant memories, and report standard IR metrics. Without
that harness, a retrieval regression (an overeager filter, a broken FTS
trigger, a namespace leak) ships silently.

This harness is deterministic — no LLM, no network. It measures the FTS5
retrieval path that is always available in CI (vector search is optional
and orthogonal). Metrics per query:

- ``hit@k``     — did any relevant memory appear in the top-k?
- ``recall@k``  — fraction of relevant memories retrieved in top-k
- ``mrr``       — reciprocal rank of the first relevant hit (0 if absent)

Negative cases matter as much as positive ones: a memory that must NOT
surface (invalidated, wrong bank, tombstoned) counts as a violation when
it appears — mem0's accuracy regressions were mostly over-retrieval.

Usage::

    python -m eval.memory_benchmark [--json]
"""

from __future__ import annotations

import json
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@dataclass
class BenchCase:
    """One query with ground-truth relevance judgments."""

    name: str
    query: str
    relevant_contents: list[str] = field(default_factory=list)
    forbidden_contents: list[str] = field(default_factory=list)
    bank: str | None = None
    k: int = 5


@dataclass
class CaseResult:
    """Metrics for one benchmark case."""

    name: str
    hit: bool
    recall: float
    mrr: float
    positive: bool = True  # False for pure negative (violation-only) cases
    violations: list[str] = field(default_factory=list)
    retrieved: list[str] = field(default_factory=list)


@dataclass
class BenchReport:
    """Aggregate benchmark outcome."""

    cases: list[CaseResult] = field(default_factory=list)

    @property
    def hit_rate(self) -> float:
        positive = [c for c in self.cases if c.positive]
        if not positive:
            return 1.0
        return sum(1 for c in positive if c.hit) / len(positive)

    @property
    def mean_reciprocal_rank(self) -> float:
        positive = [c for c in self.cases if c.positive]
        if not positive:
            return 0.0
        return sum(c.mrr for c in positive) / len(positive)

    @property
    def mean_recall(self) -> float:
        positive = [c for c in self.cases if c.positive]
        if not positive:
            return 1.0
        return sum(c.recall for c in positive) / len(positive)

    @property
    def violation_count(self) -> int:
        return sum(len(c.violations) for c in self.cases)

    def to_dict(self) -> dict[str, Any]:
        return {
            "hit_rate": round(self.hit_rate, 4),
            "mean_reciprocal_rank": round(self.mean_reciprocal_rank, 4),
            "mean_recall": round(self.mean_recall, 4),
            "violation_count": self.violation_count,
            "cases": [
                {
                    "name": c.name,
                    "hit": c.hit,
                    "recall": round(c.recall, 4),
                    "mrr": round(c.mrr, 4),
                    "violations": c.violations,
                    "retrieved": c.retrieved,
                }
                for c in self.cases
            ],
        }


def run_case(store: Any, case: BenchCase) -> CaseResult:
    """Execute one benchmark case against a store-like object."""
    results = store.search(case.query, limit=case.k, bank=case.bank)
    retrieved = [m.content for m in results]
    first_rank = 0
    hits = 0
    for idx, content in enumerate(retrieved, start=1):
        if content in case.relevant_contents:
            hits += 1
            if not first_rank:
                first_rank = idx
    violations = [c for c in retrieved if c in case.forbidden_contents]
    relevant_found = sum(1 for c in case.relevant_contents if c in retrieved)
    return CaseResult(
        name=case.name,
        hit=bool(first_rank),
        positive=bool(case.relevant_contents),
        recall=relevant_found / len(case.relevant_contents) if case.relevant_contents else 1.0,
        mrr=1.0 / first_rank if first_rank else 0.0,
        violations=violations,
        retrieved=retrieved,
    )


def run_benchmark(store: Any, cases: list[BenchCase]) -> BenchReport:
    """Run every case and aggregate."""
    report = BenchReport()
    for case in cases:
        report.cases.append(run_case(store, case))
    return report


# ---------------------------------------------------------------------------
# Canonical corpus — exercises the behaviors most prone to silent regression
# ---------------------------------------------------------------------------

def seed_canonical_corpus(store: Any) -> dict[str, str]:
    """Seed the standard corpus; returns a label-to-memory-id map."""
    ids: dict[str, str] = {}
    ids["deploy"] = store.add(
        "procedural", "deploy pipeline runs migrations before restart", source="wiki"
    ).id
    ids["backup"] = store.add(
        "procedural", "nightly backup snapshot retention is thirty days", source="wiki"
    ).id
    ids["color"] = store.add("semantic", "the deployment badge color is green", source="obs").id
    ids["stale"] = store.add(
        "semantic", "the deployment badge color is orange", source="obs-old"
    ).id
    ids["secret_project"] = store.add(
        "semantic", "project falcon budget approved", source="x", bank="falcon"
    ).id
    ids["public_project"] = store.add(
        "semantic", "project sparrow newsletter shipped", source="y", bank="sparrow"
    ).id
    # Invalidate the stale color fact — superseded facts must not outrank
    # or crowd out the current truth (temporal discipline).
    store.invalidate(ids["stale"])
    return ids


def canonical_cases() -> list[BenchCase]:
    """The standard case suite matching :func:`seed_canonical_corpus`."""
    return [
        BenchCase(
            name="exact-procedural",
            query="deploy pipeline migrations",
            relevant_contents=["deploy pipeline runs migrations before restart"],
        ),
        BenchCase(
            name="retention-fact",
            query="backup snapshot retention",
            relevant_contents=["nightly backup snapshot retention is thirty days"],
        ),
        BenchCase(
            name="superseded-not-preferred",
            query="deployment badge color",
            relevant_contents=["the deployment badge color is green"],
        ),
        BenchCase(
            name="bank-isolation",
            query="project budget newsletter",
            forbidden_contents=["project falcon budget approved"],
            bank="sparrow",
        ),
    ]


def main() -> int:
    """CLI entry: seed a throwaway store, run the canonical suite, report."""
    from memory.store import MemoryStore

    json_out = "--json" in sys.argv
    # ignore_cleanup_errors: the tempdir is throwaway scratch space, and
    # Windows transiently locks freshly-written files (Defender/indexer
    # races) — a 200ms antivirus hold must not fail a retrieval-quality
    # gate. Real connection leaks are caught by the dedicated regression
    # tests, which probe deletion deterministically instead of racing.
    with tempfile.TemporaryDirectory(prefix="membench-", ignore_cleanup_errors=True) as td:
        root = Path(td)
        store = MemoryStore(root, db_path=root / "brain" / "memory.db", enable_vector=False)
        try:
            seed_canonical_corpus(store)
            report = run_benchmark(store, canonical_cases())
        finally:
            store.close()
    payload = report.to_dict()
    if json_out:
        print(json.dumps(payload, indent=2))
    else:
        print(f"hit@k rate:        {payload['hit_rate']}")
        print(f"mean recall:       {payload['mean_recall']}")
        print(f"mean MRR:          {payload['mean_reciprocal_rank']}")
        print(f"violations:        {payload['violation_count']}")
        for case, result in zip(payload["cases"], report.cases, strict=True):
            # A case passes when nothing forbidden surfaced AND (for positive
            # cases) the relevant memory was found. Negative-only cases have
            # no hit requirement — their whole point is absence.
            passed = not case["violations"] and (case["hit"] or not result.positive)
            marker = "ok" if passed else "FAIL"
            print(f"  [{marker}] {case['name']}: recall={case['recall']} mrr={case['mrr']}")
    # Nonzero exit when retrieval visibly regresses — the harness is a gate.
    return 1 if report.violation_count or report.hit_rate < 1.0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
