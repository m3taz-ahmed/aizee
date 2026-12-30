"""Tests for runtime.durable_queue - persistent priority queues with dedup."""

from __future__ import annotations

import time

import pytest

from runtime.durable import DurableExecutor
from runtime.durable_queue import DurableQueue, DurableQueueError, QueueItem

STEPS = [{"step_id": "s1", "name": "x"}]


def _queue(tmp_path, name: str = "q", **kwargs) -> DurableQueue:
    return DurableQueue(DurableExecutor(tmp_path / "state"), name, **kwargs)


# -- construction --------------------------------------------------------------


def test_concurrency_must_be_positive(tmp_path) -> None:
    with pytest.raises(DurableQueueError):
        _queue(tmp_path, concurrency=0)


def test_name_must_be_bare_filename(tmp_path) -> None:
    with pytest.raises(DurableQueueError):
        _queue(tmp_path, name="")
    with pytest.raises(DurableQueueError):
        _queue(tmp_path, name="a/b")
    with pytest.raises(DurableQueueError):
        _queue(tmp_path, name="a\\b")


# -- enqueue semantics -----------------------------------------------------------


def test_enqueue_accepts_and_persists(tmp_path) -> None:
    q = _queue(tmp_path)
    assert q.enqueue("wf-1", STEPS) is True
    assert q.pending() == ["wf-1"]
    # A fresh instance sees the item: persistence-first.
    q2 = _queue(tmp_path)
    assert q2.pending() == ["wf-1"]


def test_enqueue_requires_workflow_id(tmp_path) -> None:
    q = _queue(tmp_path)
    with pytest.raises(DurableQueueError):
        q.enqueue("", STEPS)


def test_duplicate_pending_id_rejected(tmp_path) -> None:
    q = _queue(tmp_path)
    assert q.enqueue("wf-1", STEPS) is True
    assert q.enqueue("wf-1", STEPS) is False


def test_dedup_key_rejected_while_in_flight(tmp_path) -> None:
    q = _queue(tmp_path)
    assert q.enqueue("wf-1", STEPS, dedup_key="k") is True
    assert q.enqueue("wf-2", STEPS, dedup_key="k") is False
    assert q.enqueue("wf-3", STEPS, dedup_key="other") is True


def test_dedup_key_released_after_completion(tmp_path) -> None:
    q = _queue(tmp_path)
    q.enqueue("wf-1", STEPS, dedup_key="k")
    q.drain(lambda step: "ok")
    # Key released on completion - re-enqueue must succeed (DBOS semantics).
    assert q.enqueue("wf-2", STEPS, dedup_key="k") is True


# -- drain semantics -------------------------------------------------------------


def test_drain_empty_returns_empty(tmp_path) -> None:
    q = _queue(tmp_path)
    assert q.drain(lambda step: "ok") == []


def test_drain_executes_and_completes(tmp_path) -> None:
    q = _queue(tmp_path)
    q.enqueue("wf-1", STEPS)
    results = q.drain(lambda step: "ok")
    assert len(results) == 1
    assert results[0].status == "completed"
    assert q.stats()["completed"] == 1
    assert q.pending() == []


def test_drain_priority_order(tmp_path) -> None:
    q = _queue(tmp_path)
    q.enqueue("low", STEPS, priority=1)
    q.enqueue("high", STEPS, priority=10)
    q.enqueue("mid", STEPS, priority=5)
    results = q.drain(lambda step: "ok")
    # Results come back in submission order, which is priority order.
    assert [w.workflow_id for w in results] == ["high", "mid", "low"]


def test_drain_fifo_within_same_priority(tmp_path) -> None:
    q = _queue(tmp_path)
    q.enqueue("first", STEPS, priority=5)
    q.enqueue("second", STEPS, priority=5)
    # Deterministic ordering: control the timestamps directly rather than
    # racing a coarse-grained wall clock (Windows time.time granularity is
    # ~15ms, and the fast tier mocks sleep away entirely).
    q._items["first"].enqueued_at = 1.0
    q._items["second"].enqueued_at = 2.0
    q._persist()
    results = q.drain(lambda step: "ok")
    assert [w.workflow_id for w in results] == ["first", "second"]


def test_drain_respects_max_items(tmp_path) -> None:
    q = _queue(tmp_path)
    for i in range(4):
        q.enqueue(f"wf-{i}", STEPS)
    results = q.drain(lambda step: "ok", max_items=2)
    assert len(results) == 2
    assert len(q.pending()) == 2


def test_drain_marks_failed_workflows(tmp_path) -> None:
    q = _queue(tmp_path)
    q.enqueue("wf-bad", STEPS)

    def handler(step) -> None:
        raise ValueError("nope")

    results = q.drain(handler)
    assert results[0].status == "failed"
    assert q.stats()["failed"] == 1


def test_drain_executor_exception_marks_failed_and_raises(tmp_path) -> None:
    q = _queue(tmp_path)
    q.enqueue("wf-x", STEPS)
    # Corrupt the persisted state so execute() itself raises on load/parse.
    state = tmp_path / "state" / "wf-x.json"
    state.write_text("{not json", encoding="utf-8")
    with pytest.raises(Exception):
        q.drain(lambda step: "ok")
    assert q.stats()["failed"] == 1


