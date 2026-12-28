#!/usr/bin/env python3
"""Mid-run operator steering — guidance inbox drained into agent context.

Ported from the bittersecurity/decepticon study
(``middleware/operator_steering.py``): long autonomous runs cannot be
all-or-nothing. The operator needs to inject guidance, reprioritize work,
add exclusions or provide hints WITHOUT killing and restarting the run.
The mechanism is a filesystem inbox: a CLI or dashboard writes
``inbox.jsonl``; the agent loop drains it at the start of each turn so
guidance lands on the very next step.

The extraction keeps the original's atomicity contract, which is the
load-bearing detail:

    read inbox in full → append to archive → only then clear inbox

If the archive write fails the inbox is NOT cleared, so messages survive
for the next turn instead of silently vanishing.

Unlike ``runtime/handoff`` (context reset between sessions), steering is
mid-run and non-destructive: the run continues with new information.
"""
from __future__ import annotations

import contextlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

INBOX_FILENAME = "inbox.jsonl"
ARCHIVE_FILENAME = "archive.jsonl"

#: Recognised guidance kinds — anything else falls through as generic guidance.
KINDS = frozenset(
    {
        "guidance",
        "reprioritize",
        "exclude",
        "credential",
        "hint",
        "abort_objective",
    }
)

_PRIORITIES = frozenset({"low", "normal", "high", "urgent"})


class SteeringError(ValueError):
    """Raised when a guidance message is malformed."""


@dataclass(frozen=True)
class GuidanceMessage:
    """One operator guidance entry."""

    kind: str
    text: str
    priority: str = "normal"
    posted_at: float = 0.0
    consumed_at: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)

    def to_jsonl(self) -> str:
        payload: dict[str, Any] = {
            "kind": self.kind,
            "text": self.text,
            "priority": self.priority,
            "posted_at": self.posted_at,
        }
        payload.update(self.extra)
        return json.dumps(payload, ensure_ascii=False)


def validate_message(kind: str, text: str, priority: str) -> None:
    """Fail fast on malformed guidance before it reaches the inbox."""
    if not text or not text.strip():
        raise SteeringError("guidance text must be non-empty")
    if priority not in _PRIORITIES:
        raise SteeringError(
            f"priority must be one of {sorted(_PRIORITIES)}, got {priority!r}"
        )
    if len(kind) > 64 or "\n" in kind:
        raise SteeringError("kind must be a short single-line label")


def format_guidance(messages: list[dict[str, Any]]) -> str:
    """Format drained guidance messages for injection into agent context."""
    parts: list[str] = ["\n## Operator Guidance (injected mid-run)\n"]
    for msg in messages:
        kind = msg.get("kind", "guidance")
        text = msg.get("text", "")
        priority = msg.get("priority", "normal")
        if kind == "reprioritize":
            parts.append(f"**REPRIORITIZE**: {text}")
        elif kind == "exclude":
            parts.append(f"**NEW EXCLUSION**: {text} — do NOT touch this target/path.")
        elif kind == "credential":
            parts.append(f"**CREDENTIAL PROVIDED**: {text}")
        elif kind == "hint":
            parts.append(f"**OPERATOR HINT**: {text}")
        elif kind == "abort_objective":
            parts.append(f"**ABORT OBJECTIVE**: {text} — stop working on this immediately.")
        else:
            parts.append(f"**GUIDANCE** [{priority}]: {text}")
    parts.append("\n---\n")
    return "\n".join(parts)


class SteeringInbox:
    """Filesystem-backed guidance inbox for one run."""

    def __init__(self, guidance_dir: Path) -> None:
        self._dir = guidance_dir

    @property
    def inbox_path(self) -> Path:
        return self._dir / INBOX_FILENAME

    @property
    def archive_path(self) -> Path:
        return self._dir / ARCHIVE_FILENAME

    def post(
        self,
        text: str,
        kind: str = "guidance",
        priority: str = "normal",
        **extra: Any,
    ) -> GuidanceMessage:
        """Append one guidance message to the inbox."""
        validate_message(kind, text, priority)
        message = GuidanceMessage(
            kind=kind, text=text, priority=priority, posted_at=time.time(), extra=extra
        )
        self._dir.mkdir(parents=True, exist_ok=True)
        with self.inbox_path.open("a", encoding="utf-8") as handle:
            handle.write(message.to_jsonl() + "\n")
        return message

    def pending_count(self) -> int:
        """Number of undrained messages (0 when no inbox exists)."""
        if not self.inbox_path.exists():
            return 0
        try:
            return sum(
                1
                for line in self.inbox_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            )
        except OSError:
            return 0

    def drain(self) -> list[dict[str, Any]]:
        """Read, archive and clear all pending guidance — atomically.

        The inbox is read in full, appended to the archive, then cleared.
        If the archive write fails the inbox is NOT cleared so the messages
        survive for the next turn. Corrupt lines are dropped defensively:
        one bad write must not deadlock the steering channel.
        """
        if not self.inbox_path.exists():
            return []
        try:
            raw = self.inbox_path.read_text(encoding="utf-8").strip()
        except OSError:
            return []
        if not raw:
            return []
        messages: list[dict[str, Any]] = []
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                messages.append(parsed)
        if not messages:
            return []
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            with self.archive_path.open("a", encoding="utf-8") as handle:
                for msg in messages:
                    msg["consumed_at"] = time.time()
                    handle.write(json.dumps(msg, ensure_ascii=False, default=str) + "\n")
        except OSError:
            return []
        # Benign by ordering: the archive already holds these messages, so
        # a failed clear can only re-deliver them next turn, never lose them.
        with contextlib.suppress(OSError):
            self.inbox_path.write_text("", encoding="utf-8")
        return messages
