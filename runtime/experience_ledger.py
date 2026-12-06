"""Evidence-bound experience ledger for governed harness improvement.

Adopted from Harness²'s ``cue``/``lesson``/``evidence`` discipline and its
``NO_ENTRY`` refusal path, adapted to aiZee governance: reusable lessons are
never accepted without concrete evidence references, while ``no_entry``
tombstones preserve honest negative results instead of inventing wisdom.

The ledger is append-only JSONL. It records claims produced by humans or
evaluation loops; it does not call an LLM and does not authorize mutations.
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from runtime.schemas import ValidationError

STATUSES = frozenset({"candidate", "adopted", "rejected", "no_entry"})
CONFIDENCE_LEVELS = frozenset({"low", "medium", "high"})
MIN_EVIDENCE_CHARS = 24
_DOMAIN_RE = re.compile(r"^[a-z0-9][a-z0-9._/-]{0,63}$")


@dataclass(frozen=True)
class ExperienceEntry:
    """One immutable experience/tombstone receipt."""

    id: str
    domain: str
    status: str
    cue: str
    lesson: str
    evidence: str
    confidence: str
    edits: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    reason: str
    run_id: str
    created: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _clean_items(items: Iterable[str], field: str) -> tuple[str, ...]:
    cleaned = tuple(str(item).strip() for item in items if str(item).strip())
    if len(cleaned) != len(tuple(items)):
        raise ValidationError(f"{field} entries must not be empty", context={"field": field})
    return cleaned


def _require(condition: bool, message: str, **context: Any) -> None:
    if not condition:
        raise ValidationError(message, context=context)


def make_entry(
    *,
    domain: str,
    status: str,
    cue: str = "",
    lesson: str = "",
    evidence: str = "",
    confidence: str = "medium",
    edits: Iterable[str] = (),
    evidence_refs: Iterable[str] = (),
    reason: str = "",
    run_id: str = "",
) -> ExperienceEntry:
    """Validated constructor — unsupported lessons cannot enter the ledger."""
    domain = domain.strip().lower()
    status = status.strip().lower()
    confidence = confidence.strip().lower()
    edits_tuple = _clean_items(tuple(edits), "edits")
    refs_tuple = _clean_items(tuple(evidence_refs), "evidence_refs")
    cue = cue.strip()
    lesson = lesson.strip()
    evidence = evidence.strip()
    reason = reason.strip()
    _require(bool(domain), "experience domain must not be empty")
    _require(bool(_DOMAIN_RE.fullmatch(domain)), "invalid experience domain", domain=domain)
    _require(status in STATUSES, "unknown experience status", status=status)
    _require(confidence in CONFIDENCE_LEVELS, "unknown confidence level", confidence=confidence)
    if status == "no_entry":
        _require(bool(reason), "NO_ENTRY requires an explicit reason")
        _require(not lesson, "NO_ENTRY tombstones must not contain a reusable lesson")
    else:
        _require(bool(cue), "experience cue must not be empty")
        _require(bool(lesson), "experience lesson must not be empty")
        _require(
            len(evidence) >= MIN_EVIDENCE_CHARS,
            "experience evidence must describe a concrete execution contrast",
            min_chars=MIN_EVIDENCE_CHARS,
        )
        _require(bool(refs_tuple), "experience lessons require at least one evidence reference")
        _require(not reason, "reason is reserved for NO_ENTRY tombstones")
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return ExperienceEntry(
        id=f"exp-{uuid.uuid4().hex[:12]}",
        domain=domain,
        status=status,
        cue=cue,
        lesson=lesson,
        evidence=evidence,
        confidence=confidence,
        edits=edits_tuple,
        evidence_refs=refs_tuple,
        reason=reason,
        run_id=run_id.strip(),
        created=created,
    )


class ExperienceLedger:
    """Append-only JSONL store of experience receipts."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def append(self, entry: ExperienceEntry) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(entry.to_dict(), ensure_ascii=False) + "\n")

    def entries(self, domain: str = "") -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows: list[dict[str, Any]] = []
        wanted = domain.strip().lower()
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict) and (not wanted or row.get("domain") == wanted):
                rows.append(row)
        return rows

    def export(self, dest: Path, domain: str = "") -> int:
        rows = self.entries(domain)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(render_experience(rows, domain=domain), encoding="utf-8", newline="\n")
        return len(rows)


def render_experience(rows: list[dict[str, Any]], domain: str = "") -> str:
    """Render ledger rows as an ``EXPERIENCE.md``-style review document."""
    title = f"# Experience — {domain}" if domain else "# Experience"
    if not rows:
        return f"{title}\n\nNo recorded entries.\n"
    parts = [title, ""]
    for row in rows:
        status = str(row.get("status", ""))
        if status == "no_entry":
            parts.extend([f"## NO_ENTRY — {row.get('domain', '')}", ""])
            parts.append(f"- reason: {row.get('reason', '')}")
        else:
            parts.extend([f"## {row.get('cue', '')}", ""])
            parts.append(f"- status: {status}")
            parts.append(f"- lesson: {row.get('lesson', '')}")
            parts.append(f"- evidence: {row.get('evidence', '')}")
            parts.append(f"- confidence: {row.get('confidence', '')}")
        refs = row.get("evidence_refs", [])
        if refs:
            parts.append("- evidence_refs:")
            parts.extend(f"  - {ref}" for ref in refs)
        edits = row.get("edits", [])
        if edits:
            parts.append("- edits:")
            parts.extend(f"  - {edit}" for edit in edits)
        if row.get("run_id"):
            parts.append(f"- run_id: {row['run_id']}")
        parts.append("")
    return "\n".join(parts).rstrip() + "\n"
