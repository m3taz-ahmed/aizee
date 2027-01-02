#!/usr/bin/env python3
"""Tests for runtime/plandag — versioned plan DAG with typed outcomes and revocation."""
from __future__ import annotations

import pytest

from runtime.plandag import (
    Objective,
    ObjectiveOutcome,
    ObjectiveStatus,
    PlanDAG,
    PlanError,
    PlanFact,
    can_transition,
    validate_graph,
)


def obj(oid, **kwargs) -> Objective:
    return Objective(id=oid, title=f"title-{oid}", **kwargs)


def fact(fid, producer, **kwargs) -> PlanFact:
    return PlanFact(id=fid, producer_id=producer, **kwargs)


def committed_dag(*objectives) -> PlanDAG:
    dag = PlanDAG()
    dag.commit(list(objectives), expected_revision=0)
    return dag


# -- validation -----------------------------------------------------------------


def test_duplicate_ids_rejected():
    with pytest.raises(PlanError, match="duplicate"):
        validate_graph([obj("a"), obj("a")])


def test_missing_refs_rejected():
    with pytest.raises(PlanError, match="unknown"):
        validate_graph([obj("a", blocked_by=["ghost"])])


def test_forward_refs_valid_within_same_commit():
    """a depends on b declared later in the same commit — legal."""
    validate_graph([obj("a", blocked_by=["b"]), obj("b")])


def test_self_edge_rejected():
    with pytest.raises(PlanError, match="itself"):
        validate_graph([obj("a", blocked_by=["a"])])


def test_cycle_rejected():
    with pytest.raises(PlanError, match="cycle"):
        validate_graph([obj("a", blocked_by=["b"]), obj("b", blocked_by=["a"])])


def test_indirect_cycle_rejected():
    with pytest.raises(PlanError, match="cycle"):
        validate_graph([
            obj("a", blocked_by=["b"]),
            obj("b", blocked_by=["c"]),
            obj("c", blocked_by=["a"]),
        ])


def test_dag_without_cycle_valid():
    validate_graph([
        obj("a", blocked_by=["b", "c"]),
        obj("b", blocked_by=["c"]),
        obj("c"),
    ])


def test_parent_ref_missing_rejected():
    with pytest.raises(PlanError, match="unknown"):
        validate_graph([obj("a", parent_id="ghost")])


# -- commit semantics --------------------------------------------------------------


def test_commit_increments_revision():
    dag = committed_dag(obj("a"))
    assert dag.revision == 1


def test_stale_revision_rejected():
    dag = committed_dag(obj("a"))
    with pytest.raises(PlanError, match="stale|revision"):
        dag.commit([obj("a")], expected_revision=0)
    with pytest.raises(PlanError, match="stale|revision"):
        dag.commit([obj("a")], expected_revision=99)


