"""Compile a recorded exploration trace into an inert ``aizee plan``.

Adopted from mobile-agent-testers' Explore-Compile-Replay discipline: an
agent explores once (spending model tokens), the path it took is recorded
as a trace, and the trace is compiled into a deterministic artifact that
replays WITHOUT a model. For aiZee that artifact is the inert
``call_plan`` JSON — the compiled plan is plain data: statically
validatable, bounded, hash-addressed, and resumable. Replay cost is zero.

Trace input format — a JSON list of action events, each::

    {"tool": "dns.lookup", "args": {"name": "example.com"}}
    # or kernel-style:
    {"action": "dns.lookup", "args": {"name": "example.com"}}

Non-call events (notes, sleeps, approvals) are skipped. Consecutive
identical read-only calls are deduplicated — exploration retries should
not replay. The compiler never executes anything; it only emits a plan
dict that ``validate_plan`` can check and ``run_plan`` can execute.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from runtime.call_plan import validate_plan
from runtime.schemas import ValidationError

_EVENT_TOOL_KEYS = ("tool", "action", "name")
_EVENT_ARG_KEYS = ("args", "arguments", "input")


@dataclass
class CompileReport:
    """Outcome of compiling a trace into a plan."""

    plan: dict[str, Any]
    steps_emitted: int = 0
    events_seen: int = 0
    skipped: int = 0
    deduplicated: int = 0
    validation_ok: bool = False
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "steps_emitted": self.steps_emitted,
            "events_seen": self.events_seen,
            "skipped": self.skipped,
            "deduplicated": self.deduplicated,
            "validation_ok": self.validation_ok,
            "issues": self.issues,
            "plan": self.plan,
        }


def _event_tool(event: dict[str, Any]) -> str:
    for key in _EVENT_TOOL_KEYS:
        val = event.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _event_args(event: dict[str, Any]) -> dict[str, Any]:
    for key in _EVENT_ARG_KEYS:
        val = event.get(key)
        if isinstance(val, dict):
            return val
        if isinstance(val, str) and val.strip():
            try:
                parsed = json.loads(val)
            except json.JSONDecodeError:
                return {"value": val}
            return parsed if isinstance(parsed, dict) else {"value": parsed}
    return {}


def compile_trace(events: list[dict[str, Any]]) -> CompileReport:
    """Compile recorded action events into a ``call_plan`` plan dict.

    Raises ``ValidationError`` on a non-list input; an empty effective
    trace compiles to an empty ``steps`` plan (validatable, runs to null).
    """
    if not isinstance(events, list):
        raise ValidationError("trace must be a list of action events")
    report = CompileReport(plan={"steps": []}, events_seen=len(events))
    prev_fingerprint = ""
    for event in events:
        if not isinstance(event, dict):
            report.skipped += 1
            continue
        tool = _event_tool(event)
        if not tool:
            report.skipped += 1
            continue
        args = _event_args(event)
        fingerprint = json.dumps({"t": tool, "a": args}, sort_keys=True, default=str)
        if fingerprint == prev_fingerprint:
            report.deduplicated += 1
            continue
        prev_fingerprint = fingerprint
        report.plan["steps"].append({"op": "call", "tool": tool, "args": args})
        report.steps_emitted += 1
    validation = validate_plan(report.plan)
    report.validation_ok = validation.ok
    report.issues = [f"s{i.step} {i.code}: {i.message}" for i in validation.issues]
    return report


def compile_trace_file(path: Any) -> CompileReport:
    """Read a JSON trace file and compile it. Accepts list or {"events": []}."""
    from pathlib import Path

    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    events = data.get("events", data) if isinstance(data, dict) else data
    return compile_trace(events)