@pytest.mark.slow
def test_real_parallelism_with_concurrency(tmp_path) -> None:
    # 3x0.5s tasks: serial floor is 1.5s, true parallelism lands near 0.5s.
    # The 1.2s ceiling leaves generous room for persist/AV-scan overhead on
    # the worker threads while staying strictly below the serial floor.
    q = _queue(tmp_path, concurrency=3)
    for i in range(3):
        q.enqueue(f"wf-{i}", STEPS)

    def slow_handler(step) -> str:
        time.sleep(0.5)
        return "ok"

    start = time.monotonic()
    results = q.drain(slow_handler)
    elapsed = time.monotonic() - start
    assert len(results) == 3
    assert all(w.status == "completed" for w in results)
    assert elapsed < 1.2  # serialized execution cannot go below 1.5s


@pytest.mark.slow
def test_throttle_sleeps_when_interval_not_elapsed(tmp_path) -> None:
    # Unit-level contract of _throttle: a workflow "started" 0s ago means the
    # next start must wait out the remaining interval. End-to-end timing
    # assertions cannot measure this reliably because the first item's own
    # persist latency legitimately substitutes for the sleep.
    q = _queue(tmp_path, min_interval_seconds=0.2)
    q._last_start = time.time()
    start = time.monotonic()
    q._throttle()
    assert time.monotonic() - start >= 0.19


@pytest.mark.slow
def test_throttle_noop_when_interval_elapsed(tmp_path) -> None:
    q = _queue(tmp_path, min_interval_seconds=0.2)
    q._last_start = time.time() - 5.0  # long past: no waiting required
    start = time.monotonic()
    q._throttle()
    assert time.monotonic() - start < 0.1


def test_drain_invokes_throttle_per_item(tmp_path, monkeypatch) -> None:
    # Wiring proof without any timing dependence: every executed item must
    # pass through the throttle gate exactly once.
    calls: list[str] = []

    def spy_throttle(self) -> None:
        calls.append("throttled")

    monkeypatch.setattr(DurableQueue, "_throttle", spy_throttle)
    q = _queue(tmp_path, concurrency=1, min_interval_seconds=0.3)
    q.enqueue("wf-1", STEPS)
    q.enqueue("wf-2", STEPS)
    q.drain(lambda step: "ok")
    assert len(calls) == 2


# -- recovery ---------------------------------------------------------------------


def test_running_items_revert_to_pending_on_load(tmp_path) -> None:
    q = _queue(tmp_path)
    q.enqueue("wf-1", STEPS)
    # Simulate crash mid-drain: force item to running in persisted state.
    item = q._pop_next()
    assert item is not None
    q2 = _queue(tmp_path)
    assert q2.pending() == ["wf-1"]


def test_corrupt_queue_state_raises(tmp_path) -> None:
    q = _queue(tmp_path)
    q.enqueue("wf-1", STEPS)
    path = tmp_path / "state" / "_queues" / "q.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(DurableQueueError):
        _queue(tmp_path)


def test_queue_files_hidden_from_workflow_listing(tmp_path) -> None:
    q = _queue(tmp_path)
    q.enqueue("wf-1", STEPS)
    q.drain(lambda step: "ok")
    executor = DurableExecutor(tmp_path / "state")
    ids = executor.list_workflows()
    assert ids == ["wf-1"]  # no phantom queue-<name> entries


# -- misc ---------------------------------------------------------------------------


def test_stats_shape(tmp_path) -> None:
    q = _queue(tmp_path)
    q.enqueue("wf-1", STEPS)
    stats = q.stats()
    assert stats["pending"] == 1
    assert stats["running"] == 0
    assert stats["completed"] == 0
    assert stats["failed"] == 0
    assert stats["total"] == 1


def test_finish_missing_item_is_noop(tmp_path) -> None:
    q = _queue(tmp_path)
    # _finish on a workflow_id that was never enqueued must not crash.
    q._finish(QueueItem(workflow_id="ghost", steps=[]), "completed")
    assert q.stats()["total"] == 0


def test_executor_state_dir_property(tmp_path) -> None:
    executor = DurableExecutor(tmp_path / "state")
    assert executor.state_dir == tmp_path / "state"


def test_throttle_noop_without_interval(tmp_path) -> None:
    q = _queue(tmp_path)
    q._throttle()  # must return immediately when min_interval <= 0

def test_drain_breaks_when_budget_exceeds_queue(tmp_path) -> None:
    # max_items beyond the item count forces the None-pop break path.
    q = _queue(tmp_path)
    q.enqueue("wf-1", STEPS)
    results = q.drain(lambda step: "ok", max_items=5)
    assert len(results) == 1
    assert q.pending() == []


def test_persist_failure_cleans_temp_file(tmp_path, monkeypatch) -> None:
    # A failing os.replace must not strand temp files in the queue dir.
    import runtime.durable_queue as dq_mod

    monkeypatch.setattr(dq_mod.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    q = _queue(tmp_path)
    with pytest.raises(OSError, match="disk full"):
        q.enqueue("wf-1", STEPS)
    queue_dir = tmp_path / "state" / "_queues"
    leftovers = list(queue_dir.glob("*.tmp")) if queue_dir.is_dir() else []
    assert leftovers == []

