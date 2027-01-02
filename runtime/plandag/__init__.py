#!/usr/bin/env python3
"""Versioned plan DAG — typed outcomes, prerequisite forms, fact revocation.

Ported from the bittersecurity/decepticon study (``red-team/opplan-dag.md``).
"""
from __future__ import annotations

from runtime.plandag.engine import PlanDAG, validate_graph
from runtime.plandag.models import (
    COMPLETED_OUTCOMES,
    FAILURE_OUTCOMES,
    NEGATIVE_SCOPE_REQUIRED_KEYS,
    RESOLVED_STATUSES,
    FactPolarity,
    Objective,
    ObjectiveOutcome,
    ObjectiveStatus,
    PlanError,
    PlanFact,
    can_transition,
)

__all__ = [
    "COMPLETED_OUTCOMES",
    "FAILURE_OUTCOMES",
    "NEGATIVE_SCOPE_REQUIRED_KEYS",
    "RESOLVED_STATUSES",
    "FactPolarity",
    "Objective",
    "ObjectiveOutcome",
    "ObjectiveStatus",
    "PlanDAG",
    "PlanError",
    "PlanFact",
    "can_transition",
    "validate_graph",
]
