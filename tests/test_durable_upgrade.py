"""Tests for durable execution upgrades: exception serialization, fork, exactly-once.

Patterns adopted from DBOS (MIT): faithful-type replay, fork-from-step mass
recovery, idempotent submission keyed on workflow_id.
"""

from __future__ import annotations

import pytest

from runtime.durable import (
    DurableError,
    DurableExecutor,
    DurableStepError,
    StepStatus,
    deserialize_exception,
    serialize_exception,
)

# -- exception serialization ------------------------------------------------


def test_serialize_builtin_roundtrip() -> None:
    type_path, message = serialize_exception(ValueError("bad input"))
    assert type_path == "builtins.ValueError"
    assert message == "bad input"
    rebuilt = deserialize_exception(type_path, message)
    assert isinstance(rebuilt, ValueError)
    assert str(rebuilt) == "bad input"


def test_deserialize_keyerror() -> None:
    rebuilt = deserialize_exception("builtins.KeyError", "missing")
    assert isinstance(rebuilt, KeyError)


def test_deserialize_plain_exception() -> None:
    rebuilt = deserialize_exception("builtins.Exception", "boom")
    assert type(rebuilt) is Exception


def test_deserialize_unknown_type_becomes_step_error() -> None:
    rebuilt = deserialize_exception("acme.evil.CustomError", "payload")
    assert isinstance(rebuilt, DurableStepError)
    assert rebuilt.original_type == "acme.evil.CustomError"
    assert "acme.evil.CustomError" in str(rebuilt)
    assert "payload" in str(rebuilt)


def test_deserialize_step_error_type_itself() -> None:
    rebuilt = deserialize_exception("runtime.durable.DurableStepError", "x")
    assert isinstance(rebuilt, DurableStepError)


def test_serialize_custom_exception_records_full_path() -> None:
    type_path, _ = serialize_exception(DurableStepError("a.b.C", "m"))
    assert type_path == "runtime.durable.DurableStepError"


# -- failure recording + faithful replay -------------------------------------


def test_failed_step_records_error_type(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)

    def handler(step) -> None:
        raise TypeError("type exploded")

    wf = executor.execute(
        "wf-err",
        [{"step_id": "s1", "name": "boom"}],
        handler,
    )
    assert wf.status == "failed"
    assert wf.steps[0].error_type == "builtins.TypeError"
    assert wf.steps[0].error == "type exploded"


def test_step_exception_reconstructs_original_type(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)

    def handler(step) -> None:
        raise ValueError("replay me")

    executor.execute("wf-replay", [{"step_id": "s1", "name": "x"}], handler)
    exc = executor.step_exception("wf-replay", "s1")
    assert isinstance(exc, ValueError)
    assert str(exc) == "replay me"


def test_step_exception_missing_workflow(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)
    assert executor.step_exception("nope", "s1") is None


def test_step_exception_missing_step(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)
    executor.execute("wf-ok", [{"step_id": "s1", "name": "x"}], lambda step: "done")
    assert executor.step_exception("wf-ok", "ghost") is None


def test_step_exception_successful_step_has_none(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)
    executor.execute("wf-ok2", [{"step_id": "s1", "name": "x"}], lambda step: "done")
    assert executor.step_exception("wf-ok2", "s1") is None


def test_step_exception_legacy_without_error_type(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)

    def handler(step) -> None:
        raise RuntimeError("legacy")

    executor.execute("wf-legacy", [{"step_id": "s1", "name": "x"}], handler)
    # Simulate a pre-upgrade state file: strip error_type from disk state.
    wf = executor.get_workflow("wf-legacy")
    assert wf is not None
    wf.steps[0].error_type = None
    executor._persist(wf)
    exc = executor.step_exception("wf-legacy", "s1")
    # Falls back to plain Exception reconstruction, not a crash.
    assert type(exc) is Exception


# -- exactly-once submission --------------------------------------------------


def test_duplicate_submission_does_not_reexecute(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)
    calls: list[str] = []

    def handler(step) -> str:
        calls.append(step.step_id)
        return "done"

    steps = [{"step_id": "s1", "name": "x"}]
    first = executor.execute("wf-once", steps, handler)
    second = executor.execute("wf-once", steps, handler)
    assert first.status == "completed"
    assert second.status == "completed"
    assert calls == ["s1"]  # handler ran exactly once across both submissions


