#!/usr/bin/env python3
"""Durable queues on top of the durable executor (DBOS-inspired, MIT pattern).

A plain executor answers "run this workflow"; production systems also need
"run these N workflows with bounded concurrency, deduplicated, in priority
order, surviving process death". This module provides that layer without any
external broker: queue state lives in JSON files next to the workflow state
and every mutation is persisted atomically before work proceeds.

Semantics (mirroring DBOS durable queues):

- **Persistence-first**: ``enqueue()`` writes before returning; a crash
  afterwards never loses the item.
- **Crash recovery**: items left ``running`` by a dead process revert to
  ``pending`` when the queue is next loaded; the underlying
  :class:`~runtime.durable.DurableExecutor` resumes their workflows from the
  last completed step.
- **Dedup keys**: an item whose dedup key is already pending or running is
  rejected (returns ``False``). Keys are released on completion, so a
  finished task may be re-enqueued - the release matches DBOS exactly.
- **Priority**: higher ``priority`` runs first; ties break FIFO.
- **Concurrency + rate limit**: ``drain()`` runs at most ``concurrency``
  workflows in parallel threads and waits ``min_interval_seconds`` between
  workflow starts (DBOS worker-concurrency/rate-limit equivalents).

Queue files live in ``<state_dir>/_queues/<name>.json`` - a subdirectory so
``DurableExecutor.list_workflows()`` (which globs the root) never sees them.

Usage::

    executor = DurableExecutor(Path("./state/durable"))
    queue = DurableQueue(executor, "emails", concurrency=2)
    queue.enqueue("wf-1", steps, priority=10, dedup_key="user-42-welcome")
    results = queue.drain(handler)
"""

from __future__ import annotations

import contextlib
import heapq
import json
import logging
import os
import tempfile
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from runtime.durable import CompensateHandler, DurableExecutor, DurableWorkflow, StepHandler
from runtime.schemas import AizeeError, ErrorSeverity

_logger = logging.getLogger(__name__)

_ITEM_STATUSES = ("pending", "running", "completed", "failed")


class DurableQueueError(AizeeError):
    """Raised when queue operations encounter an error."""

    def __init__(self, message: str, context: dict[str, Any] | None = None) -> None:
        super().__init__("DURABLE_QUEUE_ERROR", message, ErrorSeverity.HIGH, context)