def test_replan_cannot_drop_active():
    dag = committed_dag(obj("a"), obj("b"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    with pytest.raises(PlanError, match="drops"):
        dag.commit([obj("b")], expected_revision=dag.revision)


def test_replan_cannot_rewrite_completed():
    dag = committed_dag(obj("a"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "a", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.OBJECTIVE_MET, evidence_refs=["/workspace/evidence.md"],
    )
    replacement = obj("a")
    replacement.status = ObjectiveStatus.COMPLETED  # status matches but outcome differs
    with pytest.raises(PlanError, match="rewrites"):
        dag.commit([replacement], expected_revision=dag.revision)


def test_replan_can_change_pending():
    dag = committed_dag(obj("a"), obj("b"))
    dag.commit([obj("a"), obj("b"), obj("c")], expected_revision=1)
    assert "c" in dag.objectives
    assert dag.revision == 2


def test_replan_preserving_active_unchanged_passes():
    dag = committed_dag(obj("a"), obj("b"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    active = obj("a")
    active.status = ObjectiveStatus.IN_PROGRESS
    dag.commit([active, obj("b"), obj("c")], expected_revision=dag.revision)
    assert dag.revision == 3


# -- transitions ------------------------------------------------------------------


def test_legal_transition_map():
    assert can_transition(ObjectiveStatus.PENDING, ObjectiveStatus.IN_PROGRESS)
    assert can_transition(ObjectiveStatus.BLOCKED, ObjectiveStatus.IN_PROGRESS)
    assert not can_transition(ObjectiveStatus.COMPLETED, ObjectiveStatus.IN_PROGRESS)
    assert not can_transition(ObjectiveStatus.PENDING, ObjectiveStatus.COMPLETED)


def test_unknown_objective_rejected():
    dag = committed_dag(obj("a"))
    with pytest.raises(PlanError, match="unknown objective"):
        dag.update_objective("ghost", ObjectiveStatus.IN_PROGRESS)


def test_completion_requires_typed_outcome():
    dag = committed_dag(obj("a"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    with pytest.raises(PlanError, match="typed outcome"):
        dag.update_objective("a", ObjectiveStatus.COMPLETED, evidence_refs=["/w/e.md"])


def test_completion_rejects_failure_outcome():
    dag = committed_dag(obj("a"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    with pytest.raises(PlanError, match="typed outcome"):
        dag.update_objective(
            "a", ObjectiveStatus.COMPLETED,
            outcome=ObjectiveOutcome.INFRASTRUCTURE_ERROR, evidence_refs=["/w/e.md"],
        )


def test_completion_requires_evidence():
    dag = committed_dag(obj("a"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    with pytest.raises(PlanError, match="evidence"):
        dag.update_objective("a", ObjectiveStatus.COMPLETED, outcome=ObjectiveOutcome.FINDING)


def test_no_finding_is_valid_completion():
    """A tested surface with zero findings is information, not failure."""
    dag = committed_dag(obj("a"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    updated = dag.update_objective(
        "a", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.NO_FINDING, evidence_refs=["/workspace/scan-notes.md"],
    )
    assert updated.status == ObjectiveStatus.COMPLETED
    assert updated.outcome == ObjectiveOutcome.NO_FINDING


def test_block_requires_failure_outcome():
    dag = committed_dag(obj("a"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    with pytest.raises(PlanError, match="failure outcome"):
        dag.update_objective("a", ObjectiveStatus.BLOCKED, notes="x")


def test_block_requires_reason():
    dag = committed_dag(obj("a"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    with pytest.raises(PlanError, match="reason"):
        dag.update_objective(
            "a", ObjectiveStatus.BLOCKED, outcome=ObjectiveOutcome.INFRASTRUCTURE_ERROR
        )


def test_block_then_retry():
    dag = committed_dag(obj("a"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "a", ObjectiveStatus.BLOCKED,
        outcome=ObjectiveOutcome.INCONCLUSIVE, notes="scanner crashed",
    )
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    assert dag.objectives["a"].status == ObjectiveStatus.IN_PROGRESS


def test_start_requires_prerequisites():
    dag = committed_dag(obj("a", blocked_by=["b"]), obj("b"))
    with pytest.raises(PlanError, match="prerequisites"):
        dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)


def test_start_after_prerequisite_completed():
    dag = committed_dag(obj("a", blocked_by=["b"]), obj("b"))
    dag.update_objective("b", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "b", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.OBJECTIVE_MET, evidence_refs=["/w/e.md"],
    )
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    assert dag.objectives["a"].status == ObjectiveStatus.IN_PROGRESS


# -- readiness ------------------------------------------------------------------


def test_ready_frontier_simple():
    dag = committed_dag(obj("a", priority=2), obj("b", priority=1))
    frontier = dag.ready_frontier()
    assert [o.id for o in frontier] == ["b", "a"]


def test_ready_excludes_non_leaf():
    dag = committed_dag(obj("parent"), obj("child", parent_id="parent"))
    frontier = dag.ready_frontier()
    assert [o.id for o in frontier] == ["child"]


def test_ready_excludes_unmet():
    dag = committed_dag(obj("a", blocked_by=["b"]), obj("b"))
    frontier = dag.ready_frontier()
    assert [o.id for o in frontier] == ["b"]


def test_ready_excludes_in_progress():
    dag = committed_dag(obj("a"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    assert dag.ready_frontier() == []


def test_any_of_one_completed_member_satisfies():
    dag = committed_dag(obj("a", any_of=[["b", "c"]]), obj("b"), obj("c"))
    dag.update_objective("c", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "c", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.OBJECTIVE_MET, evidence_refs=["/w/e.md"],
    )
    assert dag.is_ready(dag.objectives["a"])


def test_any_of_no_completed_member_unmet():
    dag = committed_dag(obj("a", any_of=[["b", "c"]]), obj("b"), obj("c"))
    unmet = dag.unmet_prerequisites(dag.objectives["a"])
    assert any("any_of" in item for item in unmet)


# -- facts ------------------------------------------------------------------


def test_record_fact_requires_completed_producer():
    dag = committed_dag(obj("a"))
    with pytest.raises(PlanError, match="not completed"):
        dag.record_fact(fact("f1", "a", verified=True, evidence_refs=["/w/e.md"]))


def test_record_fact_unknown_producer():
    dag = committed_dag(obj("a"))
    with pytest.raises(PlanError, match="unknown producer"):
        dag.record_fact(fact("f1", "ghost"))


def test_verified_fact_requires_evidence():
    dag = committed_dag(obj("a"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "a", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.OBJECTIVE_MET, evidence_refs=["/w/e.md"],
    )
    with pytest.raises(PlanError, match="evidence"):
        dag.record_fact(fact("f1", "a", verified=True))


def test_fact_satisfies_prerequisite():
    dag = committed_dag(obj("a", required_fact_ids=["f1"]), obj("b"))
    dag.update_objective("b", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "b", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.FINDING, evidence_refs=["/w/evidence.md"],
    )
    dag.record_fact(fact("f1", "b", verified=True, evidence_refs=["/w/evidence.md"]))
    assert dag.is_ready(dag.objectives["a"])


def test_unverified_fact_not_satisfied():
    f = fact("f1", "b", verified=False, evidence_refs=["/w/e.md"])
    assert not f.satisfies


def test_fact_without_evidence_not_satisfied():
    f = fact("f1", "b", verified=True)
    assert not f.satisfies


# -- revocation ------------------------------------------------------------------


def _dag_with_fact() -> PlanDAG:
    dag = committed_dag(obj("consumer", required_fact_ids=["f1"]), obj("producer"))
    dag.update_objective("producer", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "producer", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.FINDING, evidence_refs=["/w/e.md"],
    )
    dag.record_fact(fact("f1", "producer", verified=True, evidence_refs=["/w/e.md"]))
    dag.update_objective("consumer", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "consumer", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.OBJECTIVE_MET, evidence_refs=["/w/c.md"],
    )
    return dag


def test_revoke_reopens_completed_dependent():
    dag = _dag_with_fact()
    invalidated = dag.revoke_fact("f1", "evidence disproven")
    assert "consumer" in invalidated
    consumer = dag.objectives["consumer"]
    assert consumer.status == ObjectiveStatus.BLOCKED
    assert consumer.outcome == ObjectiveOutcome.INVALIDATED


def test_revoke_requires_reason():
    dag = _dag_with_fact()
    with pytest.raises(PlanError, match="reason"):
        dag.revoke_fact("f1", "  ")


def test_revoke_unknown_fact():
    dag = _dag_with_fact()
    with pytest.raises(PlanError, match="unknown fact"):
        dag.revoke_fact("ghost", "reason")


def test_revoke_cascades_to_downstream_facts():
    """Facts produced by invalidated objectives become invalid transitively."""
    dag = _dag_with_fact()
    dag.record_fact(fact("f2", "consumer", verified=True, evidence_refs=["/w/c.md"]))
    dag.revoke_fact("f1", "disproven")
    assert dag.facts["f2"].revoked


def test_revoke_cascades_through_objective_dependencies():
    """An objective depending on the invalidated objective loses its prerequisite."""
    dag = committed_dag(
        obj("downstream", blocked_by=["consumer"]),
        obj("consumer", required_fact_ids=["f1"]),
        obj("producer"),
    )
    dag.update_objective("producer", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "producer", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.FINDING, evidence_refs=["/w/e.md"],
    )
    dag.record_fact(fact("f1", "producer", verified=True, evidence_refs=["/w/e.md"]))
    dag.update_objective("consumer", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "consumer", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.OBJECTIVE_MET, evidence_refs=["/w/c.md"],
    )
    dag.update_objective("downstream", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "downstream", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.OBJECTIVE_MET, evidence_refs=["/w/d.md"],
    )
    invalidated = dag.revoke_fact("f1", "disproven")
    assert "consumer" in invalidated
    assert "downstream" in invalidated  # transitive through the objective edge


def test_revoke_does_not_touch_pending():
    dag = committed_dag(obj("consumer", required_fact_ids=["f1"]), obj("producer"))
    dag.update_objective("producer", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "producer", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.FINDING, evidence_refs=["/w/e.md"],
    )
    dag.record_fact(fact("f1", "producer", verified=True, evidence_refs=["/w/e.md"]))
    invalidated = dag.revoke_fact("f1", "disproven")
    assert invalidated == []  # consumer was never started — nothing to reopen


def test_revoked_fact_record_remains():
    dag = _dag_with_fact()
    dag.revoke_fact("f1", "evidence was fabricated")
    fact = dag.facts["f1"]
    assert fact.revoked
    assert fact.revoke_reason == "evidence was fabricated"
    assert not fact.satisfies


# -- parent completion ----------------------------------------------------------


def test_parent_completion_requires_all_children_resolved():
    dag = committed_dag(
        obj("parent"),
        obj("child1", parent_id="parent"),
        obj("child2", parent_id="parent"),
    )
    assert not dag.check_parent_completion("parent")
    dag.update_objective("child1", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "child1", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.OBJECTIVE_MET, evidence_refs=["/w/e.md"],
    )
    assert not dag.check_parent_completion("parent")
    dag.update_objective("child2", ObjectiveStatus.CANCELLED)
    assert dag.check_parent_completion("parent")


def test_parent_completion_no_children_false():
    dag = committed_dag(obj("solo"))
    assert not dag.check_parent_completion("solo")


# -- serialization round-trip ---------------------------------------------------


def test_serialization_round_trip():
    dag = _dag_with_fact()
    payload = dag.to_dict()
    restored = PlanDAG.from_dict(payload)
    assert restored.revision == dag.revision
    assert restored.objectives["consumer"].outcome == ObjectiveOutcome.OBJECTIVE_MET
    assert restored.facts["f1"].verified
    assert restored.objectives["consumer"].required_fact_ids == ["f1"]


def test_objective_any_of_round_trip():
    original = obj("a", any_of=[["b", "c"], ["d"]])
    restored = Objective.from_dict(original.to_dict())
    assert restored.any_of == [["b", "c"], ["d"]]


def test_fact_round_trip_revoked():
    original = fact("f1", "p", verified=True, evidence_refs=["/w/e.md"])
    original.revoked = True
    original.revoke_reason = "why"
    restored = PlanFact.from_dict(original.to_dict())
    assert restored.revoked
    assert restored.revoke_reason == "why"


def test_unsatisfied_fact_reports_unmet():
    dag = committed_dag(obj("a", required_fact_ids=["f1"]), obj("b"))
    dag.update_objective("b", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "b", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.OBJECTIVE_MET, evidence_refs=["/w/e.md"],
    )
    dag.record_fact(fact("f1", "b", verified=False))  # recorded but unverified
    unmet = dag.unmet_prerequisites(dag.objectives["a"])
    assert any("not satisfied" in item for item in unmet)


def test_illegal_transition_rejected():
    dag = committed_dag(obj("a"))
    with pytest.raises(PlanError, match="cannot move"):
        dag.update_objective("a", ObjectiveStatus.COMPLETED,
                             outcome=ObjectiveOutcome.FINDING, evidence_refs=["/w/e.md"])


def test_notes_persisted_on_transition():
    dag = committed_dag(obj("a"))
    dag.update_objective("a", ObjectiveStatus.IN_PROGRESS, notes="started by recon")
    assert dag.objectives["a"].notes == "started by recon"


def test_unrecorded_fact_reports_unmet():
    dag = committed_dag(obj("a", required_fact_ids=["never-recorded"]))
    unmet = dag.unmet_prerequisites(dag.objectives["a"])
    assert any("not recorded" in item for item in unmet)


# -- scoped negative facts -----------------------------------------------------


def _dag_with_completed_producer() -> PlanDAG:
    dag = committed_dag(obj("probe"))
    dag.update_objective("probe", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "probe", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.NO_FINDING, evidence_refs=["/w/scan.log"],
    )
    return dag


def test_negative_fact_requires_scope():
    from runtime.plandag import FactPolarity

    dag = _dag_with_completed_producer()
    with pytest.raises(PlanError, match="observation scope"):
        dag.record_fact(fact(
            "f1", "probe", verified=True, evidence_refs=["/w/scan.log"],
            polarity=FactPolarity.NEGATIVE,
        ))


def test_negative_fact_requires_surface_and_method_keys():
    from runtime.plandag import FactPolarity

    dag = _dag_with_completed_producer()
    with pytest.raises(PlanError, match="observation scope"):
        dag.record_fact(fact(
            "f1", "probe", verified=True, evidence_refs=["/w/scan.log"],
            polarity=FactPolarity.NEGATIVE, scope={"surface": "/api/users"},
        ))
    with pytest.raises(PlanError, match="observation scope"):
        dag.record_fact(fact(
            "f2", "probe", verified=True, evidence_refs=["/w/scan.log"],
            polarity=FactPolarity.NEGATIVE, scope={"method": "fuzz", "surface": "  "},
        ))


def test_negative_fact_with_full_scope_records():
    from runtime.plandag import FactPolarity

    dag = _dag_with_completed_producer()
    recorded = dag.record_fact(fact(
        "f1", "probe", verified=True, evidence_refs=["/w/scan.log"],
        polarity=FactPolarity.NEGATIVE,
        scope={"surface": "/api/users", "method": "sqlmap-scan", "principal": "user-role"},
    ))
    assert recorded.polarity is FactPolarity.NEGATIVE
    assert recorded.scope["principal"] == "user-role"
    assert recorded.satisfies


def test_scope_empty_values_rejected_for_either_polarity():
    from runtime.plandag import FactPolarity

    dag = _dag_with_completed_producer()
    with pytest.raises(PlanError, match="non-empty"):
        dag.record_fact(fact(
            "f1", "probe", verified=True, evidence_refs=["/w/e.md"],
            polarity=FactPolarity.NEGATIVE,
            scope={"surface": "/x", "method": "scan", "principal": ""},
        ))
    with pytest.raises(PlanError, match="non-empty"):
        dag.record_fact(fact(
            "f2", "probe", verified=True, evidence_refs=["/w/e.md"],
            scope={"note": "  "},
        ))


def test_positive_fact_needs_no_scope():
    dag = _dag_with_completed_producer()
    recorded = dag.record_fact(fact("f1", "probe", verified=True, evidence_refs=["/w/e.md"]))
    assert recorded.polarity.value == "positive"
    assert recorded.scope == {}


def test_recorded_at_stamped_when_empty():
    dag = _dag_with_completed_producer()
    recorded = dag.record_fact(fact("f1", "probe", verified=True, evidence_refs=["/w/e.md"]))
    assert recorded.recorded_at
    again = dag.record_fact(fact("f2", "probe", verified=True, evidence_refs=["/w/e.md"], recorded_at="2020-01-01T00:00:00+00:00"))
    assert again.recorded_at == "2020-01-01T00:00:00+00:00"


def test_fact_scope_serialization_roundtrip():
    from runtime.plandag import FactPolarity

    original = PlanFact(
        id="f1", producer_id="p", verified=True, evidence_refs=["/w/e.md"],
        polarity=FactPolarity.NEGATIVE,
        scope={"surface": "/api", "method": "review"}, recorded_at="2026-01-01T00:00:00+00:00",
    )
    restored = PlanFact.from_dict(original.to_dict())
    assert restored.polarity is FactPolarity.NEGATIVE
    assert restored.scope == {"surface": "/api", "method": "review"}
    assert restored.recorded_at == "2026-01-01T00:00:00+00:00"


def test_legacy_fact_rows_default_positive_scopeless():
    legacy = {"id": "f1", "producer_id": "p", "statement": "x", "verified": True}
    restored = PlanFact.from_dict(legacy)
    assert restored.polarity.value == "positive"
    assert restored.scope == {}
    assert restored.recorded_at == ""


def test_fact_from_dict_non_dict_scope_becomes_empty():
    restored = PlanFact.from_dict({"id": "f", "producer_id": "p", "scope": "bogus"})
    assert restored.scope == {}


def test_negative_fact_revocation_still_cascades():
    from runtime.plandag import FactPolarity

    dag = committed_dag(obj("probe"), obj("consumer", required_fact_ids=["f1"]))
    dag.update_objective("probe", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "probe", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.NO_FINDING, evidence_refs=["/w/scan.log"],
    )
    dag.record_fact(fact(
        "f1", "probe", verified=True, evidence_refs=["/w/scan.log"],
        polarity=FactPolarity.NEGATIVE,
        scope={"surface": "/api/users", "method": "scan"},
    ))
    dag.update_objective("consumer", ObjectiveStatus.IN_PROGRESS)
    dag.update_objective(
        "consumer", ObjectiveStatus.COMPLETED,
        outcome=ObjectiveOutcome.OBJECTIVE_MET, evidence_refs=["/w/c.md"],
    )
    invalidated = dag.revoke_fact("f1", "scope was wrong — scan never covered POST bodies")
    assert "consumer" in invalidated
    assert dag.facts["f1"].revoked
