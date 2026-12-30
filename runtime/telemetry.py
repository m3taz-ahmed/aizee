"""Telemetry and observability collector for aiZee."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from runtime.audit import redact_sensitive

_logger = logging.getLogger(__name__)


@dataclass
class TelemetryEvent:
    """A single telemetry event."""

    timestamp: str
    type: str
    action: str
    project: str
    status: str
    tokens: int
    cost: float
    metadata: dict[str, Any]


class TelemetryCollector:
    """Collects and persists runtime telemetry events."""

    _MAX_LOG_SIZE = 100 * 1024 * 1024  # 100 MB
    _MAX_ROTATED = 5

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root
        self.log_path = project_root / "state" / "telemetry.jsonl"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        # Settings override layer (``telemetry`` section): when ``enabled``
        # is False, record() is a no-op. ``sse_interval`` is the dashboard
        # SSE push cadence in seconds. Both default to the schema values and
        # are overridden by apply_settings_to_kernel.
        self.enabled = True
        self.sse_interval = 5

    def _rotate_if_needed(self) -> None:
        """Rotate the telemetry log if it exceeds the max size."""
        try:
            if self.log_path.exists() and self.log_path.stat().st_size > self._MAX_LOG_SIZE:
                # Rotate: telemetry.jsonl -> telemetry.jsonl.1, .1 -> .2, etc.
                for i in range(self._MAX_ROTATED - 1, 0, -1):
                    old = self.log_path.with_suffix(f".jsonl.{i}")
                    new = self.log_path.with_suffix(f".jsonl.{i + 1}")
                    if old.exists():
                        old.rename(new)
                rotated = self.log_path.with_suffix(".jsonl.1")
                self.log_path.rename(rotated)
        except OSError:  # aizee-scan: ignore A10-SWALLOW — log rotation best-effort
            pass  # Best-effort rotation

    def record(
        self,
        event_type: str,
        action: str,
        status: str,
        tokens: int = 0,
        cost: float = 0.0,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if not self.enabled:
            return  # telemetry.enabled=false in settings - collection is off
        # Telemetry hygiene (e2b discipline): the metadata bag is caller-
        # controlled and historically written raw - a credentials-bearing
        # dict would land in plaintext in telemetry.jsonl. The same shared
        # redaction as the audit log applies here: sensitive keys redacted,
        # secret-looking values redacted, bulk strings length-bounded.
        event = TelemetryEvent(
            timestamp=datetime.now(timezone.utc).isoformat(),
            type=event_type,
            action=action,
            project=str(self.project_root),
            status=status,
            tokens=tokens,
            cost=cost,
            metadata=redact_sensitive(metadata or {}),
        )
        self._rotate_if_needed()
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(event), default=str) + "\n")

    def query(self, limit: int = 100, event_type: str | None = None) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        if not self.log_path.exists():
            return events
        # Tail-read: use a bounded deque to avoid loading the entire file
        # into memory (prevents RAM bloat on large telemetry logs). The bound
        # is generous (10x limit, min 1000) so sparse event types are still
        # found without scanning the whole file.
        from collections import deque
        tail: deque[str] = deque(maxlen=max(limit * 10, 1000))
        with self.log_path.open("r", encoding="utf-8") as f:
            for line in f:
                tail.append(line)
        for line in reversed(tail):
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event_type and data.get("type") != event_type:
                continue
            events.append(data)
            if len(events) >= limit:
                break
        return events

    def summary(self, max_lines: int = 50000) -> dict[str, Any]:
        total_events = 0
        by_type: dict[str, int] = {}
        by_status: dict[str, int] = {}
        total_tokens = 0
        total_cost = 0.0
        if self.log_path.exists():
            from collections import deque

            # Tail-read: only process the last ``max_lines`` lines to avoid
            # O(file-size) I/O on large telemetry logs (up to 100 MB).
            tail: deque[str] = deque(maxlen=max_lines)
            with self.log_path.open("r", encoding="utf-8") as f:
                for line in f:
                    tail.append(line)
            for line in tail:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                total_events += 1
                by_type[data.get("type", "unknown")] = by_type.get(data.get("type", "unknown"), 0) + 1
                by_status[data.get("status", "unknown")] = by_status.get(data.get("status", "unknown"), 0) + 1
                total_tokens += data.get("tokens", 0)
                total_cost += data.get("cost", 0.0)
        return {
            "total_events": total_events,
            "by_type": by_type,
            "by_status": by_status,
            "total_tokens": total_tokens,
            "total_cost": total_cost,
        }


def system_metrics() -> dict[str, Any]:
    """Return basic system metrics."""
    try:
        import psutil

        mem = psutil.virtual_memory()
        return {
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "memory_percent": mem.percent,
            "memory_used_mb": mem.used // (1024 * 1024),
            "memory_total_mb": mem.total // (1024 * 1024),
        }
    except Exception as exc:
        _logger.debug("system metrics collection failed: %s", exc, exc_info=True)
        return {
            "cpu_percent": 0.0,
            "memory_percent": 0.0,
            "memory_used_mb": 0,
            "memory_total_mb": 0,
        }
