#!/usr/bin/env python3
"""Plan-DAG data models: statuses, outcomes, objectives, facts, transitions.

Ported from the bittersecurity/decepticon study
(``decepticon_core/types/engagement.py`` + ``red-team/opplan-dag.md``).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from runtime.schemas import AizeeError, ErrorSeverity


class PlanError(AizeeError):
    """Raised when a plan-graph invariant is violated."""

    def __init__(
        self,
        error_code: str,
        message: str,
        context: dict[str, Any] | None = None,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
    ) -> None:
        super().__init__(error_code, message, severity, context)


class ObjectiveStatus(str, Enum):
    """Lifecycle state of a plan objective."""

    PENDING = "pending"
    IN_PROGRESS = "in-progress"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"


class ObjectiveOutcome(str, Enum):
    """Typed result of work on an objective.

    ``no-finding`` is a valid completed result — a tested surface with zero
    findings is information, not failure. The failure outcomes separate
    "the work was inconclusive" from "the infrastructure broke" from "the
    scope refused" — none of them may masquerade as successful coverage.
    """

    FINDING = "finding"
    NO_FINDING = "no-finding"
    OBJECTIVE_MET = "objective-met"
    INCONCLUSIVE = "inconclusive"
    INFRASTRUCTURE_ERROR = "infrastructure-error"
    SCOPE_REFUSED = "scope-refused"
    INVALIDATED = "invalidated"


COMPLETED_OUTCOMES = frozenset(
    {ObjectiveOutcome.FINDING, ObjectiveOutcome.NO_FINDING, ObjectiveOutcome.OBJECTIVE_MET}
)
FAILURE_OUTCOMES = frozenset(
    {
        ObjectiveOutcome.INCONCLUSIVE,
        ObjectiveOutcome.INFRASTRUCTURE_ERROR,
        ObjectiveOutcome.SCOPE_REFUSED,
    }
)

#: Status moves an agent or operator may request, keyed by current status.
STATUS_TRANSITIONS: dict[ObjectiveStatus, frozenset[ObjectiveStatus]] = {
    ObjectiveStatus.PENDING: frozenset({ObjectiveStatus.IN_PROGRESS, ObjectiveStatus.CANCELLED}),
    ObjectiveStatus.IN_PROGRESS: frozenset(
        {ObjectiveStatus.COMPLETED, ObjectiveStatus.BLOCKED, ObjectiveStatus.CANCELLED}
    ),
    # Retry, finish after all, or drop.
    ObjectiveStatus.BLOCKED: frozenset(
        {ObjectiveStatus.IN_PROGRESS, ObjectiveStatus.COMPLETED, ObjectiveStatus.CANCELLED}
    ),
    ObjectiveStatus.COMPLETED: frozenset(),
    ObjectiveStatus.CANCELLED: frozenset(),
}

#: Statuses that close an objective; a parent completes only when every child is resolved.
RESOLVED_STATUSES = frozenset({ObjectiveStatus.COMPLETED, ObjectiveStatus.CANCELLED})

#: Statuses requiring every prerequisite to hold; invalidated when one stops holding.
PREREQUISITE_BOUND_STATUSES = frozenset({ObjectiveStatus.IN_PROGRESS, ObjectiveStatus.COMPLETED})


def can_transition(current: ObjectiveStatus, new: ObjectiveStatus) -> bool:
    """Whether an operator may move an objective from ``current`` to ``new``."""
    return new in STATUS_TRANSITIONS.get(current, frozenset())


@dataclass
class Objective:
    """One bounded node in the plan graph.

    Prerequisite forms (all three must hold for readiness):
    - ``blocked_by``: every listed predecessor must be completed;
    - ``any_of``: one completed predecessor is required from each group;
    - ``required_fact_ids``: each fact needs a completed producer, a
      verified flag and recorded evidence paths.
    """

    id: str
    title: str
    status: ObjectiveStatus = ObjectiveStatus.PENDING
    owner: str = ""
    priority: int = 999
    blocked_by: list[str] = field(default_factory=list)
    any_of: list[list[str]] = field(default_factory=list)
    required_fact_ids: list[str] = field(default_factory=list)
    outcome: ObjectiveOutcome | None = None
    evidence_refs: list[str] = field(default_factory=list)
    notes: str = ""
    parent_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status.value,
            "owner": self.owner,
            "priority": self.priority,
            "blocked_by": list(self.blocked_by),
            "any_of": [list(group) for group in self.any_of],
            "required_fact_ids": list(self.required_fact_ids),
            "outcome": self.outcome.value if self.outcome else None,
            "evidence_refs": list(self.evidence_refs),
            "notes": self.notes,
            "parent_id": self.parent_id,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Objective:
        return cls(
            id=str(payload["id"]),
            title=str(payload.get("title", "")),
            status=ObjectiveStatus(payload.get("status", "pending")),
            owner=str(payload.get("owner", "")),
            priority=int(payload.get("priority", 999)),
            blocked_by=list(payload.get("blocked_by", [])),
            any_of=[list(group) for group in payload.get("any_of", [])],
            required_fact_ids=list(payload.get("required_fact_ids", [])),
            outcome=ObjectiveOutcome(payload["outcome"]) if payload.get("outcome") else None,
            evidence_refs=list(payload.get("evidence_refs", [])),
            notes=str(payload.get("notes", "")),
            parent_id=payload.get("parent_id"),
        )


class FactPolarity(str, Enum):
    """Positive claims assert presence; negative ones assert absence."""

    POSITIVE = "positive"
    NEGATIVE = "negative"


NEGATIVE_SCOPE_REQUIRED_KEYS = frozenset({"surface", "method"})


@dataclass
class PlanFact:
    """A recorded fact other objectives may depend on.

    ``verified`` and ``evidence_refs`` are both required for the fact to
    satisfy a prerequisite — a claim without evidence is not a fact.
    ``revoked`` marks invalidated facts; the reason stays on the record.

    ``polarity`` distinguishes positive claims ("X holds") from negative ones
    ("no X found"). A negative claim is only as strong as its observation
    envelope, so negative facts must carry a ``scope`` naming at least the
    ``surface`` examined and the ``method`` used — "no injection found" means
    "on this route, with these inputs, under this principal, at this time",
    never "nowhere, ever". Scope is descriptive honesty, not logic: consumers
    must match the envelope themselves before relying on a negative fact.
    """

    id: str
    producer_id: str
    statement: str = ""
    verified: bool = False
    evidence_refs: list[str] = field(default_factory=list)
    revoked: bool = False
    revoke_reason: str = ""
    polarity: FactPolarity = FactPolarity.POSITIVE
    scope: dict[str, str] = field(default_factory=dict)
    recorded_at: str = ""

    @property
    def satisfies(self) -> bool:
        """Whether this fact currently satisfies a prerequisite."""
        return self.verified and bool(self.evidence_refs) and not self.revoked

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "producer_id": self.producer_id,
            "statement": self.statement,
            "verified": self.verified,
            "evidence_refs": list(self.evidence_refs),
            "revoked": self.revoked,
            "revoke_reason": self.revoke_reason,
            "polarity": self.polarity.value,
            "scope": dict(self.scope),
            "recorded_at": self.recorded_at,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> PlanFact:
        raw_scope = payload.get("scope", {})
        scope = {str(k): str(v) for k, v in raw_scope.items()} if isinstance(raw_scope, dict) else {}
        return cls(
            id=str(payload["id"]),
            producer_id=str(payload.get("producer_id", "")),
            statement=str(payload.get("statement", "")),
            verified=bool(payload.get("verified", False)),
            evidence_refs=list(payload.get("evidence_refs", [])),
            revoked=bool(payload.get("revoked", False)),
            revoke_reason=str(payload.get("revoke_reason", "")),
            polarity=FactPolarity(payload.get("polarity", FactPolarity.POSITIVE.value)),
            scope=scope,
            recorded_at=str(payload.get("recorded_at", "")),
        )
