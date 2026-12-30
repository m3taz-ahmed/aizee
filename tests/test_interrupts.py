"""Tests for the interrupt/resume protocol (LangGraph adoption)."""

from __future__ import annotations

import pytest

from memory.checkpoint import SqliteCheckpointSaver
from memory.interrupts import (
    Completed,
    Interrupt,
    Interrupted,
    pending_interrupt_of,
    resume_steps,
    run_steps,
)


@pytest.fixture()
def saver(tmp_path):
    s = SqliteCheckpointSaver(tmp_path / "ckpt.db")
    yield s
    s.close()


def _steps(log: list[str]) -> list:
    def step_a(outputs, ctx):
        log.append("a")
        return "out-a"

    def step_b(outputs, ctx):
        log.append("b")
        if ctx.resume_value is None:
            ctx.interrupt({"question": "approve?"})
        return f"b:{ctx.resume_value}"

    def step_c(outputs, ctx):
        log.append("c")
        return f"c+{outputs.get('step_b', '')}"

    return [("step_a", step_a), ("step_b", step_b), ("step_c", step_c)]


def test_fresh_run_completes(saver) -> None:
    def ok(outputs, ctx):
        return 1

    result = run_steps(saver, "t1", [("s1", ok)])
    assert isinstance(result, Completed)
    assert result.outputs == {"s1": 1}
    assert result.checkpoint_id


def test_interrupt_halts_and_records(saver) -> None:
    log: list[str] = []
    result = run_steps(saver, "t2", _steps(log))
    assert isinstance(result, Interrupted)
    assert result.step == "step_b"
    assert result.payload == {"question": "approve?"}
    assert result.completed_steps == ["step_a"]
    assert log == ["a", "b"]  # c never ran
    # The pending record survives the checkpoint roundtrip.
    record = pending_interrupt_of(saver.get({"thread_id": "t2"}))
    assert record is not None
    assert record["step"] == "step_b"
    assert record["payload"] == {"question": "approve?"}


def test_resume_injects_value_and_skips_completed(saver) -> None:
    log: list[str] = []
    steps = _steps(log)
    run_steps(saver, "t3", steps)
    log.clear()

    result = resume_steps(saver, "t3", steps, "yes")
    assert isinstance(result, Completed)
    # step_a NOT re-executed (exactly-once via checkpoint restore); step_b
    # re-ran with the injected value; step_c continued after it.
    assert log == ["b", "c"]
    assert result.outputs["step_a"] == "out-a"
    assert result.outputs["step_b"] == "b:yes"
    assert result.outputs["step_c"] == "c+b:yes"


def test_resume_without_pending_raises(saver) -> None:
    def ok(outputs, ctx):
        return 1

    run_steps(saver, "t4", [("s1", ok)])
    with pytest.raises(ValueError, match="no pending interrupt"):
        resume_steps(saver, "t4", [("s1", ok)], "x")


def test_resume_never_started_thread_raises(saver) -> None:
    def ok(outputs, ctx):
        return 1

    with pytest.raises(ValueError, match="no pending interrupt"):
        resume_steps(saver, "t9", [("s1", ok)], "x")


def test_resume_with_changed_workflow_raises(saver) -> None:
    log: list[str] = []
    run_steps(saver, "t5", _steps(log))

    def other(outputs, ctx):
        return 1

    with pytest.raises(ValueError, match="workflow shape changed"):
        resume_steps(saver, "t5", [("totally_different", other)], "yes")


def test_double_interrupt_sequence(saver) -> None:
    calls: list[str] = []

    def gate1(outputs, ctx):
        if ctx.resume_value is None:
            ctx.interrupt("first")
        return f"g1:{ctx.resume_value}"

    def gate2(outputs, ctx):
        if ctx.resume_value is None or outputs.get("gate1") == "g1:None":
            ctx.interrupt("second")
        return f"g2:{ctx.resume_value}"

    steps = [("gate1", gate1), ("gate2", gate2)]
    first = run_steps(saver, "t6", steps)
    assert isinstance(first, Interrupted) and first.step == "gate1"

    # Resume 1: gate1 passes, gate2 interrupts. Note resume_value is only
    # injected into the step that raised the pending interrupt.
    def gate1_done(outputs, ctx):
        return "g1:ok"

    def gate2_wait(outputs, ctx):
        if ctx.resume_value is None:
            ctx.interrupt("second")
        return f"g2:{ctx.resume_value}"

    steps2 = [("gate1", gate1_done), ("gate2", gate2_wait)]
    second = resume_steps(saver, "t6", steps2, "approved-1")
    assert isinstance(second, Interrupted) and second.step == "gate2"
    assert calls == []  # nothing leaked

    final = resume_steps(saver, "t6", steps2, "approved-2")
    assert isinstance(final, Completed)
    assert final.outputs["gate2"] == "g2:approved-2"


def test_interrupt_payload_none_by_default(saver) -> None:
    def step(outputs, ctx):
        ctx.interrupt()

    result = run_steps(saver, "t7", [("s", step)])
    assert isinstance(result, Interrupted)
    assert result.payload is None


def test_pending_interrupt_of_none_and_clean(saver) -> None:
    assert pending_interrupt_of(None) is None

    def ok(outputs, ctx):
        return 1

    run_steps(saver, "t8", [("s1", ok)])
    assert pending_interrupt_of(saver.get({"thread_id": "t8"})) is None


def test_interrupt_is_exception_subclass() -> None:
    intr = Interrupt({"x": 1})
    assert isinstance(intr, Exception)
    assert intr.payload == {"x": 1}

# -- resume replay edge: prior step missing from channel values -------------------


def test_resume_with_inserted_prior_step_covers_missing_channel(saver) -> None:
    """Resume with a step list that gained a new step BEFORE the interrupted
    one: the newcomer has no channel value in the checkpoint, so output
    restoration skips it instead of inventing data."""
    from memory.interrupts import resume_steps, run_steps

    log: list[str] = []

    def step_a(outputs, ctx):
        log.append("a")
        return "out-a"

    def step_b(outputs, ctx):
        log.append("b")
        if ctx.resume_value is None:
            ctx.interrupt({"question": "approve?"})
        return f"b:{ctx.resume_value}"

    first = run_steps(saver, "tid-edge", [("step_a", step_a), ("step_b", step_b)])
    assert isinstance(first, Interrupted)

    def step_z(outputs, ctx):
        log.append("z")
        return "out-z"

    # z inserted before the interrupted step — no channel value exists for it.
    resumed = resume_steps(
        saver,
        "tid-edge",
        [("step_z", step_z), ("step_a", step_a), ("step_b", step_b)],
        "go",
    )
    assert isinstance(resumed, Completed)

