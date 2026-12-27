#!/usr/bin/env python3
"""Parsing the judge's findings — faithful port of 100x ``parseFindings``.

Findings are F-numbered lines with a severity word. Sections named
"earlier findings", "what is good" or "verdict" are skipped: the lines
there start with F-numbers too but are not new findings. A finding with
no severity counts as a blocker, and the judge is told so. Where/Evidence
lines belong to the finding they follow.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

SEVERITIES = ("blocker", "major", "minor", "nit")
DASHES = "–—"  # noqa: RUF001 — typographic dashes are the point of the class
BRACKET_SEVERITY = re.compile(r"[\[(]\s*(blocker|major|minor|nit)\s*[\])]", re.IGNORECASE)
LEADING_SEVERITY = re.compile(
    rf"^[\s:.|*{DASHES}-]*(blocker|major|minor|nit)\b\s*(?:[:.|{DASHES}-]|$)", re.IGNORECASE
)
FINDING_LINE = re.compile(r"^(?:#{1,4}\s+|\s*[-*]\s+)\**\b(F\d+)\b\**(.*)$")
OTHER_SECTION = re.compile(r"^#{1,4}\s+(?:earlier findings|what is good|verdict)\b", re.IGNORECASE)
DETAIL_LINE = re.compile(r"^\s*(?:[-*]\s+)?\**(Where|Evidence)\**\s*:(.*)$", re.IGNORECASE)
FIX_LINE = re.compile(r"^\s*(?:[-*]\s+)?\**Fix\**\s*:", re.IGNORECASE)
NO_FINDINGS = re.compile(r"^\W*no findings\b", re.IGNORECASE | re.MULTILINE)
HEADING = re.compile(r"^(#{1,4})\s")


@dataclass
class Finding:
    """One finding the judge wrote."""

    id: str
    severity: str
    title: str
    where: str = ""
    evidence: str = ""
    extras: dict[str, str] = field(default_factory=dict)


def parse_findings(text: str) -> dict[str, object]:
    """Findings and warnings from a findings.md text."""
    findings: list[Finding] = []
    warnings: list[str] = []
    seen: set[str] = set()
    skip_level = 0
    current: Finding | None = None
    waiting: str | None = None
    for line in str(text or "").split("\n"):
        heading = HEADING.match(line)
        if heading:
            if OTHER_SECTION.match(line):
                skip_level = len(heading.group(1))
            elif len(heading.group(1)) <= skip_level:
                skip_level = 0
        if skip_level:
            current = None
            continue
        hit = FINDING_LINE.match(line)
        if not hit:
            if heading:
                current = None
            elif current is not None:
                waiting = _detail_line(current, line, waiting)
            continue
        current, waiting = None, None
        finding_id, rest = hit.group(1), hit.group(2)
        if finding_id in seen:
            warnings.append(f"{finding_id} appears more than once in findings.md, only the first counts")
            continue
        seen.add(finding_id)
        word = BRACKET_SEVERITY.search(rest) or LEADING_SEVERITY.search(rest)
        if not word:
            warnings.append(
                f"{finding_id} has no severity word, so it counts as a blocker. "
                f'The reviewer writes "## {finding_id} [blocker|major|minor|nit] Title"'
            )
        title = (rest.replace(word.group(0), " ") if word else rest)
        title = re.sub(r"[\[\]()*`]", "", title)
        title = re.sub(rf"^[\s:.|{DASHES}-]+", "", title).strip()
        current = Finding(
            id=finding_id,
            severity=word.group(1).lower() if word else "blocker",
            title=title or "(no title)",
        )
        findings.append(current)
    return {"findings": findings, "warnings": warnings}


def _detail_line(current: Finding, line: str, waiting: str | None) -> str | None:
    """Where/Evidence lines and their continuations belong to the finding."""
    detail = DETAIL_LINE.match(line)
    if detail:
        key = detail.group(1).lower()
        said = re.sub(r"^[\s*]+", "", detail.group(2)).strip()
        if not getattr(current, key, None):
            if said:
                setattr(current, key, said)
                return None
            return key
        return None
    if waiting and line.strip() and not FIX_LINE.match(line):
        setattr(current, waiting, line.strip())
    return None


def severity_counts(findings: list[Finding]) -> dict[str, int]:
    counts = dict.fromkeys(SEVERITIES, 0)
    for finding in findings:
        counts[finding.severity] = counts.get(finding.severity, 0) + 1
    return counts
