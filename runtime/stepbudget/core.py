#!/usr/bin/env python3
"""Visible step budgets for agent loops — graceful wrap-up instead of hard death.

Ported from the bittersecurity/decepticon study
(``middleware/step_budget.py``): a runtime-enforced recursion cap kills the
run and discards its momentum, reading to the operator as a bare "recursion
limit reached". The ported contract makes the budget visible to the MODEL:

- past the warning threshold, an advisory note tells the model to conclude
  the current line of work and move to delivering its result;
- at the cap, the verdict is a hard stop — the loop strips tool access so
  the run ends by the model delivering a final answer, not by the runtime
  discarding everything collected. The advisory alone is a suggestion
  smaller models ignore (their issue #1145); enforcement is the point.

The framework-agnostic extraction keeps three pieces of decision logic:

1. ``count_turn_steps`` — steps are counted from the last user-turn
   boundary, so checkpointed history cannot exhaust a fresh operator
   request before it does any work. No message content, model claim or
   tool result may select the boundary — only structural user messages.
2. ``StepBudget.evaluate`` — the warn/hard-stop verdict for a step count.
3. ``effective_limit`` — the runtime hard cap must sit ABOVE the budget by
   a margin: the wrap-up itself needs a few more steps to land after tools
   are stripped (their production incident at a 2000/2000 budget).
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

#: Runway for the final answer after tools are stripped — not extra work.
DEFAULT_MARGIN = 50
DEFAULT_WARN_AT_PCT = 0.8


class BudgetPhase(str, Enum):
    """Where the run sits inside its step budget."""

    OK = "ok"
    WARN = "warn"
    HARD_STOP = "hard-stop"


@dataclass(frozen=True)
class BudgetVerdict:
    """The budget decision for one model call."""

    phase: BudgetPhase
    steps_used: int
    total_steps: int
    note: str | None
    hard_stop: bool

    @property
    def strip_tools(self) -> bool:
        """True when the loop must remove tool access for the next call."""
        return self.hard_stop


def count_turn_steps(messages: list[Any], is_user_message: Any = None) -> int:
    """Count messages since the last user-turn boundary.

    The count is inclusive of the boundary message itself, so a fresh turn
    starts at 1 (the original port's semantic — the off-by-one is absorbed
    into the budget size). ``is_user_message`` is a predicate over a message;
    the default treats dicts with ``role == "user"`` and objects with a
    ``role`` attribute of ``"user"``/``"human"`` as turn boundaries. Tool and
    assistant continuations add no boundary, so they share the same budget.
    """
    if is_user_message is None:
        def is_user_message(msg: Any) -> bool:
            if isinstance(msg, dict):
                return msg.get("role") == "user"
            role = getattr(msg, "role", None)
            if isinstance(role, str):
                return role in {"user", "human"}
            return type(msg).__name__ in {"HumanMessage", "UserMessage"}

    turn_start = 0
    for index in range(len(messages) - 1, -1, -1):
        if is_user_message(messages[index]):
            turn_start = index
            break
    return len(messages) - turn_start


def effective_limit(budget: int, margin: int = DEFAULT_MARGIN) -> int:
    """Runtime hard cap for a given step budget (budget + margin).

    If the hard cap equals the budget, both fire in the same step and the
    run dies before the final answer lands. The margin is runway for the
    wrap-up, not extra work: tools are already gone.
    """
    if budget <= 0:
        raise ValueError("budget must be positive")
    return budget + margin


class StepBudget:
    """Evaluate step-budget state for an agent loop."""

    def __init__(self, total_steps: int, warn_at_pct: float = DEFAULT_WARN_AT_PCT) -> None:
        if total_steps <= 0:
            raise ValueError("total_steps must be positive")
        if not 0.0 < warn_at_pct <= 1.0:
            raise ValueError("warn_at_pct must be in (0, 1]")
        self._total = total_steps
        self._warn_at = warn_at_pct

    @property
    def total_steps(self) -> int:
        return self._total

    def evaluate(self, steps_used: int, remaining_runway: int | None = None) -> BudgetVerdict:
        """Return the verdict for ``steps_used`` steps consumed this turn.

        ``remaining_runway`` is the distance to the runtime's own hard cap
        when the loop knows it (graph supersteps, iteration budget); when
        the runway is nearly gone the verdict hard-stops even below the
        step budget, because the runtime would otherwise discard the run.
        """
        if steps_used >= self._total:
            return BudgetVerdict(
                phase=BudgetPhase.HARD_STOP,
                steps_used=steps_used,
                total_steps=self._total,
                note=(
                    f"[step budget] HARD STOP REACHED — {steps_used} of {self._total} steps. "
                    "Do not call any more tools. Return your final answer now with the "
                    "findings and uncertainty collected so far."
                ),
                hard_stop=True,
            )
        if remaining_runway is not None:
            runway_floor = min(DEFAULT_MARGIN, max(4, self._total // 4))
            if remaining_runway <= runway_floor:
                return BudgetVerdict(
                    phase=BudgetPhase.HARD_STOP,
                    steps_used=steps_used,
                    total_steps=self._total,
                    note=(
                        f"[step budget] HARD STOP REACHED — runtime hard cap is "
                        f"{remaining_runway} steps away. Do not call any more tools. "
                        "Return your final answer now with the findings and "
                        "uncertainty collected so far."
                    ),
                    hard_stop=True,
                )
        if steps_used >= self._total * self._warn_at:
            return BudgetVerdict(
                phase=BudgetPhase.WARN,
                steps_used=steps_used,
                total_steps=self._total,
                note=(
                    f"[step budget] {steps_used} of {self._total} steps used — approaching "
                    "the hard stop. Conclude the current line of work and move to "
                    "delivering your result."
                ),
                hard_stop=False,
            )
        return BudgetVerdict(
            phase=BudgetPhase.OK,
            steps_used=steps_used,
            total_steps=self._total,
            note=None,
            hard_stop=False,
        )
