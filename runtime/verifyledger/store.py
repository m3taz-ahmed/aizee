#!/usr/bin/env python3
"""Ledger persistence: TSV rows, append-only history, red-run proofs.

The red-run digest makes an edit to the output visible. It proves nothing
about who ran what — a person can write the lines and the digest too, so
it is not a signature, only tamper evidence. A run typed by hand is still
accepted, because most rows of most projects rest on one — it is named as
``by: hand`` and nothing more is claimed for it.
"""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict

from runtime.verifyledger.models import (
    HISTORY_COLUMNS,
    LEDGER_COLUMNS,
    LEDGER_DIR,
    SKIP_DIRS,
    LedgerRow,
)

_logger = logging.getLogger(__name__)

RED_MAGIC = "# made by aizee verify mutate"
FAIL_RE = re.compile(r"^FAIL\s+\S", re.MULTILINE)

# Output that shows a check failing, across test ecosystems: node-style
# FAIL lines, pytest per-test FAILED lines and summary, the FAILURES
# section header, and unittest's FAILED (failures=N). Green output never
# carries these — pytest prints "N passed" with no count of the failed.
FAILURE_RE = re.compile(
    r"^FAIL\s+\S|^FAILED\b|^FAILED \(|^=+\s+FAILURES\s+=+|^\d+ failed\b|\b\d+ failed,",
    re.MULTILINE,
)


def output_shows_failure(text: str) -> bool:
    """Does runner output visibly show a failing check?"""
    return bool(FAILURE_RE.search(text))


def stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def cell(text: str) -> str:
    """One TSV cell: no tabs, no newlines."""
    return re.sub(r"\s+", " ", str(text or "")).strip()


def ledger_dir(root: Path) -> Path:
    return root / LEDGER_DIR


def ledger_file(root: Path) -> Path:
    return ledger_dir(root) / "ledger.tsv"


def history_file(root: Path) -> Path:
    return ledger_dir(root) / "history.tsv"


def red_file(root: Path, row_id: str) -> Path:
    return ledger_dir(root) / "red" / f"{row_id}.txt"


def read_ledger(root: Path) -> list[LedgerRow]:
    file = ledger_file(root)
    if not file.exists():
        return []
    lines = [line for line in file.read_text(encoding="utf-8").split("\n") if line]
    return [LedgerRow.from_cells(line.split("\t")) for line in lines[1:]]


def write_ledger(root: Path, rows: list[LedgerRow]) -> None:
    ledger_dir(root).mkdir(parents=True, exist_ok=True)
    body = ["\t".join(cell(c) for c in row.to_cells()) for row in rows]
    ledger_file(root).write_text("\t".join(LEDGER_COLUMNS) + "\n" + "\n".join(body) + "\n", encoding="utf-8")


def append_history(root: Path, row_id: str, event: str, commit: str = "", hash_: str = "", note: str = "", result: str = "") -> None:
    ledger_dir(root).mkdir(parents=True, exist_ok=True)
    file = history_file(root)
    fresh = not file.exists() or file.stat().st_size == 0
    line = "\t".join(cell(v) for v in (stamp(), row_id, event, commit, hash_, note, result))
    with file.open("a", encoding="utf-8") as f:
        if fresh:
            f.write("\t".join(HISTORY_COLUMNS) + "\n")
        f.write(line + "\n")


def read_history(root: Path) -> list[dict[str, str]]:
    file = history_file(root)
    if not file.exists():
        return []
    lines = [line for line in file.read_text(encoding="utf-8").split("\n") if line]
    return [
        dict(zip(HISTORY_COLUMNS, line.split("\t"), strict=False))
        for line in lines[1:]
    ]


def walk(root: Path, entry: str, out: list[str]) -> bool:
    """Files under entry as project-relative posix paths.

    Links are not followed: a loop would walk the same folder again, and a
    link out of the project is not this project's code.
    """
    full = root / entry
    if full.is_symlink():
        return full.exists()
    if full.is_file():
        out.append(entry)
        return True
    if not full.is_dir():
        return False
    for child in sorted(full.iterdir(), key=lambda p: p.name):
        if child.name in SKIP_DIRS or child.name.startswith("."):
            continue
        walk(root, entry + "/" + child.name, out)
    return True


