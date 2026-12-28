#!/usr/bin/env python3
"""Human-in-the-loop approval gate for high-impact tool calls.

Ported from the bittersecurity/decepticon study (``middleware/hitl.py``):
autonomous execution cannot be all-or-nothing — some actions need a human
stop-the-line gate because their blast radius exceeds the operator's stated
risk tolerance (destructive ops, credential access, production mutation).

The extraction is framework-agnostic and keeps the original's contracts:

- **declarative policy** — rules match tool-name patterns and/or argument
  content; each rule carries its timeout, its timeout default, and an
  audit-only mode that records the call and runs it without waiting;
- **fail-closed timeout** — no operator response within the timeout means
  ``deny`` by default. Safety is the default, never the exception;
- **decision actions** — ``allow`` passes through, ``deny`` blocks with a
  structured reason, ``redirect`` substitutes operator-supplied arguments
  (the tool still runs, but on the operator's terms);
- **secret redaction** — arguments are redacted before they leave the
  process boundary, so the approval channel never carries credentials;
- **transport abstraction** — submit/wait protocol; ships with an
  in-process transport and a filesystem jsonl transport.

Stack-ordering note from the original: approval sits ABOVE the hard policy
gates, because operator approval must never override them — defense in
depth. In aiZee terms: HITL is additive friction, not a policy bypass.
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

DEFAULT_TIMEOUT_SECONDS = 300.0
SECRET_KEY_RE = re.compile(r"(password|passwd|token|secret|apikey|api_key|credential|private)", re.IGNORECASE)
REDACTED = "***"


class HITLError(ValueError):
    """Raised when policy or decision data is malformed."""


@dataclass(frozen=True)
class ApprovalPolicyRule:
    """One approval rule. ``tool_pattern`` is a regex over the tool name.

    ``arg_pattern`` optionally constrains the match further: it is matched
    against the json-serialized (unredacted) arguments, so a rule can target
    "rm only when the args mention a root path" style shapes. ``audit_only``
    rules record the call and let it run without awaiting a decision.
    """

    tool_pattern: str
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    default_on_timeout: str = "deny"
    reason: str = ""
    audit_only: bool = False
    arg_pattern: str | None = None

    def __post_init__(self) -> None:
        if not self.tool_pattern:
            raise HITLError("tool_pattern is required")
        try:
            re.compile(self.tool_pattern)
        except re.error as exc:
            raise HITLError(f"invalid tool_pattern regex: {exc}") from exc
        if self.arg_pattern is not None:
            try:
                re.compile(self.arg_pattern)
            except re.error as exc:
                raise HITLError(f"invalid arg_pattern regex: {exc}") from exc
        if self.default_on_timeout not in {"deny", "allow"}:
            raise HITLError("default_on_timeout must be 'deny' or 'allow'")
        if self.timeout_seconds <= 0:
            raise HITLError("timeout_seconds must be positive")

    def matches(self, tool_name: str, serialized_args: str) -> bool:
        """True when this rule applies to the call."""
        if not re.search(self.tool_pattern, tool_name):
            return False
        return self.arg_pattern is None or bool(re.search(self.arg_pattern, serialized_args))


def redact_args(args: dict[str, Any]) -> dict[str, Any]:
    """Redact secret-looking keys recursively before crossing process boundaries."""
    redacted: dict[str, Any] = {}
    for key, value in args.items():
        if SECRET_KEY_RE.search(str(key)):
            redacted[key] = REDACTED
        elif isinstance(value, dict):
            redacted[key] = redact_args(value)
        elif isinstance(value, list):
            redacted[key] = [
                redact_args(item) if isinstance(item, dict) else item for item in value
            ]
        else:
            redacted[key] = value
    return redacted


@dataclass(frozen=True)
class ApprovalRequest:
    """A pending approval emitted to the operator."""

    request_id: str
    tool_name: str
    tool_args_redacted: dict[str, Any]
    reason: str
    audit_only: bool
    created_at: float
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_jsonl(self) -> str:
        return json.dumps(
            {
                "kind": "approval_audit" if self.audit_only else "approval_request",
                "request_id": self.request_id,
                "tool_name": self.tool_name,
                "tool_args_redacted": self.tool_args_redacted,
                "reason": self.reason,
                "audit_only": self.audit_only,
                "created_at": self.created_at,
                "metadata": self.metadata,
            },
            ensure_ascii=False,
            default=str,
        )


@dataclass(frozen=True)
class ApprovalDecision:
    """Operator response: allow / deny / redirect."""

    request_id: str
    action: str
    operator_note: str = ""
    redirect_args: dict[str, Any] | None = None
    decided_at: float = 0.0

    def __post_init__(self) -> None:
        if self.action not in {"allow", "deny", "redirect"}:
            raise HITLError(f"unknown decision action: {self.action!r}")
        if self.action == "redirect" and self.redirect_args is None:
            raise HITLError("redirect decisions require redirect_args")

    def to_jsonl(self) -> str:
        return json.dumps(
            {
                "request_id": self.request_id,
                "action": self.action,
                "operator_note": self.operator_note,
                "redirect_args": self.redirect_args,
                "decided_at": self.decided_at,
            },
            ensure_ascii=False,
            default=str,
        )

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> ApprovalDecision:
        return cls(
            request_id=str(payload.get("request_id", "")),
            action=str(payload.get("action", "deny")),
            operator_note=str(payload.get("operator_note", "")),
            redirect_args=payload.get("redirect_args"),
            decided_at=float(payload.get("decided_at", 0.0)),
        )


@runtime_checkable
class ApprovalTransport(Protocol):
    """Transport contract for shuttling approvals to the operator surface."""

    def submit(self, request: ApprovalRequest) -> None:
        ...

    def wait_for_decision(self, request_id: str, timeout: float) -> ApprovalDecision | None:
        ...


class InProcessApprovalTransport:
    """In-memory transport for tests and single-process operator surfaces.

    Operator code calls :meth:`provide_decision` to unblock a pending request.
    """

    def __init__(self) -> None:
        self.requests: list[ApprovalRequest] = []
        self._decisions: dict[str, ApprovalDecision] = {}
        self._condition = threading.Condition()

    def submit(self, request: ApprovalRequest) -> None:
        with self._condition:
            self.requests.append(request)

    def provide_decision(self, decision: ApprovalDecision) -> None:
        with self._condition:
            self._decisions[decision.request_id] = decision
            self._condition.notify_all()

    def wait_for_decision(self, request_id: str, timeout: float) -> ApprovalDecision | None:
        # Condition-signaled, not polled: a sleep-mocking test harness cannot
        # turn this into a spin loop, and the operator thread is never starved.
        deadline = time.monotonic() + timeout
        with self._condition:
            while request_id not in self._decisions:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._condition.wait(timeout=remaining)
            return self._decisions.get(request_id)


class FileApprovalTransport:
    """Filesystem jsonl transport — the cross-process operator channel.

    Requests append to ``requests.jsonl``; the operator surface writes
    decisions to ``decisions.jsonl`` (one json object per line). Polling is
    line-based and tolerant of partial trailing writes.
    """

    def __init__(self, directory: Path, poll_seconds: float = 0.5) -> None:
        self._dir = directory
        self._poll = poll_seconds

    @property
    def requests_path(self) -> Path:
        return self._dir / "requests.jsonl"

    @property
    def decisions_path(self) -> Path:
        return self._dir / "decisions.jsonl"

    def submit(self, request: ApprovalRequest) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        with self.requests_path.open("a", encoding="utf-8") as handle:
            handle.write(request.to_jsonl() + "\n")

    def _read_decisions(self) -> dict[str, ApprovalDecision]:
        if not self.decisions_path.exists():
            return {}
        try:
            raw = self.decisions_path.read_text(encoding="utf-8")
        except OSError:
            return {}
        decisions: dict[str, ApprovalDecision] = {}
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(payload, dict) or "request_id" not in payload:
                continue
            try:
                decision = ApprovalDecision.from_dict(payload)
            except (HITLError, TypeError, ValueError):
                continue
            decisions[decision.request_id] = decision
        return decisions

    def post_decision(self, decision: ApprovalDecision) -> None:
        """Operator-side helper: append a decision for a pending request."""
        self._dir.mkdir(parents=True, exist_ok=True)
        with self.decisions_path.open("a", encoding="utf-8") as handle:
            handle.write(decision.to_jsonl() + "\n")

    def wait_for_decision(self, request_id: str, timeout: float) -> ApprovalDecision | None:
        # Polling is inherent to a cross-process file channel, but the wait
        # between polls goes through Event.wait — real OS timing that a
        # sleep-mocking test harness cannot flatten into a spin loop.
        deadline = time.monotonic() + timeout
        wake = threading.Event()
        while True:
            decision = self._read_decisions().get(request_id)
            if decision is not None:
                return decision
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            wake.wait(timeout=min(self._poll, remaining))


@dataclass(frozen=True)
class GateVerdict:
    """The gate's answer for one tool call."""

    outcome: str  # allow | deny | redirect | audit
    tool_name: str
    effective_args: dict[str, Any]
    request: ApprovalRequest | None
    decision: ApprovalDecision | None
    timed_out: bool = False

    @property
    def allowed(self) -> bool:
        return self.outcome in {"allow", "redirect", "audit"}