# -- fork-from-step ------------------------------------------------------------


def _run_failing_workflow(executor: DurableExecutor, wf_id: str) -> None:
    def handler(step) -> str:
        if step.step_id == "s3":
            raise ValueError("step3 bug")
        return f"result-{step.step_id}"

    executor.execute(
        wf_id,
        [
            {"step_id": "s1", "name": "one"},
            {"step_id": "s2", "name": "two"},
            {"step_id": "s3", "name": "three"},
        ],
        handler,
    )


def test_fork_copies_completed_results_and_resets_tail(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)
    _run_failing_workflow(executor, "wf-src")
    forked = executor.fork_workflow("wf-src", "wf-fork", 2)
    assert forked.status == "running"
    assert forked.steps[0].status is StepStatus.COMPLETED
    assert forked.steps[0].result == "result-s1"
    assert forked.steps[1].status is StepStatus.COMPLETED
    assert forked.steps[1].result == "result-s2"
    assert forked.steps[2].status is StepStatus.PENDING
    assert forked.steps[2].result is None
    assert forked.steps[2].error is None
    assert forked.current_step == 2


def test_fork_then_execute_completes_with_fixed_handler(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)
    _run_failing_workflow(executor, "wf-src2")
    executor.fork_workflow("wf-src2", "wf-fixed", 2)
    ran: list[str] = []

    def fixed_handler(step) -> str:
        ran.append(step.step_id)
        return f"fixed-{step.step_id}"

    result = executor.execute(
        "wf-fixed",
        [{"step_id": "s1", "name": "one"}],  # ignored: persisted state wins
        fixed_handler,
    )
    assert result.status == "completed"
    assert ran == ["s3"]  # only the fork point onward re-executed
    assert result.steps[0].result == "result-s1"  # original results preserved
    assert result.steps[2].result == "fixed-s3"


def test_fork_missing_source_raises(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)
    with pytest.raises(DurableError):
        executor.fork_workflow("ghost", "wf-x", 0)


def test_fork_existing_target_raises(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)
    executor.execute("wf-a", [{"step_id": "s1", "name": "x"}], lambda step: 1)
    executor.execute("wf-b", [{"step_id": "s1", "name": "x"}], lambda step: 1)
    with pytest.raises(DurableError):
        executor.fork_workflow("wf-a", "wf-b", 0)


def test_fork_out_of_range_step_raises(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)
    executor.execute("wf-c", [{"step_id": "s1", "name": "x"}], lambda step: 1)
    with pytest.raises(DurableError):
        executor.fork_workflow("wf-c", "wf-d", 99)
    with pytest.raises(DurableError):
        executor.fork_workflow("wf-c", "wf-e", -1)


def test_fork_at_zero_is_full_rerun(tmp_path) -> None:
    executor = DurableExecutor(tmp_path)
    executor.execute("wf-z", [{"step_id": "s1", "name": "x"}], lambda step: "v")
    forked = executor.fork_workflow("wf-z", "wf-z2", 0)
    assert forked.current_step == 0
    assert all(s.status is StepStatus.PENDING for s in forked.steps)


def test_fork_incomplete_pre_step_reexecutes_first(tmp_path) -> None:
    # DBOS replay semantics: a pre-fork step without a recorded result cannot
    # be trusted, so execution resumes at IT, not at the requested fork step.
    executor = DurableExecutor(tmp_path)
    _run_failing_workflow(executor, "wf-inc")  # fails at s3 (index 2)
    # Rewrite history: make s3 look completed on disk, then fail at s2 instead.
    wf = executor.get_workflow("wf-inc")
    assert wf is not None
    wf.steps[2].status = StepStatus.COMPLETED
    wf.steps[2].result = "result-s3"
    wf.steps[1].status = StepStatus.PENDING
    wf.steps[1].result = None
    executor._persist(wf)
    forked = executor.fork_workflow("wf-inc", "wf-inc2", 2)
    # step 1 (index 1) is PENDING before the fork point -> resume there.
    assert forked.current_step == 1
