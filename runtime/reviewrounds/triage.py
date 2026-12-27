#!/usr/bin/env python3
"""Triage: every finding gets a decision with a checkable reason.

Ported from 100x ``parseTriage``/``checkTriage``. Triage lines look like
``F3 accept. fixed in a1b2c3`` — every decision needs a reason, a reason
has to point at something a reader can check (a commit, a path, a command
in backticks, a number), and a blocker cannot be deferred: deferring the
worst kind of finding is how reviews become theatre.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, cast

from runtime.reviewrounds.findings import NO_FINDINGS, Finding, parse_findings, severity_counts

DASHES = "–—"  # noqa: RUF001 — typographic dashes are the point of the class
TRIAGE_LINE = re.compile(
    rf"^\s*(?:[-*]\s*)?\**\b(F\d+)\b\**\s*[:.{DASHES}-]?\s*\**(accept|accepted|reject|rejected|defer|deferred)\**\b[\s.:{DASHES}-]*(.*)$",
    re.IGNORECASE,
)
DECISION = {
    "accept": "accept", "accepted": "accept",
    "reject": "reject", "rejected": "reject",
    "defer": "defer", "deferred": "defer",
}
# A reason has to point at something a reader can check: a commit hash,
# a path, a command in backticks, or a number.
CHECKABLE = re.compile(r"`[^`]+`|\b[0-9a-f]{7,40}\b|[\w@.-]+/[\w@./-]+|\b[\w-]+\.[a-z][a-z0-9]{0,5}\b|\d", re.IGNORECASE)
REASON_MIN = {"accept": 15, "reject": 25, "defer": 15}


@dataclass
class TriageEntry:
    decision: str
    reason: str


def points_at_something(text: str) -> bool:
    return bool(CHECKABLE.search(text))


def reason_problem(decision: str, reason: str) -> str | None:
    if len(reason) < REASON_MIN[decision]:
        return f"needs a reason of at least {REASON_MIN[decision]} characters. Got \"{reason}\""
    if decision != "defer" and not points_at_something(reason):
        return (
            "needs a reason that points at something checkable, like a commit hash, "
            f"a file path, a command in backticks or a number. Got \"{reason}\""
        )
    return None


def parse_triage(text: str) -> dict[str, object]:
    entries: dict[str, TriageEntry] = {}
    errors: list[str] = []
    for line in str(text or "").split("\n"):
        hit = TRIAGE_LINE.match(line)
        if not hit:
            continue
        finding_id = hit.group(1).upper()
        decision = DECISION[hit.group(2).lower()]
        reason = hit.group(3).strip()
        if finding_id in entries:
            errors.append(f"{finding_id} is triaged twice in triage.md")
        entries[finding_id] = TriageEntry(decision=decision, reason=reason)
    return {"entries": entries, "errors": errors}


def check_triage(findings_text: str, triage_text: str) -> dict[str, Any]:
    """Every finding needs a decision; decisions need checkable reasons.

    Returns errors (blocking), warnings, and the accounting summary a
    round close records.
    """
    parsed = parse_triage(triage_text)
    entries = cast(dict[str, TriageEntry], parsed["entries"])
    errors: list[str] = list(cast(list[str], parsed["errors"]))
    warnings: list[str] = []
    found = parse_findings(findings_text)
    warnings.extend(cast(list[str], found["warnings"]))
    findings = cast(list[Finding], found["findings"])

    if not findings and not NO_FINDINGS.search(findings_text or "") and (findings_text or "").strip():
        errors.append("findings.md holds text but no findings and no \"no findings\" line — what did the judge see?")
    summary: dict[str, Any] = {"flags": len(findings), "accepted": 0, "rejected": 0, "deferred": 0, "by_severity": severity_counts(findings)}
    if not findings:
        return {"errors": errors, "warnings": warnings, "summary": summary}

    for finding in findings:
        entry = entries.get(finding.id)
        if entry is None:
            errors.append(f"{finding.id} has no decision in triage.md")
            continue
        problem = reason_problem(entry.decision, entry.reason)
        if problem:
            errors.append(f"{finding.id} {entry.decision}: {problem}")
        if finding.severity == "blocker" and entry.decision == "defer":
            errors.append(f"{finding.id} is a blocker and cannot be deferred — fix it or reject it with a reason")
        key = {"accept": "accepted", "reject": "rejected", "defer": "deferred"}[entry.decision]
        summary[key] += 1
    for finding_id in entries:
        if not any(f.id == finding_id for f in findings):
            warnings.append(f"{finding_id} is triaged but is not a finding in findings.md")
    return {"errors": errors, "warnings": warnings, "summary": summary}