class HITLGate:
    """Evaluate tool calls against an approval policy."""

    def __init__(self, rules: list[ApprovalPolicyRule], transport: ApprovalTransport) -> None:
        self._rules = list(rules)
        self._transport = transport

    @property
    def rules(self) -> tuple[ApprovalPolicyRule, ...]:
        return tuple(self._rules)

    def match_rule(self, tool_name: str, tool_args: dict[str, Any]) -> ApprovalPolicyRule | None:
        """First matching rule wins; no match means the call is not gated."""
        serialized = json.dumps(tool_args, ensure_ascii=False, default=str)
        for rule in self._rules:
            if rule.matches(tool_name, serialized):
                return rule
        return None

    def evaluate(
        self,
        tool_name: str,
        tool_args: dict[str, Any],
        metadata: dict[str, Any] | None = None,
    ) -> GateVerdict:
        """Gate one tool call. Ungated calls pass through untouched.

        The verdict carries ``effective_args`` — the arguments the tool
        should actually run with, which differ from the input only on a
        ``redirect`` decision.
        """
        rule = self.match_rule(tool_name, tool_args)
        if rule is None:
            return GateVerdict(
                outcome="allow", tool_name=tool_name, effective_args=tool_args,
                request=None, decision=None,
            )
        request = ApprovalRequest(
            request_id=uuid.uuid4().hex[:16],
            tool_name=tool_name,
            tool_args_redacted=redact_args(tool_args),
            reason=rule.reason,
            audit_only=rule.audit_only,
            created_at=time.time(),
            metadata=metadata or {},
        )
        self._transport.submit(request)
        if rule.audit_only:
            return GateVerdict(
                outcome="audit", tool_name=tool_name, effective_args=tool_args,
                request=request, decision=None,
            )
        decision = self._transport.wait_for_decision(request.request_id, rule.timeout_seconds)
        if decision is None:
            if rule.default_on_timeout == "allow":
                return GateVerdict(
                    outcome="allow", tool_name=tool_name, effective_args=tool_args,
                    request=request, decision=None, timed_out=True,
                )
            return GateVerdict(
                outcome="deny", tool_name=tool_name, effective_args=tool_args,
                request=request, decision=None, timed_out=True,
            )
        if decision.action == "allow":
            return GateVerdict(
                outcome="allow", tool_name=tool_name, effective_args=tool_args,
                request=request, decision=decision,
            )
        if decision.action == "redirect":
            return GateVerdict(
                outcome="redirect", tool_name=tool_name,
                effective_args=dict(decision.redirect_args or {}),
                request=request, decision=decision,
            )
        return GateVerdict(
            outcome="deny", tool_name=tool_name, effective_args=tool_args,
            request=request, decision=decision,
        )
