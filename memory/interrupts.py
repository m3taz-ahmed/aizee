#!/usr/bin/env python3
"""Interrupt/resume protocol for checkpointed runs (LangGraph adoption).

LangGraph's ``interrupt()`` lets a running node halt execution, persist a
checkpoint recording *why* it stopped, and later resume with an injected
value — the foundation of human-in-the-loop workflows. aiZee had the
checkpoint chain but no interrupt protocol, so a paused run was
indistinguishable from a crashed one.

Protocol implemented here:

1. A step calls ``ctx.interrupt(payload)`` — control leaves the run via the
   :class:`Interrupt` signal; nothing after it in the step executes.
2. The executor persists a checkpoint whose metadata carries a
   ``pending_interrupt`` record (step name, payload, timestamp) and returns
   an :class:`Interrupted` result to the caller.
3. ``resume()`` re-enters the run: steps *before* the interrupted one are
   not re-executed — their recorded outputs are restored from the
   checkpoint chain (exactly-once semantics) — while the interrupted step
   re-runs from its start with ``ctx.resume_value`` populated. This is the
   replay discipline LangGraph documents: side effects in the interrupted
   step must therefore be written *after* the interrupt call, because the
   step body up to the interrupt may run twice.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from memory.checkpoint import BaseCheckpointSaver, Checkpoint, create_checkpoint

_RESUME_MISSING = object()


class Interrupt(Exception):  # noqa: N818 - control-flow signal, not an error (LangGraph naming)
    """Control-flow signal raised by ``RunContext.interrupt``.

    Not an error: carries the payload the step wants to surface to whoever
    resumes the run. Never catch-and-swallow inside step code.
    """

    def __init__(self, payload: Any = None) -> None:
        self.payload = payload
        super().__init__(f"interrupt: {type(payload).__name__}")


@dataclass
class RunContext:
    """Per-run handle passed to every step."""

    thread_id: str
    resume_value: Any = None

    def interrupt(self, payload: Any = None) -> None:
        """Halt the run, surfacing *payload* to the resumer."""
        raise Interrupt(payload)


@dataclass
class Interrupted:
    """Result of a run halted by an interrupt."""

    thread_id: str
    step: str
    payload: Any
    checkpoint_id: str
    completed_steps: list[str] = field(default_factory=list)


@dataclass
class Completed:
    """Result of a run that finished every step."""

    thread_id: str
    outputs: dict[str, Any]
    checkpoint_id: str


RunResult = Interrupted | Completed


def pending_interrupt_of(checkpoint: Checkpoint | None) -> dict[str, Any] | None:
    """Extract the pending-interrupt record from a checkpoint, if any."""
    if checkpoint is None:
        return None
    record = checkpoint.metadata.get("pending_interrupt")
    return record if isinstance(record, dict) else None


def run_steps(
    saver: BaseCheckpointSaver,
    thread_id: str,
    steps: list[tuple[str, Callable[[dict[str, Any], RunContext], Any]]],
    *,
    resume_value: Any = _RESUME_MISSING,
) -> RunResult:
    """Execute (or resume) a named step sequence with checkpointing.

    Fresh run: steps execute in order, each output recorded under its step
    name in a new checkpoint. Resume: pass the value the operator supplies
    for the pending interrupt; the interrupted step re-executes with it
    available as ``ctx.resume_value``.
    """
    config = {"thread_id": thread_id}
    step_names = [name for name, _ in steps]
    outputs: dict[str, Any] = {}
    start_index = 0
    parent: Checkpoint | None = None
    ctx = RunContext(thread_id=thread_id)

    if resume_value is not _RESUME_MISSING:
        latest = saver.get(config)
        record = pending_interrupt_of(latest)
        if latest is None or record is None:
            raise ValueError(
                f"cannot resume thread {thread_id!r}: no pending interrupt recorded"
            )
        step_name = str(record.get("step", ""))
        if step_name not in step_names:
            raise ValueError(
                f"cannot resume thread {thread_id!r}: interrupted step {step_name!r} "
                "not in current step list — the workflow shape changed"
            )
        start_index = step_names.index(step_name)
        # Restore outputs of steps completed before the interrupt. They were
        # written into the interrupting checkpoint's channel values under
        # their step names — replay never re-executes them.
        for name in step_names[:start_index]:
            if name in latest.channel_values:
                outputs[name] = latest.channel_values[name]
        ctx.resume_value = resume_value
        parent = latest

    for index, (name, fn) in enumerate(steps):
        if index < start_index:
            continue
        try:
            result = fn(outputs, ctx)
        except Interrupt as intr:
            # Persist the interrupt record plus everything completed so far
            # — the resumer restores outputs from exactly this checkpoint.
            metadata = {
                "pending_interrupt": {
                    "interrupt_id": str(uuid.uuid4()),
                    "step": name,
                    "payload": intr.payload,
                    "created_at": time.time(),
                }
            }
            values = dict(outputs)
            values["__pending_interrupt__"] = metadata["pending_interrupt"]
            checkpoint = create_checkpoint(
                parent=parent, channel_values=values, metadata=metadata
            )
            saver.put(config, checkpoint, metadata)
            return Interrupted(
                thread_id=thread_id,
                step=name,
                payload=intr.payload,
                checkpoint_id=checkpoint.checkpoint_id,
                completed_steps=[n for n in step_names if n in outputs],
            )
        outputs[name] = result
        # LangGraph discipline: the resume value is consumed by the step
        # that raised the pending interrupt. Steps after it see a fresh
        # context — otherwise one approval would silently answer every
        # gate downstream in the same run.
        ctx.resume_value = None
        checkpoint = create_checkpoint(parent=parent, channel_values=dict(outputs))
        saver.put(config, checkpoint, checkpoint.metadata)
        parent = checkpoint

    final_checkpoint_id = parent.checkpoint_id if parent else ""
    return Completed(thread_id=thread_id, outputs=outputs, checkpoint_id=final_checkpoint_id)


def resume_steps(
    saver: BaseCheckpointSaver,
    thread_id: str,
    steps: list[tuple[str, Callable[[dict[str, Any], RunContext], Any]]],
    value: Any,
) -> RunResult:
    """Resume an interrupted run, injecting *value* into the interrupted step."""
    return run_steps(saver, thread_id, steps, resume_value=value)
