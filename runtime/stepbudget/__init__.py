#!/usr/bin/env python3
"""Visible step budgets for agent loops — graceful wrap-up, not hard death.

Ported from the bittersecurity/decepticon study (``middleware/step_budget.py``).
"""
from __future__ import annotations

from runtime.stepbudget.core import (
    DEFAULT_MARGIN,
    DEFAULT_WARN_AT_PCT,
    BudgetPhase,
    BudgetVerdict,
    StepBudget,
    count_turn_steps,
    effective_limit,
)

__all__ = [
    "DEFAULT_MARGIN",
    "DEFAULT_WARN_AT_PCT",
    "BudgetPhase",
    "BudgetVerdict",
    "StepBudget",
    "count_turn_steps",
    "effective_limit",
]
