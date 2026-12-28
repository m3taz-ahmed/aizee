#!/usr/bin/env python3
"""Code/prose slop data models: tiers, rules, findings, verdicts."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from runtime.schemas import AizeeError, ErrorSeverity


class CodeSlopError(AizeeError):
    """Raised when the code-slop scanner itself is misused."""

    def __init__(
        self,
        error_code: str,
        message: str,
        context: dict[str, Any] | None = None,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
    ) -> None:
        super().__init__(error_code, message, severity, context)


class SlopTier(str, Enum):
    """Enforcement tier, mirroring design_slop_verifier's floor/reflex/finish."""

    FLOOR = "floor"    # never ship; not waivable
    REFLEX = "reflex"  # unguided-model default; waivable on the record
    FINISH = "finish"  # craft advisory


class SlopKind(str, Enum):
    """Whether a finding came from code structure or prose text."""

    CODE = "code"
    PROSE = "prose"


@dataclass(frozen=True)
class SlopFinding:
    """One detected slop instance."""

    rule_id: str
    tier: SlopTier
    kind: SlopKind
    path: str
    line: int
    evidence: str
    suggestion: str
    waived: bool = False


@dataclass
class SlopReport:
    """Aggregated scan result."""

    findings: list[SlopFinding] = field(default_factory=list)
    files_scanned: int = 0
    files_skipped: int = 0

    def active(self, tier: SlopTier | None = None) -> list[SlopFinding]:
        """Unwaived findings, optionally filtered to one tier."""
        return [
            f
            for f in self.findings
            if not f.waived and (tier is None or f.tier is tier)
        ]

    @property
    def floor_violations(self) -> list[SlopFinding]:
        return self.active(SlopTier.FLOOR)

    @property
    def passes_floor(self) -> bool:
        return not self.floor_violations

    def counts_by_tier(self) -> dict[str, int]:
        counts = {tier.value: 0 for tier in SlopTier}
        for finding in self.active():
            counts[finding.tier.value] += 1
        return counts
