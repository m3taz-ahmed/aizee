#!/usr/bin/env python3
"""VerifyLedger — owns the ``verify/`` property ledger for a project.

Lifecycle of a row: ``add`` → ``run`` (green or broken) → ``sync`` (someone
read the change) — with ``amend``/``retire``/``waive`` for drift that is
never silent. A green run alone does not prove the model still describes
new code: only sync says someone read the change, and only a red run says
the check can fail at all.
"""

from __future__ import annotations

import logging
import re
import subprocess
from pathlib import Path
from typing import Any

from runtime.verifyledger.models import (
    CODE_RE,
    SKIP_DIRS,
    TEST_FILE_RE,
    LedgerRow,
    RowState,
    split_covers,
    validate_row,
)
from runtime.verifyledger.store import (
    append_history,
    hash_covers,
    output_shows_failure,
    read_ledger,
    red_proof,
    stamp,
    walk,
    write_ledger,
)

_logger = logging.getLogger(__name__)

RUN_TIMEOUT_S = 600
FAIL_RE = re.compile(r"^FAIL\s+\S", re.MULTILINE)
BOUNDED_RE = re.compile(r"^BOUNDED\b", re.MULTILINE)


def head_short(root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root, capture_output=True, text=True, timeout=10,
        )
        return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else "no-commit"
    except (OSError, subprocess.TimeoutExpired):
        return "no-commit"


def verdict_of(row: LedgerRow, status: int, timed_out: bool, seconds: float, output: str) -> dict[str, Any]:
    """What a run of a row's command means — shared by run and mutate.

    A check passes when it exits 0 and prints no FAIL line, and an
    exhaustive claim is not met by a check that says it was bounded.
    """
    ok = status == 0 and not timed_out
    note = "exit 0" if ok else (f"timed out after {round(seconds)} s" if timed_out else f"exit {status}")
    if ok and row.level == "exhaustive" and BOUNDED_RE.search(output):
        ok = False
        note = "the ledger says exhaustive but the checker reported BOUNDED — raise its limits, or change the level to bounded"
    if ok and output_shows_failure(output):
        ok = False
        note = "exit 0 but the output shows a failure"
    return {"ok": ok, "note": note}


