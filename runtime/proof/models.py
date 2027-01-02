#!/usr/bin/env python3
"""Proof-receipt data models: errors, enums, tries, proofs."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from runtime.schemas import AizeeError, ErrorSeverity

PROOF_DIR = "proofs"
TRY_TIMEOUT_S = 600
DID_NOT_RUN = {126, 127}


class ProofError(AizeeError):
    """Raised when a proof-receipt invariant is violated."""

    def __init__(
        self,
        error_code: str,
        message: str,
        context: dict[str, Any] | None = None,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
    ) -> None:
        super().__init__(error_code, message, severity, context)


class ProofKind(str, Enum):
    """The two shapes of small proven work."""

    FIX = "fix"
    FEATURE = "feature"


class ProofState(str, Enum):
    """Lifecycle of a proof."""

    OPEN = "open"
    PROVEN = "proven"
    DROPPED = "dropped"


@dataclass
class ProofTry:
    """One recorded attempt: a command the manager ran, or a picture.

    ``tree`` is the git tree id of the working tree when the try was
    recorded — a try whose tree differs from the current one is stale.
    ``check`` marks the project's own checks (tests, linters); they never
    count as using the result the way the owner would.
    """

    what: str
    before: bool = False
    check: bool = False
    wired: bool = False
    run: str = ""
    expect: str = ""
    cwd: str = "."
    shot: str = ""
    n: int = 0
    at: str = ""
    tree: str | None = None
    exit: int | None = None
    timed_out: bool = False
    missing: bool = False
    passed: bool = False
    inconclusive: bool = False
    inconclusive_reason: str = ""
    said: str = ""
    output: str = ""

    @property
    def key(self) -> str:
        """Identity of the thing tried — same command or same picture words."""
        if self.run:
            return f"run:{self.run}|{self.expect}|{self.cwd}"
        return f"shot:{self.what.lower()}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "what": self.what,
            "before": self.before,
            "check": self.check,
            "wired": self.wired,
            "run": self.run,
            "expect": self.expect,
            "cwd": self.cwd,
            "shot": self.shot,
            "n": self.n,
            "at": self.at,
            "tree": self.tree,
            "exit": self.exit,
            "timed_out": self.timed_out,
            "missing": self.missing,
            "passed": self.passed,
            "inconclusive": self.inconclusive,
            "inconclusive_reason": self.inconclusive_reason,
            "said": self.said,
            "output": self.output,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProofTry:
        return cls(
            what=str(data.get("what", "")),
            before=bool(data.get("before", False)),
            check=bool(data.get("check", False)),
            wired=bool(data.get("wired", False)),
            run=str(data.get("run", "")),
            expect=str(data.get("expect", "")),
            cwd=str(data.get("cwd", ".")),
            shot=str(data.get("shot", "")),
            n=int(data.get("n", 0)),
            at=str(data.get("at", "")),
            tree=data.get("tree"),
            exit=data.get("exit"),
            timed_out=bool(data.get("timed_out", False)),
            missing=bool(data.get("missing", False)),
            passed=bool(data.get("passed", False)),
            inconclusive=bool(data.get("inconclusive", False)),
            inconclusive_reason=str(data.get("inconclusive_reason", "")),
            said=str(data.get("said", "")),
            output=str(data.get("output", "")),
        )


@dataclass
class Proof:
    """The proof of one small task, stored under ``.task/proofs/<id>/``."""

    id: str
    kind: ProofKind
    ask: str
    started_at: str
    in_git: bool = False
    commit: str = ""
    start: str | None = None
    tries: list[ProofTry] = field(default_factory=list)
    finished_at: str = ""
    changed: list[str] | None = None
    review: dict[str, Any] | None = None
    not_checked: list[str] = field(default_factory=list)
    wired: dict[str, Any] | None = None
    failure_path: dict[str, Any] | None = None
    dropped: dict[str, str] | None = None
    version: int = 1

    @property
    def state(self) -> ProofState:
        if self.dropped:
            return ProofState.DROPPED
        if self.finished_at:
            return ProofState.PROVEN
        return ProofState.OPEN

    def latest(self, before: bool) -> dict[str, ProofTry]:
        """The last time each thing was tried, on one side of the change."""
        found: dict[str, ProofTry] = {}
        for entry in self.tries:
            if entry.before == before:
                found[entry.key] = entry
        return found

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "id": self.id,
            "kind": self.kind.value,
            "ask": self.ask,
            "started_at": self.started_at,
            "in_git": self.in_git,
            "commit": self.commit,
            "start": self.start,
            "tries": [t.to_dict() for t in self.tries],
            "finished_at": self.finished_at,
            "changed": self.changed,
            "review": self.review,
            "not_checked": list(self.not_checked),
            "wired": self.wired,
            "failure_path": self.failure_path,
            "dropped": self.dropped,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Proof:
        return cls(
            version=int(data.get("version", 1)),
            id=str(data.get("id", "")),
            kind=ProofKind(str(data.get("kind", "fix"))),
            ask=str(data.get("ask", "")),
            started_at=str(data.get("started_at", "")),
            in_git=bool(data.get("in_git", False)),
            commit=str(data.get("commit", "")),
            start=data.get("start"),
            tries=[ProofTry.from_dict(t) for t in data.get("tries", [])],
            finished_at=str(data.get("finished_at", "")),
            changed=data.get("changed"),
            review=data.get("review"),
            not_checked=[str(g) for g in data.get("not_checked", [])],
            wired=data.get("wired"),
            failure_path=data.get("failure_path"),
            dropped=data.get("dropped"),
        )
