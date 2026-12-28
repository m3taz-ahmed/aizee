#!/usr/bin/env python3
"""Tests for runtime/stepbudget — visible step budgets with graceful wrap-up."""
from __future__ import annotations

import pytest

from runtime.stepbudget import (
    BudgetPhase,
    StepBudget,
    count_turn_steps,
    effective_limit,
)

# -- count_turn_steps --------------------------------------------------------


def test_counts_since_last_user_message():
    messages = [
        {"role": "user"},
        {"role": "assistant"},
        {"role": "tool"},
        {"role": "assistant"},
    ]
    assert count_turn_steps(messages) == 4  # inclusive of the boundary user message


def test_no_user_message_counts_all():
    messages = [{"role": "assistant"}, {"role": "tool"}]
    assert count_turn_steps(messages) == 2


def test_fresh_turn_resets_count():
    """Checkpointed history cannot exhaust a fresh operator request."""
    messages = [{"role": "user"}] + [{"role": "assistant"}] * 100 + [
        {"role": "user"},
        {"role": "assistant"},
    ]
    assert count_turn_steps(messages) == 2


def test_object_messages_with_role_attr():
    class Msg:
        def __init__(self, role):
            self.role = role

    messages = [Msg("user"), Msg("assistant"), Msg("tool")]
    assert count_turn_steps(messages) == 3


def test_langchain_style_classname_boundary():
    class HumanMessage:
        pass

    class AIMessage:
        pass

    messages = [HumanMessage(), AIMessage()]
    assert count_turn_steps(messages) == 2


def test_object_without_role_or_name_not_boundary():
    class Blob:
        pass

    messages = [Blob(), Blob()]
    assert count_turn_steps(messages) == 2


def test_custom_predicate():
    messages = [{"kind": "operator"}, {"kind": "agent"}, {"kind": "operator"}, {"kind": "agent"}]
    assert count_turn_steps(messages, is_user_message=lambda m: m.get("kind") == "operator") == 2


def test_empty_messages():
    assert count_turn_steps([]) == 0


# -- effective_limit ---------------------------------------------------------


def test_effective_limit_adds_margin():
    assert effective_limit(200) == 200 + 50


def test_effective_limit_rejects_nonpositive():
    with pytest.raises(ValueError, match="positive"):
        effective_limit(0)


# -- StepBudget.evaluate -----------------------------------------------------


def test_within_budget_no_note():
    budget = StepBudget(total_steps=100)
    verdict = budget.evaluate(10)
    assert verdict.phase is BudgetPhase.OK
    assert verdict.note is None
    assert not verdict.hard_stop
    assert not verdict.strip_tools


def test_warn_zone_advisory():
    budget = StepBudget(total_steps=100)
    verdict = budget.evaluate(80)
    assert verdict.phase is BudgetPhase.WARN
    assert verdict.note is not None and "80 of 100" in verdict.note
    assert "approaching" in verdict.note
    assert not verdict.hard_stop


def test_at_cap_hard_stop():
    budget = StepBudget(total_steps=100)
    verdict = budget.evaluate(100)
    assert verdict.phase is BudgetPhase.HARD_STOP
    assert verdict.hard_stop
    assert verdict.strip_tools
    assert "final answer" in verdict.note


def test_past_cap_hard_stop():
    budget = StepBudget(total_steps=100)
    verdict = budget.evaluate(150)
    assert verdict.hard_stop


def test_runway_nearly_gone_hard_stops_below_budget():
    """The runtime cap discards runs — the verdict pre-empts it even under budget."""
    budget = StepBudget(total_steps=100)
    verdict = budget.evaluate(50, remaining_runway=10)
    assert verdict.hard_stop
    assert "10 steps away" in verdict.note


def test_runway_healthy_no_effect():
    budget = StepBudget(total_steps=100)
    verdict = budget.evaluate(50, remaining_runway=400)
    assert verdict.phase is BudgetPhase.OK


def test_runway_floor_scales_with_budget():
    """runway floor = min(50, max(4, total//4)) — small budgets get a small floor."""
    budget = StepBudget(total_steps=8)
    verdict = budget.evaluate(2, remaining_runway=3)
    assert verdict.hard_stop
    verdict_edge = budget.evaluate(2, remaining_runway=4)
    assert verdict_edge.hard_stop  # at exactly the floor the runtime cap is too close
    verdict_ok = budget.evaluate(2, remaining_runway=5)
    assert not verdict_ok.hard_stop


def test_runway_mid_zone_not_stop():
    budget = StepBudget(total_steps=100)
    verdict = budget.evaluate(50, remaining_runway=30)
    assert not verdict.hard_stop


def test_constructor_rejects_nonpositive():
    with pytest.raises(ValueError, match="positive"):
        StepBudget(total_steps=0)


def test_constructor_rejects_bad_warn_pct():
    with pytest.raises(ValueError, match="warn_at_pct"):
        StepBudget(total_steps=10, warn_at_pct=0.0)
    with pytest.raises(ValueError, match="warn_at_pct"):
        StepBudget(total_steps=10, warn_at_pct=1.5)


def test_total_steps_property():
    assert StepBudget(total_steps=42).total_steps == 42


def test_custom_warn_pct():
    budget = StepBudget(total_steps=100, warn_at_pct=0.5)
    assert budget.evaluate(50).phase is BudgetPhase.WARN
    assert budget.evaluate(49).phase is BudgetPhase.OK
