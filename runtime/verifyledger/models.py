#!/usr/bin/env python3
"""Ledger data model: rows, states, validation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any

from runtime.schemas import AizeeError, ErrorSeverity

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
KINDS = ("state", "transition", "precondition", "postcondition", "invariant", "liveness")
LEVELS = ("exhaustive", "bounded", "sampled")
LEDGER_COLUMNS = (
    "id", "kind", "property", "covers", "covers_hash", "command",
    "level", "red", "status", "checked_at", "commit", "ran_hash",
)
HISTORY_COLUMNS = ("ts", "id", "event", "commit", "hash", "note", "result")
LEDGER_DIR = "verify"
MIN_PROPERTY_LEN = 12

CODE_RE = re.compile(
    r"\.(?:py|mjs|cjs|js|jsx|ts|tsx|go|rs|java|kt|swift|rb|c|cc|cpp|h|hpp|cs|php|lua|gd|scala|ex|exs|clj|dart|zig)$",
    re.IGNORECASE,
)
TEST_FILE_RE = re.compile(
    r"(?:^|/)(?:tests?|__tests__|spec|specs|e2e|fixtures)/|\.(?:test|spec)\.[a-z]+$|(?:^|/)[^/]*\.config\.[a-z]+$|"
    r"(?:^|/)test_[^/]*\.py$|(?:^|/)[^/]*_test\.py$|(?:^|/)conftest\.py$",
    re.IGNORECASE,
)
SKIP_DIRS = frozenset({
    "node_modules", ".git", ".task", "dist", "build", "coverage", ".next",
    "vendor", "venv", ".venv", "__pycache__", ".pytest_cache", ".mypy_cache",
})


class LedgerError(AizeeError):
    """Raised when a ledger invariant is violated."""

    def __init__(
        self,
        error_code: str,
        message: str,
        context: dict[str, Any] | None = None,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
    ) -> None:
        super().__init__(error_code, message, severity, context)


class RowState(str, Enum):
    """The honesty states of one property row."""

    HOLDS = "holds"  # green, current, and has failed on a seeded defect
    BROKEN = "broken"  # the last run failed
    STALE = "stale"  # covered code changed since the last sync
    UNPROVEN = "unproven"  # green but no failing run on file
    UNCHECKED = "unchecked"  # never run
    WAIVED = "waived"  # recorded decision: no property can be written


@dataclass
class LedgerRow:
    """One property claimed about the code it covers."""

    id: str
    kind: str
    property: str
    covers: str
    covers_hash: str = ""
    command: str = ""
    level: str = ""
    red: str = ""
    status: str = "unchecked"
    checked_at: str = ""
    commit: str = ""
    ran_hash: str = ""

    def covers_list(self) -> list[str]:
        return split_covers(self.covers)

    def to_cells(self) -> list[str]:
        return [str(getattr(self, name)) for name in LEDGER_COLUMNS]

    @classmethod
    def from_cells(cls, cells: list[str]) -> LedgerRow:
        data: dict[str, Any] = {
            name: cells[index] if index < len(cells) else ""
            for index, name in enumerate(LEDGER_COLUMNS)
        }
        return cls(**data)


def split_covers(text: str) -> list[str]:
    """The covers field as clean relative paths."""
    return [
        part
        for part in (
            piece.strip().removeprefix("./").rstrip("/")
            for piece in str(text or "").split(",")
        )
        if part
    ]


def validate_row(row: LedgerRow, existing_ids: set[str], root_exists: Any) -> list[str]:
    """Plain-words validation errors; empty means the row is well-formed."""
    errors: list[str] = []
    if not ID_RE.match(row.id or ""):
        errors.append("id must be lowercase words joined by hyphens")
    if row.kind not in KINDS:
        errors.append("kind must be one of " + ", ".join(KINDS))
    if len((row.property or "").strip()) < MIN_PROPERTY_LEN:
        errors.append("property must be one plain sentence that says what always holds")
    if row.level not in LEVELS:
        errors.append(
            "level must be one of " + ", ".join(LEVELS) + " — say what the check really does: "
            "exhaustive visits every state, bounded stopped at a limit, sampled is random cases"
        )
    if not (row.command or "").strip():
        errors.append("command is missing — it runs from the project root and exits 0 when the property holds")
    covers = split_covers(row.covers)
    if not covers:
        errors.append("covers is missing — list the files or folders whose code the property is about")
    gone = [entry for entry in covers if not root_exists(entry)]
    if gone:
        errors.append("covers names paths that do not exist: " + ", ".join(gone))
    if any(entry.startswith("/") or ".." in entry.split("/") for entry in covers):
        errors.append("covers must stay inside the project")
    if row.id in existing_ids:
        errors.append(f"the id {row.id} is already in the ledger — amend it, or pick another id")
    return errors
