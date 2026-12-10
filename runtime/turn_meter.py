"""Per-turn context/cost/elapsed meter.

Adopted from microsoft/FreeHand's meter discipline: after every turn the
model is shown one line — ``turn N | context X tokens | total in Y out Z |
cost $W | T min elapsed`` — so it is *aware of its own spend* and acts more
efficiently. aiZee already tracks budgets; this renders the same numbers
into a compact one-liner the harness can inject after each turn.

The meter is a renderer, not an enforcement path: it reads counters the
caller already has (context estimate, token totals, cost, elapsed) and
produces text. Governance stays in BudgetManager — this only makes spend
visible.

Usage::

    meter = TurnMeter()
    line = meter.line(context_tokens=48_000, input_tokens=52_000,
                      output_tokens=3_100, cost_usd=0.18, elapsed_s=73.0)
    # "turn 1 | context 48,000 tok | in 52,000 out 3,100 | cost $0.18 | 1.2 min"
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


def _fmt_int(n: int) -> str:
    return f"{n:,}"


def _fmt_minutes(elapsed_s: float) -> str:
    minutes = elapsed_s / 60.0
    if minutes < 10:
        return f"{minutes:.1f}"
    return f"{minutes:.0f}"


@dataclass
class TurnMeter:
    """Renders the per-turn meter line; tracks the turn counter itself.

    ``state_path`` optionally persists counters so the meter survives
    CLI turns (``aizee meter``) — one JSON file, rewritten per turn.
    """

    turn: int = 0
    total_input: int = 0
    total_output: int = 0
    total_cost: float = 0.0
    history: list[str] = field(default_factory=list)
    state_path: Path | None = None

    def __post_init__(self) -> None:
        if self.state_path is not None and self.state_path.exists():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                self.turn = int(data.get("turn", 0))
                self.total_input = int(data.get("total_input", 0))
                self.total_output = int(data.get("total_output", 0))
                self.total_cost = float(data.get("total_cost", 0.0))
            except (json.JSONDecodeError, OSError, ValueError):
                pass  # corrupt meter state is cosmetic — start fresh

    def line(
        self,
        *,
        context_tokens: int,
        input_tokens: int,
        output_tokens: int,
        cost_usd: float,
        elapsed_s: float,
    ) -> str:
        """Emit the meter line for the next turn and accumulate totals."""
        self.turn += 1
        self.total_input += max(0, input_tokens)
        self.total_output += max(0, output_tokens)
        self.total_cost += max(0.0, cost_usd)
        text = (
            f"turn {self.turn} | context {_fmt_int(context_tokens)} tok | "
            f"in {_fmt_int(self.total_input)} out {_fmt_int(self.total_output)} | "
            f"cost ${self.total_cost:.2f} | {_fmt_minutes(elapsed_s)} min elapsed"
        )
        self.history.append(text)
        self._save()
        return text

    def _save(self) -> None:
        if self.state_path is None:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps({
            "turn": self.turn,
            "total_input": self.total_input,
            "total_output": self.total_output,
            "total_cost": self.total_cost,
        }), encoding="utf-8")

    def reset(self) -> None:
        self.turn = 0
        self.total_input = 0
        self.total_output = 0
        self.total_cost = 0.0
        self.history.clear()
        self._save()
