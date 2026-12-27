#!/usr/bin/env python3
"""Independent judge rounds — review machinery ported from 100x.

The doctrine: the builder never marks its own work. An independent judge
looks, the builder fixes, the judge looks again — through lenses that end
in the "would you ship this" test. Nothing is a finding unless it is
triaged, nothing is converged unless a round came back clean, and editing
a closed round's findings is detected by hash.
"""

from __future__ import annotations

from runtime.reviewrounds.findings import Finding, parse_findings
from runtime.reviewrounds.rounds import (
    LENSES,
    ReviewRounds,
    converged,
    lens_for,
    parse_ready,
)
from runtime.reviewrounds.triage import TriageEntry, check_triage, parse_triage

__all__ = [
    "LENSES",
    "Finding",
    "ReviewRounds",
    "TriageEntry",
    "check_triage",
    "converged",
    "lens_for",
    "parse_findings",
    "parse_ready",
    "parse_triage",
]