class CoversHash(TypedDict):
    hash: str
    files: int
    missing: list[str]


def hash_covers(root: Path, covers: list[str]) -> CoversHash:
    """A hash of what the property covers: every file's path and bytes.

    Any edit to covered code changes it. Missing entries are named, so a
    deleted file moves the state exactly like an edited one.
    """
    files: list[str] = []
    missing: list[str] = []
    for entry in covers:
        if not walk(root, entry, files):
            missing.append(entry)
    digest = hashlib.sha256()
    for file in sorted(set(files)):
        digest.update(file.encode("utf-8") + b"\0")
        try:
            digest.update((root / file).read_bytes())
        except OSError:
            digest.update(b"unreadable")
        digest.update(b"\0")
    return CoversHash(hash=digest.hexdigest()[:16], files=len(files), missing=missing)


def body_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def write_red_run(command: str, defect: str, exit_code: str, body: str) -> str:
    """The red-run file format: header lines, then the failing output."""
    flat = body.replace("\r\n", "\n")

    def one(text: str) -> str:
        return re.sub(r"\s+", " ", str(text)).strip()

    header = [
        RED_MAGIC,
        "# command: " + one(command),
        "# defect: " + one(defect),
        "# exit: " + one(exit_code),
        "# digest: " + body_digest(flat),
    ]
    return "\n".join(header) + "\n" + flat


def read_red_run(raw: str) -> dict[str, object]:
    """Parse a red-run file; handwritten ones are named ``by: hand``."""
    text = raw.replace("\r\n", "\n")
    lines = text.split("\n")
    if not lines or lines[0] != RED_MAGIC:
        return {"by": "hand", "body": text}
    fields: dict[str, str] = {}
    for index, name in enumerate(("command", "defect", "exit", "digest"), start=1):
        prefix = f"# {name}: "
        if index >= len(lines) or not lines[index].startswith(prefix):
            return {"by": "tool", "broken": "its header is cut short", "body": ""}
        fields[name] = lines[index][len(prefix):]
    body = "\n".join(lines[5:])
    return {
        "by": "tool",
        **fields,
        "body": body,
        "intact": body_digest(body) == fields["digest"],
    }


def red_proof(root: Path, row_id: str, named: str, command: str) -> dict[str, object]:
    """Does a failing run on file show this row's check failing?"""
    if named and not Path(named).is_absolute() and ".." not in named.split("/"):
        file = root / named
    else:
        file = red_file(root, row_id)
    if not file.exists():
        return {
            "ok": False,
            "why": f"no failing run in {file.relative_to(root) if file.is_relative_to(root) else file}. "
            f"Run `aizee verify mutate {row_id}` to plant defects and keep the first one the check catches, "
            "or seed one defect in a throwaway copy of the covered code, run the check, and save the failing output there",
        }
    made = read_red_run(file.read_text(encoding="utf-8"))
    if made["by"] == "tool":
        again = f"Run `aizee verify mutate {row_id}` again"
        if made.get("broken"):
            return {"ok": False, "why": f"{file.name} says the tool made it, and {made['broken']}. {again}"}
        if command and made.get("command") != re.sub(r"\s+", " ", command).strip():
            return {"ok": False, "why": f"{file.name} was made for another command ({made.get('command')}), so it does not show this check failing. {again}"}
        if not made.get("intact"):
            return {"ok": False, "why": f"{file.name} was changed after the tool wrote it, so its digest does not match. {again}"}
        if not output_shows_failure(str(made["body"])):
            return {"ok": False, "why": f"{file.name} has no failure line, so it does not show the check failing"}
        return {"ok": True, "by": "tool"}
    if not output_shows_failure(str(made["body"])):
        return {"ok": False, "why": f"{file.name} has no failure line, so it does not show the check failing"}
    return {"ok": True, "by": "hand"}
