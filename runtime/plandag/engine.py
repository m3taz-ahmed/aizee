#!/usr/bin/env python3
"""Versioned plan-DAG engine: validation, transitions, facts, invalidation.

Ported from the bittersecurity/decepticon study (``red-team/opplan-dag.md``):

- ``commit`` submits the complete graph with an ``expected_revision`` —
  a stale revision is rejected (optimistic concurrency), and a replan may
  change pending or blocked work but cannot silently rewrite active,
  completed or cancelled objectives.
- The graph rejects duplicate or missing ids, self-edges and cycles.
- Execution status and result are separate: a completed objective records
  a typed outcome plus existing evidence paths; infrastructure errors,
  inconclusive work and scope refusals BLOCK the objective with a reason —
  they never become findings or successful coverage.
- ``record_fact`` requires a completed producer and evidence paths; it
  cannot establish the artifact's contents are true — the orchestrator
  must still inspect them.
- ``revoke_fact`` invalidates the fact and transitively blocks dependent
  objectives — including completed ones, which is how ``completed``
  reopens — plus downstream facts produced by those objectives. An
  objective with another satisfied ``any_of`` route remains valid.
- A specialist can receive only a ready leaf objective, and readiness
  never grants scope or tool authorization.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from runtime.plandag.models import (
    COMPLETED_OUTCOMES,
    FAILURE_OUTCOMES,
    NEGATIVE_SCOPE_REQUIRED_KEYS,
    PREREQUISITE_BOUND_STATUSES,
    RESOLVED_STATUSES,
    FactPolarity,
    Objective,
    ObjectiveOutcome,
    ObjectiveStatus,
    PlanError,
    PlanFact,
    can_transition,
)


def validate_graph(objectives: list[Objective]) -> None:
    """Reject malformed graphs: duplicate/missing ids, self-edges, cycles.

    Forward references are valid within the same commit — validation is
    over the complete graph, not submission order.
    """
    ids = [obj.id for obj in objectives]
    duplicates = sorted({oid for oid in ids if ids.count(oid) > 1})
    if duplicates:
        raise PlanError(
            "PLAN_DUPLICATE_IDS",
            f"duplicate objective ids: {', '.join(duplicates)}",
            context={"duplicates": duplicates},
        )
    known = set(ids)
    for obj in objectives:
        refs = set(obj.blocked_by) | {ref for group in obj.any_of for ref in group}
        if obj.parent_id:
            refs.add(obj.parent_id)
        missing = sorted(refs - known)
        if missing:
            raise PlanError(
                "PLAN_MISSING_REFS",
                f"objective {obj.id} references unknown objectives: {', '.join(missing)}",
                context={"objective": obj.id, "missing": missing},
            )
        if obj.id in refs:
            raise PlanError(
                "PLAN_SELF_EDGE",
                f"objective {obj.id} depends on itself",
                context={"objective": obj.id},
            )
    _check_cycles(objectives)


def _dependency_edges(objectives: list[Objective]) -> dict[str, set[str]]:
    """objective -> every objective it depends on (facts resolve to producers)."""
    edges: dict[str, set[str]] = {}
    for obj in objectives:
        deps = set(obj.blocked_by)
        for group in obj.any_of:
            deps.update(group)
        if obj.parent_id:
            deps.add(obj.parent_id)
        edges[obj.id] = deps
    return edges


def _check_cycles(objectives: list[Objective]) -> None:
    edges = _dependency_edges(objectives)
    visited: set[str] = set()
    in_stack: set[str] = set()

    def visit(node: str, trail: list[str]) -> None:
        if node in in_stack:
            cycle = " -> ".join([*trail, node])
            raise PlanError(
                "PLAN_CYCLE",
                f"dependency cycle detected: {cycle}",
                context={"cycle": cycle},
            )
        if node in visited:
            return
        in_stack.add(node)
        for dep in edges.get(node, set()):
            visit(dep, [*trail, node])
        in_stack.discard(node)
        visited.add(node)

    for obj in objectives:
        visit(obj.id, [])


class PlanDAG:
    """An in-memory versioned plan graph.

    Persistence is the caller's concern (serialize ``to_dict``); the engine
    owns validation, transitions and invalidation semantics.
    """

    def __init__(self) -> None:
        self.objectives: dict[str, Objective] = {}
        self.facts: dict[str, PlanFact] = {}
        self.revision: int = 0

    # -- serialization ---------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "revision": self.revision,
            "objectives": [obj.to_dict() for obj in self.objectives.values()],
            "facts": [fact.to_dict() for fact in self.facts.values()],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> PlanDAG:
        dag = cls()
        dag.revision = int(payload.get("revision", 0))
        for raw in payload.get("objectives", []):
            obj = Objective.from_dict(raw)
            dag.objectives[obj.id] = obj
        for raw in payload.get("facts", []):
            fact = PlanFact.from_dict(raw)
            dag.facts[fact.id] = fact
        return dag

    # -- commit ------------------------------------------------------------------
    def commit(self, objectives: list[Objective], expected_revision: int) -> None:
        """Submit a complete graph revision.

        A replan may change pending or blocked work but cannot rewrite
        active, completed or cancelled objectives: any objective whose
        current status is in-progress/completed/cancelled must appear in
        the new graph with unchanged status, outcome and evidence.
        """
        if expected_revision != self.revision:
            raise PlanError(
                "PLAN_STALE_REVISION",
                f"expected revision {expected_revision} but the plan is at {self.revision}",
                context={"expected": expected_revision, "actual": self.revision},
            )
        validate_graph(objectives)
        incoming = {obj.id: obj for obj in objectives}
        for existing in self.objectives.values():
            if existing.status in (
                ObjectiveStatus.IN_PROGRESS,
                ObjectiveStatus.COMPLETED,
                ObjectiveStatus.CANCELLED,
            ):
                replacement = incoming.get(existing.id)
                if replacement is None:
                    raise PlanError(
                        "PLAN_REWRITE_ACTIVE",
                        f"replan drops {existing.status.value} objective {existing.id}",
                        context={"objective": existing.id},
                    )
                if (
                    replacement.status != existing.status
                    or replacement.outcome != existing.outcome
                    or replacement.evidence_refs != existing.evidence_refs
                ):
                    raise PlanError(
                        "PLAN_REWRITE_ACTIVE",
                        f"replan silently rewrites {existing.status.value} objective {existing.id}",
                        context={"objective": existing.id},
                    )
        self.objectives = {obj.id: obj for obj in objectives}
        self.revision += 1

    # -- prerequisites -------------------------------------------------------------
    def unmet_prerequisites(self, obj: Objective) -> list[str]:
        """Human-readable list of unmet prerequisites (empty when ready)."""
        unmet: list[str] = []
        for dep_id in obj.blocked_by:
            dep = self.objectives.get(dep_id)
            if dep is None or dep.status != ObjectiveStatus.COMPLETED:
                unmet.append(f"blocked_by {dep_id} not completed")
        for group in obj.any_of:
            if not any(
                (member := self.objectives.get(ref)) is not None
                and member.status == ObjectiveStatus.COMPLETED
                for ref in group
            ):
                unmet.append(f"any_of {'/'.join(group)} has no completed member")
        for fact_id in obj.required_fact_ids:
            fact = self.facts.get(fact_id)
            if fact is None:
                unmet.append(f"fact {fact_id} not recorded")
            elif not fact.satisfies:
                unmet.append(f"fact {fact_id} not satisfied")
        return unmet

    def is_ready(self, obj: Objective) -> bool:
        """A ready objective is a pending leaf with every prerequisite met."""
        if obj.status != ObjectiveStatus.PENDING:
            return False
        if not self._is_leaf(obj):
            return False
        return not self.unmet_prerequisites(obj)

    def _is_leaf(self, obj: Objective) -> bool:
        return not any(other.parent_id == obj.id for other in self.objectives.values())

    def ready_frontier(self) -> list[Objective]:
        """Pending leaf objectives satisfying all prerequisites, priority-ordered.

        Ready candidates are plan candidates, not authorized tasks — scope
        and evidence checks are the orchestrator's job, not the graph's.
        """
        ready = [obj for obj in self.objectives.values() if self.is_ready(obj)]
        return sorted(ready, key=lambda obj: obj.priority)

    # -- transitions ------------------------------------------------------------
    def update_objective(
        self,
        objective_id: str,
        new_status: ObjectiveStatus,
        outcome: ObjectiveOutcome | None = None,
        evidence_refs: list[str] | None = None,
        notes: str = "",
    ) -> Objective:
        """Move one objective through the legal transition graph.

        Completion requires a typed completed-outcome and existing evidence
        paths. Blocking requires a typed failure outcome and a reason in
        the notes. Prerequisites are re-checked when work starts or
        completes.
        """
        obj = self.objectives.get(objective_id)
        if obj is None:
            raise PlanError(
                "PLAN_UNKNOWN_OBJECTIVE",
                f"unknown objective {objective_id}",
                context={"objective": objective_id},
            )
        if not can_transition(obj.status, new_status):
            raise PlanError(
                "PLAN_ILLEGAL_TRANSITION",
                f"cannot move {objective_id} from {obj.status.value} to {new_status.value}",
                context={"from": obj.status.value, "to": new_status.value},
            )
        if new_status in PREREQUISITE_BOUND_STATUSES:
            unmet = self.unmet_prerequisites(obj)
            if unmet:
                raise PlanError(
                    "PLAN_PREREQUISITES_UNMET",
                    f"objective {objective_id} has unmet prerequisites: {'; '.join(unmet)}",
                    context={"objective": objective_id, "unmet": unmet},
                )
        if new_status == ObjectiveStatus.COMPLETED:
            if outcome not in COMPLETED_OUTCOMES:
                raise PlanError(
                    "PLAN_COMPLETION_NEEDS_OUTCOME",
                    f"completed objective {objective_id} requires a typed outcome "
                    "(finding / no-finding / objective-met)",
                    context={"objective": objective_id},
                )
            if not evidence_refs:
                raise PlanError(
                    "PLAN_COMPLETION_NEEDS_EVIDENCE",
                    f"completed objective {objective_id} requires existing evidence paths",
                    context={"objective": objective_id},
                )
            obj.evidence_refs = list(evidence_refs)
            obj.outcome = outcome
        elif new_status == ObjectiveStatus.BLOCKED:
            if outcome not in FAILURE_OUTCOMES:
                raise PlanError(
                    "PLAN_BLOCK_NEEDS_OUTCOME",
                    f"blocked objective {objective_id} requires a typed failure outcome "
                    "(inconclusive / infrastructure-error / scope-refused)",
                    context={"objective": objective_id},
                )
            if not notes.strip():
                raise PlanError(
                    "PLAN_BLOCK_NEEDS_REASON",
                    f"blocked objective {objective_id} requires a reason in notes",
                    context={"objective": objective_id},
                )
            obj.outcome = outcome
        if notes:
            obj.notes = notes
        obj.status = new_status
        # The original contract: update_objective saves a new revision too, so
        # optimistic concurrency covers incremental mutation, not just replans.
        self.revision += 1
        return obj

    # -- facts ------------------------------------------------------------------
    def record_fact(self, fact: PlanFact) -> PlanFact:
        """Record a fact; the producer must be completed and evidence present.

        This checks structure only — it cannot establish the artifact's
        contents are true. The orchestrator must inspect the evidence.
        """
        producer = self.objectives.get(fact.producer_id)
        if producer is None:
            raise PlanError(
                "PLAN_FACT_UNKNOWN_PRODUCER",
                f"fact {fact.id} names unknown producer {fact.producer_id}",
                context={"fact": fact.id, "producer": fact.producer_id},
            )
        if producer.status != ObjectiveStatus.COMPLETED:
            raise PlanError(
                "PLAN_FACT_PRODUCER_INCOMPLETE",
                f"fact {fact.id} producer {fact.producer_id} is not completed",
                context={"fact": fact.id, "producer": fact.producer_id},
            )
        if fact.verified and not fact.evidence_refs:
            raise PlanError(
                "PLAN_FACT_NEEDS_EVIDENCE",
                f"verified fact {fact.id} requires evidence paths",
                context={"fact": fact.id},
            )
        self._require_honest_scope(fact)
        if not fact.recorded_at:
            fact.recorded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.facts[fact.id] = fact
        return fact

    @staticmethod
    def _require_honest_scope(fact: PlanFact) -> None:
        """Negative claims must name their observation envelope.

        "Nothing found" is not a fact about the world — it is a fact about
        one bounded observation. The scope records that bound; without it the
        claim silently overgeneralizes.
        """
        if fact.polarity is not FactPolarity.NEGATIVE:
            if any(not str(k).strip() or not str(v).strip() for k, v in fact.scope.items()):
                raise PlanError(
                    "PLAN_FACT_SCOPE_EMPTY_VALUES",
                    f"fact {fact.id} scope keys and values must be non-empty",
                    context={"fact": fact.id},
                )
            return
        missing = sorted(NEGATIVE_SCOPE_REQUIRED_KEYS - {k for k, v in fact.scope.items() if v.strip()})
        if missing or not fact.scope:
            raise PlanError(
                "PLAN_FACT_NEGATIVE_NEEDS_SCOPE",
                f"negative fact {fact.id} requires an observation scope — "
                f"missing: {', '.join(missing) or 'surface/method'}. "
                "A negative claim holds only inside its envelope: name the "
                "surface examined and the method used, at minimum",
                context={"fact": fact.id, "missing": missing},
            )
        if any(not str(k).strip() or not str(v).strip() for k, v in fact.scope.items()):
            raise PlanError(
                "PLAN_FACT_SCOPE_EMPTY_VALUES",
                f"fact {fact.id} scope keys and values must be non-empty",
                context={"fact": fact.id},
            )

    def revoke_fact(self, fact_id: str, reason: str) -> list[str]:
        """Invalidate a fact and transitively block everything relying on it.

        Returns the ids of objectives invalidated. Completed objectives are
        moved back to blocked with outcome ``invalidated`` — this is how
        ``completed`` reopens. Facts produced by invalidated objectives
        become invalid transitively, cascading further. An objective with
        another satisfied ``any_of`` route remains valid.
        """
        if not reason.strip():
            raise PlanError(
                "PLAN_REVOKE_NEEDS_REASON",
                "revoking a fact requires a reason",
                context={"fact": fact_id},
            )
        fact = self.facts.get(fact_id)
        if fact is None:
            raise PlanError(
                "PLAN_UNKNOWN_FACT",
                f"unknown fact {fact_id}",
                context={"fact": fact_id},
            )
        fact.revoked = True
        fact.revoke_reason = reason
        invalidated: list[str] = []
        # Fixpoint cascade: invalidating an objective revokes the facts it
        # produced, which can unmeet further objectives; and because the
        # objective is no longer completed, objectives depending on it via
        # blocked_by/any_of lose their prerequisite too. ``unmet_prerequisites``
        # already honours any_of alternatives — an objective with another
        # satisfied route never appears as unmet, so it survives the cascade.
        while True:
            progressed = False
            for obj in self.objectives.values():
                if obj.status not in PREREQUISITE_BOUND_STATUSES:
                    continue
                if not self.unmet_prerequisites(obj):
                    continue
                obj.status = ObjectiveStatus.BLOCKED
                obj.outcome = ObjectiveOutcome.INVALIDATED
                obj.notes = f"invalidated: fact {fact_id} revoked ({reason})"
                invalidated.append(obj.id)
                progressed = True
                # Facts this objective produced can no longer be trusted.
                for produced in self.facts.values():
                    if produced.producer_id == obj.id and not produced.revoked:
                        produced.revoked = True
                        produced.revoke_reason = f"producer {obj.id} invalidated"
            if not progressed:
                break
        return invalidated

    # -- parents -------------------------------------------------------------------
    def check_parent_completion(self, parent_id: str) -> bool:
        """Whether every child of ``parent_id`` is resolved."""
        children = [obj for obj in self.objectives.values() if obj.parent_id == parent_id]
        if not children:
            return False
        return all(child.status in RESOLVED_STATUSES for child in children)