@dataclass
class QueueItem:
    """One enqueued workflow submission.

    Attributes:
        workflow_id: Executor-facing id; also the exactly-once submission key.
        steps: Step dicts forwarded to ``DurableExecutor.execute``.
        priority: Higher runs first (ties FIFO via enqueued_at).
        dedup_key: Optional caller-supplied deduplication key.
        status: pending/running/completed/failed.
        enqueued_at: Unix timestamp of first acceptance.
    """

    workflow_id: str
    steps: list[dict[str, Any]]
    priority: int = 0
    dedup_key: str | None = None
    status: str = "pending"
    enqueued_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        """Serialize for JSON persistence."""
        return {
            "workflow_id": self.workflow_id,
            "steps": self.steps,
            "priority": self.priority,
            "dedup_key": self.dedup_key,
            "status": self.status,
            "enqueued_at": self.enqueued_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> QueueItem:
        """Deserialize; unknown keys are ignored for forward compatibility."""
        return cls(
            workflow_id=data["workflow_id"],
            steps=data.get("steps", []),
            priority=int(data.get("priority", 0)),
            dedup_key=data.get("dedup_key"),
            status=data.get("status", "pending"),
            enqueued_at=float(data.get("enqueued_at", 0.0)),
        )


class DurableQueue:
    """Persistent, concurrency-limited workflow queue over a DurableExecutor.

    Thread-safe: mutations are serialized through an internal lock and every
    mutation is flushed to disk before the lock is released.
    """

    def __init__(
        self,
        executor: DurableExecutor,
        name: str,
        *,
        concurrency: int = 1,
        min_interval_seconds: float = 0.0,
    ) -> None:
        if concurrency < 1:
            raise DurableQueueError("concurrency must be >= 1", context={"concurrency": concurrency})
        if not name or "/" in name or "\\" in name:
            raise DurableQueueError("queue name must be a non-empty bare filename", context={"name": name})
        self._executor = executor
        self._name = name
        self._concurrency = concurrency
        self._min_interval = min_interval_seconds
        self._lock = threading.RLock()
        self._items: dict[str, QueueItem] = {}
        self._last_start = 0.0
        self._load()

    # -- Public API ---------------------------------------------------------

    def enqueue(
        self,
        workflow_id: str,
        steps: list[dict[str, Any]],
        *,
        priority: int = 0,
        dedup_key: str | None = None,
    ) -> bool:
        """Persist a workflow submission. Returns False on dedup rejection.

        Re-submitting an existing *pending/running* workflow_id is a no-op
        returning False: the id is the exactly-once submission key, so a
        duplicate can never cause a second execution.
        """
        if not workflow_id:
            raise DurableQueueError("workflow_id is required")
        with self._lock:
            existing = self._items.get(workflow_id)
            if existing is not None and existing.status in ("pending", "running"):
                return False
            if dedup_key is not None and self._dedup_in_flight(dedup_key):
                return False
            self._items[workflow_id] = QueueItem(
                workflow_id=workflow_id, steps=list(steps), priority=priority, dedup_key=dedup_key
            )
            self._persist()
        _logger.info("queue %s: enqueued %s (priority=%d)", self._name, workflow_id, priority)
        return True

    def drain(
        self,
        handler: StepHandler,
        compensate: CompensateHandler | None = None,
        *,
        max_items: int | None = None,
    ) -> list[DurableWorkflow]:
        """Execute pending items in priority order until the queue empties.

        Blocks until done. Items are popped in priority order and submitted
        to the worker pool, which caps true parallelism at ``concurrency``;
        pool FIFO scheduling preserves the priority order of starts. Each
        item runs through ``DurableExecutor.execute`` so mid-drain crashes
        lose nothing: re-instantiating the queue and calling ``drain`` again
        resumes exactly where things stopped.
        """
        futures: list[Future[DurableWorkflow]] = []
        budget = max_items if max_items is not None else len(self._items)
        with ThreadPoolExecutor(max_workers=self._concurrency) as pool:
            while len(futures) < budget:
                item = self._pop_next()
                if item is None:
                    break
                futures.append(pool.submit(self._execute_item, item, handler, compensate))
        return [f.result() for f in futures]

    def pending(self) -> list[str]:
        """Workflow ids currently waiting (not running/finished)."""
        with self._lock:
            return sorted(wid for wid, it in self._items.items() if it.status == "pending")

    def stats(self) -> dict[str, int]:
        """Count of items by status - the observability surface for the queue."""
        with self._lock:
            counts = dict.fromkeys(_ITEM_STATUSES, 0)
            for item in self._items.values():
                counts[item.status] = counts.get(item.status, 0) + 1
            counts["total"] = len(self._items)
            return counts

    # -- Internals ------------------------------------------------------------

    def _execute_item(
        self,
        item: QueueItem,
        handler: StepHandler,
        compensate: CompensateHandler | None,
    ) -> DurableWorkflow:
        """Run one item through the executor and record the outcome."""
        # The throttle now reserves the start slot atomically — the old
        # post-throttle write to _last_start is gone because the slot is
        # claimed inside the throttle itself (see its docstring).
        self._throttle()
        try:
            workflow = self._executor.execute(item.workflow_id, item.steps, handler, compensate)
        except Exception:
            self._finish(item, "failed")
            raise
        self._finish(item, "completed" if workflow.status == "completed" else "failed")
        return workflow

    def _pop_next(self) -> QueueItem | None:
        """Atomically take the highest-priority pending item, marking it running."""
        with self._lock:
            heap: list[tuple[int, float, str]] = [
                (-it.priority, it.enqueued_at, wid)
                for wid, it in self._items.items()
                if it.status == "pending"
            ]
            if not heap:
                return None
            heapq.heapify(heap)
            _, _, wid = heapq.heappop(heap)
            item = self._items[wid]
            item.status = "running"
            self._persist()
            return item

    def _finish(self, item: QueueItem, status: str) -> None:
        """Mark an item finished and persist; releases the dedup key."""
        with self._lock:
            current = self._items.get(item.workflow_id)
            if current is not None:
                current.status = status
                self._persist()

    def _throttle(self) -> None:
        """Enforce min_interval between workflow starts (rate limiting).

        Reservation discipline: the start slot is claimed atomically inside
        the lock — each worker reserves a slot ``min_interval`` after the
        previously reserved one — then sleeps OUTSIDE the lock. The naive
        read-then-sleep-then-record sequence raced under concurrency>1:
        two workers computed waits from the same stale ``_last_start`` and
        started together, silently voiding the rate limit.
        """
        if self._min_interval <= 0:
            return
        with self._lock:
            now = time.time()
            start_at = max(now, self._last_start + self._min_interval)
            self._last_start = start_at
        delay = start_at - time.time()
        if delay > 0:
            time.sleep(delay)

    def _dedup_in_flight(self, dedup_key: str) -> bool:
        """True if dedup_key is held by a pending/running item (released on finish)."""
        return any(
            it.dedup_key == dedup_key and it.status in ("pending", "running")
            for it in self._items.values()
        )

    def _queue_path(self) -> Path:
        return self._executor.state_dir / "_queues" / f"{self._name}.json"

    def _persist(self) -> None:
        """Atomically write queue state (temp file + os.replace)."""
        path = self._queue_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(
            {"name": self._name, "items": [it.to_dict() for it in self._items.values()]},
            default=str,
            indent=2,
        )
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp", prefix=f"{self._name}.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(data)
            os.replace(tmp, str(path))
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise

    def _load(self) -> None:
        """Load persisted state; items stuck in ``running`` revert to pending."""
        path = self._queue_path()
        if not path.is_file():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise DurableQueueError(f"corrupt queue state: {exc}", context={"path": str(path)}) from exc
        for raw in data.get("items", []):
            item = QueueItem.from_dict(raw)
            if item.status == "running":
                # The process died mid-drain; the executor still holds the
                # workflow checkpoint, so re-queueing is safe and correct.
                item.status = "pending"
            self._items[item.workflow_id] = item


__all__ = [
    "DurableQueue",
    "DurableQueueError",
    "QueueItem",
]
