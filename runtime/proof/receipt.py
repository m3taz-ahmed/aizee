#!/usr/bin/env python3
"""Receipt markdown — short enough to paste into a pull request or chat.

Ported from 100x ``buildReceipt``. What a command printed is somebody
else's text, so nothing in it may end a table cell or start markup —
cells are escaped and commands are fenced with enough backticks.
"""

from __future__ import annotations

import re
from pathlib import Path

from runtime.proof.models import Proof, ProofKind, ProofTry

_CUT = 160


def _one_line(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def _cut(text: str, size: int = _CUT) -> str:
    text = _one_line(text)
    return text[: size - 3].rstrip() + "..." if len(text) > size else text


def _cell(text: str) -> str:
    return re.sub(r"([\\|<>*_\[\]])", r"\\\1", _one_line(text))


def _code(text: str) -> str:
    flat = _one_line(text).replace("|", "\\|")
    longest = max((len(m.group(0)) for m in re.finditer(r"`+", flat)), default=0)
    fence = "`" * (longest + 1)
    return f"{fence} {flat} {fence}" if len(fence) > 1 else f"`{flat}`"


def _outcome(entry: ProofTry) -> str:
    if entry.inconclusive:
        reason = _cut(entry.inconclusive_reason, 60) if entry.inconclusive_reason else "no reason given"
        return f"inconclusive ({reason})"
    if entry.shot:
        return "seen"
    if entry.timed_out:
        return "never ended"
    if entry.passed:
        return "works"
    if entry.exit == 0:
        return f'the output lacks "{_cut(entry.expect, 40)}"'
    return f"fails, exit {entry.exit}"


def _was(entry: ProofTry | None, full: bool) -> str:
    if entry is None:
        return "not tried"
    if entry.shot:
        return f"[picture]({entry.shot})" if full else "seen in a picture"
    said = f", {_code(_cut(entry.said, 70))}" if entry.said else ""
    return _cell(_outcome(entry)) + said


def build_receipt(proof: Proof, proofs_dir: Path, full: bool = False) -> str:
    """The markdown receipt: Tried/Before/After plus what was not checked."""
    before = proof.latest(before=True)
    after = list(proof.latest(before=False).items())
    used = [(key, entry) for key, entry in after if not entry.check]
    checks = [(key, entry) for key, entry in after if entry.check]
    title = "Fixed" if proof.kind is ProofKind.FIX else "Built"
    lines = [f"**{title}, and here is the proof**", "", f"**Asked:** {_cell(proof.ask)}", ""]
    lines.extend(_table(before, used, full))
    lines.extend(_checks_section(checks))
    lines.extend(_changed_section(proof))
    lines.extend(_review_section(proof))
    lines.extend(_wired_section(proof))
    lines.extend(_failure_path_section(proof))
    unchecked = "; ".join(_cell(g) for g in proof.not_checked) or "nothing — the agent declared everything checked"
    lines.extend([f"**Not checked:** {unchecked}", ""])
    lines.extend(_honesty_lines(used))
    if full:
        lines.extend(_commands_section(used, proofs_dir, proof.id))
    return "\n".join(lines)


def _table(before: dict[str, ProofTry], used: list[tuple[str, ProofTry]], full: bool) -> list[str]:
    any_before = any(key in before for key, _ in used)
    header = ["| Tried | Before | After |", "|---|---|---|"] if any_before else ["| Tried | Result |", "|---|---|"]
    rows = []
    for key, entry in used:
        what = _cell(entry.what) + (" *(wired)*" if entry.wired else "")
        cells = [what]
        if any_before:
            cells.append(_was(before.get(key), full))
        cells.append(_was(entry, full))
        rows.append("| " + " | ".join(cells) + " |")
    return header + rows + [""]


def _checks_section(checks: list[tuple[str, ProofTry]]) -> list[str]:
    if not checks:
        return []
    passed = ", ".join(f"{_code(_cut(entry.run, 120))} passes" for _, entry in checks)
    return [f"**The project's own checks:** {passed}", ""]


def _changed_section(proof: Proof) -> list[str]:
    if proof.changed is None:
        return [
            "**Changed:** not known, because git could not compare the files — "
            "nor can the tool tell whether they changed after the last try",
            "",
        ]
    count = len(proof.changed)
    word = "file" if count == 1 else "files"
    shown = ", ".join(_code(f) for f in proof.changed[:6])
    more = f" and {count - 6} more" if count > 6 else ""
    return [f"**Changed:** {count} {word}, {shown}{more}", ""]


def _review_section(proof: Proof) -> list[str]:
    review = proof.review
    if not review:
        return []
    if review.get("looked"):
        note = _cell(str(review.get("note", "")))
        by = _cell(str(review.get("by", "")))
        who = f" ({by})" if by else ""
        detail = f" — {note}" if note else ""
        return [f"**Second look:** a separate reviewer{who} checked the result{detail}", ""]
    return [f"**Second look:** none, {_cell(str(review.get('why', '')))}", ""]


def _wired_section(proof: Proof) -> list[str]:
    wired = proof.wired
    if not wired:
        return []
    if wired.get("met"):
        tries = wired.get("tries") or []
        detail = f" — recorded as {'try' if len(tries) == 1 else 'tries'} " + ", ".join(
            f"#{n}" for n in tries
        ) if tries else ""
        return [
            "**Wired end-to-end:** yes — the real surface the owner touches was run, "
            "not only tested" + detail,
            "",
        ]
    return [
        f"**Wired end-to-end:** no wire-through, {_cell(str(wired.get('why', '')))}",
        "",
    ]


def _failure_path_section(proof: Proof) -> list[str]:
    failure = proof.failure_path
    if not failure:
        return []
    if failure.get("verified"):
        return [f"**Failure path:** verified — {_cell(str(failure.get('what', '')))}", ""]
    return [f"**Failure path:** none verified, {_cell(str(failure.get('why', '')))}", ""]


def _honesty_lines(used: list[tuple[str, ProofTry]]) -> list[str]:
    pictures = any(entry.shot for _, entry in used)
    line = "aizee ran each command and recorded the result."
    if pictures:
        line += " The pictures were taken by the agent, and aizee checked only that they are new and not blank."
    return [line, ""]


def _commands_section(used: list[tuple[str, ProofTry]], proofs_dir: Path, proof_id: str) -> list[str]:
    commands = [(key, entry) for key, entry in used if entry.run]
    if not commands:
        return []
    lines = ["## The commands", ""]
    for _, entry in commands:
        where = "" if entry.cwd == "." else f", in {_code(entry.cwd)}"
        lines.append(f"- {_cell(entry.what)}{where}")
        lines.append("")
        lines.extend(f"      {line}" for line in entry.run.split("\n"))
        lines.append("")
        output_file = proofs_dir / proof_id / entry.output
        if full_output_note(output_file):
            lines.append(f"      {full_output_note(output_file)}")
            lines.append("")
    return lines


def full_output_note(output_file: Path) -> str:
    if not output_file.exists():
        return ""
    return f"(full output: {output_file.name})"