class VerifyLedger:
    """Add, run, and audit property rows for one project."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = Path(project_root)

    # -- rows --------------------------------------------------------------

    def rows(self) -> list[LedgerRow]:
        return read_ledger(self.project_root)

    def row(self, row_id: str) -> LedgerRow | None:
        return next((r for r in self.rows() if r.id == row_id), None)

    def add(self, fields: dict[str, str]) -> dict[str, Any]:
        rows = self.rows()
        row = LedgerRow(
            id=fields.get("id", ""), kind=fields.get("kind", ""),
            property=fields.get("property", "").strip(),
            covers=",".join(split_covers(fields.get("covers", ""))),
            command=fields.get("command", "").strip(), level=fields.get("level", ""),
            red=f"verify/red/{fields.get('id', '')}.txt", status="unchecked",
        )
        errors = validate_row(row, {r.id for r in rows}, lambda e: (self.project_root / e).exists())
        if errors:
            return {"errors": errors}
        row.covers_hash = str(hash_covers(self.project_root, row.covers_list())["hash"])
        rows.append(row)
        write_ledger(self.project_root, rows)
        append_history(self.project_root, row.id, "add", head_short(self.project_root), row.covers_hash, row.property, "unchecked")
        return {"errors": [], "row": row}

    def amend(self, row_id: str, changes: dict[str, str], evidence: str) -> dict[str, Any]:
        if len(evidence.strip()) < 12:
            return {"errors": ["--evidence must cite why the promise changed on purpose: a commit, a test, a doc line"]}
        rows = self.rows()
        row = next((r for r in rows if r.id == row_id), None)
        if row is None:
            return {"errors": [f"no such property: {row_id}"]}
        before = {"property": row.property, "covers": row.covers, "command": row.command, "level": row.level}
        for key, value in changes.items():
            if value is not None and hasattr(row, key):
                setattr(row, key, value)
        row.covers = ",".join(split_covers(row.covers))
        errors = list(validate_row(row, set(), lambda en: (self.project_root / en).exists()))
        if errors:
            return {"errors": errors}
        row.covers_hash = str(hash_covers(self.project_root, row.covers_list())["hash"])
        row.status = "unchecked"
        write_ledger(self.project_root, rows)
        append_history(self.project_root, row.id, "amend", head_short(self.project_root), row.covers_hash, "was " + str(before) + " evidence: " + evidence.strip(), "unchecked")
        return {"errors": []}

    def retire(self, row_id: str, why: str) -> dict[str, Any]:
        if len(why.strip()) < 12:
            return {"errors": ["--why must say why this property no longer applies"]}
        rows = self.rows()
        keep = [r for r in rows if r.id != row_id]
        if len(keep) == len(rows):
            return {"errors": [f"no such property: {row_id}"]}
        write_ledger(self.project_root, keep)
        append_history(self.project_root, row_id, "retire", head_short(self.project_root), "", why.strip(), "retired")
        return {"errors": []}

    def waive(self, paths: list[str], why: str) -> dict[str, Any]:
        if len(why.strip()) < 12:
            return {"errors": ["--why must say, in a sentence, why no property can be written for this code"]}
        rows = self.rows()
        added: list[str] = []
        for entry in paths:
            if not (self.project_root / entry).exists():
                return {"errors": [f"no such path: {entry}"]}
            row_id, n = "waived-" + re.sub(r"[^a-z0-9]+", "-", entry.lower()).strip("-"), 2
            while any(r.id == row_id for r in rows):
                row_id, n = re.sub(r"-\d+$", "", row_id) + f"-{n}", n + 1
            rows.append(LedgerRow(
                id=row_id, kind="waived", property=why.strip(), covers=entry,
                covers_hash=str(hash_covers(self.project_root, [entry])["hash"]),
                status="waived", checked_at=stamp(),
                commit=head_short(self.project_root),
            ))
            append_history(self.project_root, row_id, "waive", head_short(self.project_root), "", why.strip(), "waived")
            added.append(row_id)
        write_ledger(self.project_root, rows)
        return {"errors": [], "added": added}

    # -- running ------------------------------------------------------------

    def run(self, row_id: str, timeout_s: int = RUN_TIMEOUT_S) -> dict[str, Any]:
        """Run one row's check, record the outcome — never the sync hash."""
        rows = self.rows()
        row = next((r for r in rows if r.id == row_id), None)
        if row is None:
            return {"errors": [f"no such property: {row_id}"]}
        result = self.run_command(row.command, timeout_s)
        verdict = verdict_of(row, result["exit"], result["timed_out"], timeout_s, result["output"])
        row.status = "holds" if verdict["ok"] else "broken"
        row.checked_at = stamp()
        row.commit = head_short(self.project_root)
        row.ran_hash = str(hash_covers(self.project_root, row.covers_list())["hash"])
        write_ledger(self.project_root, rows)
        append_history(self.project_root, row.id, "run", row.commit, row.ran_hash, verdict["note"], row.status)
        return {"errors": [], "ok": verdict["ok"], "note": verdict["note"], "output": result["output"]}

    def run_command(self, command: str, timeout_s: int, cwd: Path | None = None) -> dict[str, Any]:
        """The command is the shell's, so it works with the shell of the machine."""
        try:
            # guard-waive:shell-true ledger property commands are owner-authored shell strings by design — same trust level as the Makefile
            proc = subprocess.run(
                command, shell=True, cwd=cwd or self.project_root,
                capture_output=True, text=True, timeout=timeout_s, errors="replace",
            )
            return {"exit": proc.returncode, "timed_out": False, "output": (proc.stdout or "") + (proc.stderr or "")}
        except subprocess.TimeoutExpired as exc:
            out = exc.stdout or ""
            if isinstance(out, bytes):
                out = out.decode("utf-8", "replace")
            return {"exit": -1, "timed_out": True, "output": out}
        except OSError as exc:
            return {"exit": 127, "timed_out": False, "output": f"spawn error: {exc}"}

    def sync(self, row_id: str, note: str) -> dict[str, Any]:
        """Move the sync forward — proof that someone read the change."""
        if len(note.strip()) < 12:
            return {"errors": ["--note must say what you read and why the property still describes the code"]}
        rows = self.rows()
        row = next((r for r in rows if r.id == row_id), None)
        if row is None:
            return {"errors": [f"no such property: {row_id}"]}
        if row.kind == "waived":
            return {"errors": ["a waiver has nothing to sync"]}
        if row.status != "holds":
            return {"errors": [f"the last run of {row.id} is {row.status} — run it and get green before moving the sync forward"]}
        now = hash_covers(self.project_root, row.covers_list())
        if now["missing"]:
            return {"errors": ["covered path is gone: " + ", ".join(now["missing"]) + " — amend the covers first"]}
        if row.ran_hash != now["hash"]:
            return {"errors": [f"the covered code changed after the last green run of {row.id} — run it again on the code as it is now, then sync"]}
        row.covers_hash = str(now["hash"])
        write_ledger(self.project_root, rows)
        append_history(self.project_root, row.id, "sync", head_short(self.project_root), str(now["hash"]), note.strip(), "holds")
        return {"errors": []}

    # -- honesty states -------------------------------------------------------

    def state_of(self, row: LedgerRow) -> dict[str, Any]:
        """The honest state of one row — everything but holds needs work."""
        if row.kind == "waived":
            return {"state": RowState.WAIVED.value, "why": row.property}
        now = hash_covers(self.project_root, row.covers_list())
        if row.status == "broken":
            return {"state": RowState.BROKEN.value, "why": f"the last run failed at {row.commit}"}
        if now["missing"]:
            return {"state": RowState.STALE.value, "why": "covered path is gone: " + ", ".join(now["missing"])}
        if str(now["hash"]) != row.covers_hash:
            return {"state": RowState.STALE.value, "why": "the covered code changed after the last sync — read what changed, run the check, then sync"}
        if row.status != "holds":
            return {"state": RowState.UNCHECKED.value, "why": "never run"}
        red = red_proof(self.project_root, row.id, row.red, row.command)
        if not red["ok"]:
            return {"state": RowState.UNPROVEN.value, "why": red["why"]}
        return {"state": RowState.HOLDS.value, "why": "", "by": red.get("by", "")}

    def audit(self) -> dict[str, Any]:
        """Every row with its state — the report a finish gate can consume."""
        states = []
        for row in self.rows():
            info = self.state_of(row)
            states.append({"id": row.id, "kind": row.kind, **info})
        counts: dict[str, int] = {}
        for item in states:
            counts[item["state"]] = counts.get(item["state"], 0) + 1
        return {"rows": states, "counts": counts}

    # -- gate report -----------------------------------------------------------

    def waived_code(self) -> list[str]:
        """Files under a waiver — the reader of a report should know them."""
        rows = [r for r in self.rows() if r.kind == "waived"]
        files: list[str] = []
        for row in rows:
            for entry in row.covers_list():
                if (self.project_root / entry).is_dir():
                    walk(self.project_root, entry, files)
                else:
                    files.append(entry)
        return sorted(set(files))

    def check_ledger(self, required: str | bool = False) -> dict[str, Any]:
        """What a finish gate asks of the ledger.

        *required* is ``"properties"`` when the must-not-break kind is the
        properties themselves, ``"any"`` when a property or a waiver is
        needed, or False when the owner switched property checks off.
        Failing runs typed by hand count — most rows of most projects rest
        on one — but they are named, because nothing can tell them from a
        real one.
        """
        errors: list[str] = []
        warnings: list[str] = []
        rows = self.rows()
        proper = [r for r in rows if r.kind != "waived"]
        if required == "properties" and not proper:
            errors.append("the must-not-break kind is properties, but the ledger holds no property")
        elif required and not rows:
            errors.append(
                "the ledger is empty — every run records the properties of code that has logic "
                "(aizee verify add), or a waiver with its reason for code with none"
            )
        by_hand: list[str] = []
        for row in proper:
            info = self.state_of(row)
            if info["state"] != RowState.HOLDS.value:
                hint = f"fix it with `aizee verify run {row.id}`"
                if info["state"] == RowState.STALE.value:
                    hint += f" and then `aizee verify sync {row.id} --note \"<what you read>\"`"
                errors.append(f"property {row.id} is {info['state']}. {info['why']}. {hint}")
            elif info.get("by") == "hand":
                by_hand.append(row.id)
        if by_hand:
            warnings.append(
                f"{len(by_hand)} propert{'y holds' if len(by_hand) == 1 else 'ies hold'} on a failing run typed by hand, "
                "which nothing can tell from a real one: " + ", ".join(by_hand[:6])
                + (f" and {len(by_hand) - 6} more" if len(by_hand) > 6 else "")
                + ". `aizee verify mutate <id>` replaces it with a failing run the tool made"
            )
        if rows or required:
            uncovered = self.gaps()["uncovered"]
            if uncovered:
                text = (
                    f"{len(uncovered)} changed code file{'s have' if len(uncovered) != 1 else ' has'} no rule and no waiver: "
                    + ", ".join(uncovered[:6])
                    + (f" and {len(uncovered) - 6} more" if len(uncovered) > 6 else "")
                )
                (errors if required == "properties" else warnings).append(text)
        waived = self.waived_code()
        if waived:
            warnings.append(
                f"{len(waived)} code file{'s are' if len(waived) != 1 else ' is'} waived, so no property was written for them: "
                + ", ".join(waived[:6])
                + (f" and {len(waived) - 6} more" if len(waived) > 6 else "")
                + ". Say so in the report"
            )
        return {"errors": errors, "warnings": warnings, "rows": len(rows)}

    # -- coverage gaps ---------------------------------------------------------

    @staticmethod
    def covering(rows: list[LedgerRow], file: str) -> list[LedgerRow]:
        return [
            row for row in rows
            if any(file == entry or file.startswith(entry + "/") for entry in row.covers_list())
        ]

    def gaps(self) -> dict[str, Any]:
        """Code files no property row and no waiver covers."""
        rows = self.rows()
        all_files: list[str] = []
        for child in sorted(self.project_root.iterdir()):
            if child.name in SKIP_DIRS or child.name.startswith(".") or child.name == "verify":
                continue
            walk(self.project_root, child.name, all_files)
        code = [
            f for f in sorted(set(all_files))
            if CODE_RE.search(f) and not TEST_FILE_RE.search(f) and not f.startswith("verify/")
        ]
        uncovered = [f for f in code if not self.covering(rows, f)]
        return {"files": code, "uncovered": uncovered}
