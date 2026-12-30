"""Regression tests for the rate-limit race under concurrent workers.

The pre-fix sequence — read ``_last_start``, compute wait, sleep, THEN
record the start — let two concurrent workers derive their waits from the
same stale timestamp and start together, voiding min_interval entirely.
These tests pin the reservation semantics: slots are claimed atomically,
spaced by construction, independent of wall-clock timing.
"""

from __future__ import annotations

import threading
import time

from runtime.durable import DurableExecutor
from runtime.durable_queue import DurableQueue


def _make_queue(tmp_path, min_interval: float) -> DurableQueue:
    executor = DurableExecutor(tmp_path / "state")
    return DurableQueue(executor, "test-queue", concurrency=2, min_interval_seconds=min_interval)


def test_reservations_are_strictly_spaced(tmp_path) -> None:
    q = _make_queue(tmp_path, min_interval=1.0)
    # Freeze the clock: if reservations are atomic, each concurrent caller
    # still gets a distinct slot exactly min_interval apart — no worker can
    # observe a stale _last_start because the claim happens inside the lock.
    frozen = time.time()
    original_time = time.time

    def fake_time() -> float:
        return frozen

    # time.sleep is already a no-op in the fast tier (root conftest), so
    # the throttle body runs straight through — the reservation arithmetic
    # is the whole observable behavior.
    time.time = fake_time  # type: ignore[assignment]
    try:
        threads = [threading.Thread(target=q._throttle) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)
        # Four reservations at frozen time: first at max(frozen, 0+1)=frozen,
        # each subsequent exactly +1.0. Final _last_start = frozen + 3.0.
        assert q._last_start == frozen + 3.0
    finally:
        time.time = original_time  # type: ignore[assignment]


def test_zero_interval_disables_throttle(tmp_path) -> None:
    q = _make_queue(tmp_path, min_interval=0)
    before = q._last_start
    q._throttle()
    assert q._last_start == before  # untouched when disabled


def test_reservation_moves_forward_in_real_time(tmp_path) -> None:
    q = _make_queue(tmp_path, min_interval=0.05)
    first = q._last_start
    q._throttle()
    after_one = q._last_start
    assert after_one > first  # slot claimed
    # Second immediate call: spaced by the interval. Epoch timestamps are
    # huge, so float noise eats sub-microsecond precision — compare against
    # a microsecond-tolerant bound rather than exact decimal arithmetic.
    q._throttle()
    after_two = q._last_start
    assert after_two - after_one >= 0.05 - 1e-6
