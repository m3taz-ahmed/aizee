#!/usr/bin/env python3
"""The rounds state machine — faithful port of 100x ``lib/rounds.mjs``.

The judge looks, the builder fixes, the judge looks again. The code and
how it behaves come first, then the UI and UX, and the last round is
always the "would you ship this" test over everything. Rounds live in the
project under ``.task/review/`` so they travel with the work:

- ``brief.md`` / ``findings.md`` / ``triage.md`` — the open round
- ``rounds.json`` — closed round entries + the current round marker
- ``round-<slot>/`` — archived copies of each closed round

Editing a closed round's findings is detected: the hash recorded at close
is compared with what is on disk now.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_logger = logging.getLogger(__name__)

LENSES = {
    "code": "the code and how it behaves",
    "product": "the UI and UX",
    "ship": "whether it is ready to ship",
}
GRIND_STALL = 3
GRIND_LIMIT = 15

READY_RE = re.compile(r"ready to (?:ship|sell)\W{0,6}(yes|no)\b", re.IGNORECASE)
VERDICT_RE = re.compile(r"^#{1,6}[ \t]*verdict\b.*$", re.IGNORECASE | re.MULTILINE)


def hash_of(text: str) -> str:
    """The hash names a findings file for equality across runs — not a signature."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def head_commit(root: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, timeout=10,
        )
        return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def lens_for(slot: int, total: int) -> str:
    """With one or two rounds planned every round judges everything; the
    second checks the fixes of the first (and is skipped when clean)."""
    if slot >= total or total <= 2:
        return "ship"
    return "code" if slot <= -(-(total - 1) // 2) else "product"


def parse_ready(findings_text: str) -> bool | None:
    """The judge's own answer to "is it ready to ship".

    The answer is the line in the Verdict section at the end — a finding
    quoting "Ready to ship: yes" from the page under judgement is not the
    judge's answer, so the first match in the file does not count. A file
    with no Verdict heading answers with its last match. A judge that
    wrote no answer has not said the product is ready.
    """
    text = str(findings_text or "")
    verdicts = list(VERDICT_RE.finditer(text))
    verdict = verdicts[-1] if verdicts else None
    scope = text[verdict.start():] if verdict else text
    answers = list(READY_RE.finditer(scope))
    hit = answers[0] if verdict and answers else (answers[-1] if answers else None)
    return hit.group(1).lower() == "yes" if hit else None


def converged(entry: dict[str, Any]) -> bool:
    """A round with no blocker, no major, and no "not ready" has nothing
    left for the next round of the same kind. The ship test is clean only
    when the judge said yes."""
    serious = entry.get("severities", {}).get("blocker", 0) + entry.get("severities", {}).get("major", 0)
    if serious or entry.get("ready") is False:
        return False
    return entry.get("lens") != "ship" or entry.get("ready") is True


def next_slot(entries: list[dict[str, Any]], total: int) -> int | None:
    """The next round to hold; a round of the same kind as a clean one is
    skipped, so a clean code round moves on to the UI."""
    last = entries[-1] if entries else None
    slot = (last["slot"] if last else 0) + 1
    while last and slot <= total and lens_for(slot, total) == last["lens"] and converged(last):
        slot += 1
    return slot if slot <= total else None


def _worry(entry: dict[str, Any]) -> tuple[int, int]:
    serious = entry.get("severities", {}).get("blocker", 0) + entry.get("severities", {}).get("major", 0)
    return serious, entry.get("counts", {}).get("flags", 0)


def grind_verdict(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Judging past the usual rounds ends three ways: the green light
    itself, three ship tests in a row that beat nothing, or the limit."""
    if not entries:
        return {"state": "go-on"}
    last = entries[-1]
    if last.get("lens") == "ship" and converged(last):
        return {"state": "green", "round": last["slot"]}
    tests = [entry for entry in entries if entry.get("lens") == "ship"]
    if tests:
        best = min(range(len(tests)), key=lambda i: _worry(tests[i]))
        since = len(tests) - 1 - best
        if since >= GRIND_STALL:
            serious, flags = _worry(tests[best])
            return {"state": "stalled", "best": tests[best]["slot"], "serious": serious, "flags": flags, "since": since}
    if len(entries) >= GRIND_LIMIT:
        return {"state": "limit", "rounds": len(entries)}
    return {"state": "go-on"}


class ReviewRounds:
    """Owns the ``.task/review/`` round state for one project."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = Path(project_root)

    # -- paths ------------------------------------------------------------

    @property
    def review_dir(self) -> Path:
        return self.project_root / ".task" / "review"

    @property
    def brief_file(self) -> Path:
        return self.review_dir / "brief.md"

    @property
    def findings_file(self) -> Path:
        return self.review_dir / "findings.md"

    @property
    def triage_file(self) -> Path:
        return self.review_dir / "triage.md"

    @property
    def rounds_file(self) -> Path:
        return self.review_dir / "rounds.json"

    def round_dir(self, slot: int) -> Path:
        return self.review_dir / f"round-{slot}"

    # -- state --------------------------------------------------------------

    def read_state(self) -> dict[str, Any]:
        try:
            state = json.loads(self.rounds_file.read_text(encoding="utf-8"))
            return {"entries": state.get("entries") or [], "current": state.get("current")}
        except (OSError, json.JSONDecodeError):
            return {"entries": [], "current": None}

    def write_state(self, state: dict[str, Any]) -> None:
        self.review_dir.mkdir(parents=True, exist_ok=True)
        self.rounds_file.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    def _read(self, file: Path) -> str:
        try:
            return file.read_text(encoding="utf-8")
        except OSError:
            return ""

    def status(self, total: int) -> dict[str, Any]:
        """Where the review stands: open round, next round, or done.

        Closing a round clears ``current`` and the next brief sets it, so
        findings.md with no round started since the last close is that
        round's own file, whatever was written into it afterwards.
        """
        state = self.read_state()
        findings = self._read(self.findings_file)
        entries = state["entries"]
        last = entries[-1] if entries else None
        closed_round = bool(findings) and last is not None and (
            last.get("findings_hash") == hash_of(findings) or state["current"] is None
        )
        in_progress = bool(findings) and not closed_round
        following = next_slot(entries, total)
        slot = state["current"]["slot"] if in_progress and state["current"] else (following or total)
        if in_progress and not state["current"]:
            slot = following or total
        return {
            "total": total, "entries": entries, "last": last,
            "in_progress": in_progress, "next": following,
            "slot": slot if (in_progress or following is not None) else None,
            "lens": lens_for(slot, total) if (in_progress or following is not None) else None,
            "done": not in_progress and following is None,
            "findings": findings,
        }

    def start_round(self, total: int) -> dict[str, Any]:
        """Called when the brief is written. A round still open keeps its
        findings; a closed one is archived, so it is cleared."""
        st = self.status(total)
        if st["in_progress"]:
            state = self.read_state()
            if not state["current"] or state["current"].get("slot") != st["slot"]:
                state["current"] = {"slot": st["slot"], "lens": st["lens"], "total": total, "head": head_commit(self.project_root)}
                self.write_state(state)
            return {"slot": st["slot"], "lens": st["lens"], "fresh": False, "held": len(st["entries"])}
        if st["next"] is None:
            return {"done": True, "held": len(st["entries"])}
        for file in (self.findings_file, self.triage_file):
            file.unlink(missing_ok=True)
        state = self.read_state()
        state["current"] = {"slot": st["next"], "lens": lens_for(st["next"], total), "total": total, "head": head_commit(self.project_root)}
        self.write_state(state)
        return {"slot": st["next"], "lens": state["current"]["lens"], "fresh": True, "held": len(st["entries"])}

    def write_brief(self, text: str) -> None:
        self.review_dir.mkdir(parents=True, exist_ok=True)
        self.brief_file.write_text(text, encoding="utf-8")

    def write_findings(self, text: str) -> None:
        self.review_dir.mkdir(parents=True, exist_ok=True)
        self.findings_file.write_text(text, encoding="utf-8")

    def write_triage(self, text: str) -> None:
        self.review_dir.mkdir(parents=True, exist_ok=True)
        self.triage_file.write_text(text, encoding="utf-8")

    def pending_entry(self, total: int, triage: dict[str, Any]) -> dict[str, Any] | None:
        """What closing the round now would record, without writing anything."""
        st = self.status(total)
        summary = triage.get("summary")
        if not st["in_progress"] or triage.get("errors") or not summary:
            return None
        briefed = None
        if self.brief_file.exists():
            briefed = datetime.fromtimestamp(self.brief_file.stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
        return {
            "slot": st["slot"], "lens": lens_for(st["slot"], total),
            "briefed_at": briefed,
            "brief_head": (self.read_state()["current"] or {}).get("head"),
            "closed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "findings_hash": hash_of(st["findings"]),
            "ready": parse_ready(st["findings"]),
            "counts": {k: summary.get(k, 0) for k in ("flags", "accepted", "rejected", "deferred")},
            "severities": summary.get("by_severity", {}),
        }

    def close_round(self, total: int, triage: dict[str, Any]) -> dict[str, Any] | None:
        """Close the round whose triage passes and archive its files, so
        the next round starts clean and the judge can read this one."""
        entry = self.pending_entry(total, triage)
        if entry is None:
            return None
        target = self.round_dir(entry["slot"])
        target.mkdir(parents=True, exist_ok=True)
        for source, name in ((self.brief_file, "brief.md"), (self.findings_file, "findings.md"), (self.triage_file, "triage.md")):
            if source.exists():
                target.joinpath(name).write_bytes(source.read_bytes())
        state = self.read_state()
        state["entries"].append(entry)
        state["current"] = None
        self.write_state(state)
        return entry

    def edited_after_close(self) -> list[int]:
        """Rounds whose findings.md was written to after the round closed.

        The hash in rounds.json is the file as the round closed with. The
        archived copy is checked for every round, and the open copy for the
        last one while no brief has started another.
        """
        state = self.read_state()
        entries, current = state["entries"], state["current"]
        edited: list[int] = []
        for index, entry in enumerate(entries):
            if not entry.get("findings_hash"):
                continue
            copies: list[str] = []
            archived = self.round_dir(entry["slot"]) / "findings.md"
            if archived.exists():
                copies.append(self._read(archived))
            open_text = self._read(self.findings_file) if index == len(entries) - 1 and not current else ""
            if open_text:
                copies.append(open_text)
            if any(hash_of(text) != entry["findings_hash"] for text in copies):
                edited.append(entry["slot"])
        return sorted(set(edited))

    def summary(self, total: int) -> dict[str, Any] | None:
        """The accounting of the whole review, for the final receipt."""
        entries = self.read_state()["entries"]
        if not entries:
            return None
        last = entries[-1]

        def total_of(key: str) -> int:
            return sum(entry.get("counts", {}).get(key, 0) for entry in entries)

        whole = total <= 2 and last.get("lens") == "ship" and converged(last)
        return {
            "held": len(entries),
            "planned": last["slot"] if whole else max(total, last["slot"]),
            "lenses": [LENSES[entry["lens"]] for entry in entries],
            "last_ready": last.get("ready"),
            "counts": {key: total_of(key) for key in ("flags", "accepted", "rejected", "deferred")},
            "severities": {
                sev: sum(entry.get("severities", {}).get(sev, 0) for entry in entries)
                for sev in ("blocker", "major", "minor", "nit")
            },
        }
