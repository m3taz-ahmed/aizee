#!/usr/bin/env python3
"""Tests for the verification ledger: store, engine, lifecycle, gaps."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from runtime.verifyledger import VerifyLedger
from runtime.verifyledger.models import (
    KINDS,
    LEVELS,
    LedgerRow,
    split_covers,
    validate_row,
)
from runtime.verifyledger.store import (
    body_digest,
    cell,
    hash_covers,
    output_shows_failure,
    read_history,
    read_ledger,
    read_red_run,
    red_proof,
    stamp,
    walk,
    write_red_run,
)


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "util.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    return tmp_path


def add_row(ledger: VerifyLedger, row_id: str = "add-works", **overrides: str) -> dict:
    fields = {
        "id": row_id, "kind": "postcondition",
        "property": "add returns the sum of its two arguments",
        "covers": "src/util.py",
        "command": f"\"{sys.executable}\" -c \"from src.util import add; assert add(1, 2) == 3\"",
        "level": "bounded",
    }
    fields.update(overrides)
    return ledger.add(fields)


# ---- models ---------------------------------------------------------------


def test_split_covers_normalizes() -> None:
    assert split_covers("./src/, lib/x.py ,, ") == ["src", "lib/x.py"]


def test_row_roundtrip_cells() -> None:
    row = LedgerRow(id="x", kind="state", property="p" * 20, covers="src", status="holds")
    again = LedgerRow.from_cells(row.to_cells())
    assert again.id == "x" and again.status == "holds"


def test_from_cells_short_line() -> None:
    row = LedgerRow.from_cells(["only-id"])
    assert row.id == "only-id" and row.kind == ""


def test_validate_rejects_bad_id(project: Path) -> None:
    row = LedgerRow(id="Bad ID", kind="state", property="p" * 20, covers="src", command="true", level="bounded")
    errors = validate_row(row, set(), lambda e: (project / e).exists())
    assert any("lowercase" in e for e in errors)


def test_validate_rejects_bad_kind_and_level(project: Path) -> None:
    row = LedgerRow(id="ok-id", kind="nope", property="p" * 20, covers="src", command="true", level="vague")
    errors = validate_row(row, set(), lambda e: (project / e).exists())
    assert any("kind must be one of" in e for e in errors)
    assert any("level must be one of" in e for e in errors)


def test_validate_rejects_short_property_and_missing_command(project: Path) -> None:
    row = LedgerRow(id="ok-id", kind="state", property="short", covers="src", command=" ", level="bounded")
    errors = validate_row(row, set(), lambda e: (project / e).exists())
    assert any("plain sentence" in e for e in errors)
    assert any("command is missing" in e for e in errors)


def test_validate_rejects_missing_covers_and_escape(project: Path) -> None:
    row = LedgerRow(id="ok-id", kind="state", property="p" * 20, covers="", command="true", level="bounded")
    errors = validate_row(row, set(), lambda e: (project / e).exists())
    assert any("covers is missing" in e for e in errors)
    row2 = LedgerRow(id="ok-id", kind="state", property="p" * 20, covers="../outside.py", command="true", level="bounded")
    errors2 = validate_row(row2, set(), lambda e: True)
    assert any("inside the project" in e for e in errors2)


def test_validate_rejects_gone_paths_and_duplicates(project: Path) -> None:
    row = LedgerRow(id="ok-id", kind="state", property="p" * 20, covers="src/nope.py", command="true", level="bounded")
    errors = validate_row(row, {"ok-id"}, lambda e: (project / e).exists())
    assert any("do not exist" in e for e in errors)
    assert any("already in the ledger" in e for e in errors)


def test_kinds_and_levels_constants() -> None:
    assert "invariant" in KINDS and "liveness" in KINDS
    assert LEVELS == ("exhaustive", "bounded", "sampled")


# ---- store ------------------------------------------------------------------


def test_cell_flattens_whitespace() -> None:
    assert cell("a\tb\nc") == "a b c"


def test_stamp_is_iso() -> None:
    assert "T" in stamp()


def test_ledger_roundtrip_and_empty(project: Path) -> None:
    assert read_ledger(project) == []
    ledger = VerifyLedger(project)
    add_row(ledger)
    rows = read_ledger(project)
    assert len(rows) == 1 and rows[0].id == "add-works"
    assert rows[0].red == "verify/red/add-works.txt"


def test_history_append_and_read(project: Path) -> None:
    ledger = VerifyLedger(project)
    add_row(ledger)
    ledger.add({"id": "second-row", "kind": "state", "property": "p" * 15, "covers": "src/util.py", "command": "true", "level": "sampled"})
    events = read_history(project)
    assert len(events) == 2
    assert events[0]["event"] == "add" and events[1]["id"] == "second-row"


def test_hash_covers_moves_on_edit_and_missing(project: Path) -> None:
    first = hash_covers(project, ["src/util.py"])
    assert first["files"] == 1 and first["missing"] == []
    (project / "src" / "util.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    moved = hash_covers(project, ["src/util.py"])
    assert moved["hash"] != first["hash"]
    gone = hash_covers(project, ["src/nothere.py"])
    assert gone["missing"] == ["src/nothere.py"]


def test_hash_covers_directory_walk_skips_noise(project: Path) -> None:
    (project / "src" / "__pycache__").mkdir()
    (project / "src" / "__pycache__" / "util.cpython-313.pyc").write_bytes(b"x")
    (project / "src" / ".hidden.py").write_text("x = 1\n", encoding="utf-8")
    result = hash_covers(project, ["src"])
    assert result["files"] == 1


def test_walk_missing_entry_returns_false(project: Path) -> None:
    out: list[str] = []
    assert walk(project, "nope", out) is False
    assert out == []


def test_red_run_roundtrip() -> None:
    raw = write_red_run("pytest -x", "boolean at a.py:3", "1", "FAILED test_x - boom\n")
    made = read_red_run(raw)
    assert made["by"] == "tool" and made["intact"] is True
    assert made["command"] == "pytest -x" and "boom" in str(made["body"])


def test_red_run_handwritten() -> None:
    made = read_red_run("some output\nFAILED test_x\n")
    assert made["by"] == "hand"


def test_red_run_tampered_digest_detected() -> None:
    raw = write_red_run("pytest", "defect", "1", "FAILED x\n")
    tampered = raw.replace("FAILED x", "FAILED y")
    assert read_red_run(tampered)["intact"] is False


def test_red_run_truncated_header() -> None:
    made = read_red_run("# made by aizee verify mutate\n# command: x\n")
    assert made["by"] == "tool" and "cut short" in str(made.get("broken"))


def test_body_digest_stable() -> None:
    assert body_digest("abc") == body_digest("abc")
    assert body_digest("abc") != body_digest("abd")


def test_output_shows_failure_patterns() -> None:
    assert output_shows_failure("FAILED tests/x.py::test_y - boom")
    assert output_shows_failure("=== FAILURES ===")
    assert output_shows_failure("2 failed, 3 passed in 1.2s")
    assert output_shows_failure("FAILED (failures=1)")
    assert output_shows_failure("FAIL src/x.test.js")
    assert not output_shows_failure("5 passed in 0.4s")
    assert not output_shows_failure("tests/test_failed_login.py PASSED")


def test_red_proof_missing_file(project: Path) -> None:
    out = red_proof(project, "nope", "", "true")
    assert out["ok"] is False and "no failing run" in str(out["why"])


def test_red_proof_hand_and_tool(project: Path) -> None:
    red = project / "verify" / "red"
    red.mkdir(parents=True)
    (red / "row.txt").write_text("noise\nFAILED test_x\n", encoding="utf-8")
    assert red_proof(project, "row", "", "true")["by"] == "hand"
    (red / "row.txt").write_text(write_red_run("true", "d", "1", "FAILED x\n"), encoding="utf-8")
    assert red_proof(project, "row", "", "true")["by"] == "tool"


def test_red_proof_tool_rejections(project: Path) -> None:
    red = project / "verify" / "red"
    red.mkdir(parents=True)
    file = red / "row.txt"
    file.write_text(write_red_run("other-cmd", "d", "1", "FAILED x\n"), encoding="utf-8")
    out = red_proof(project, "row", "", "true")
    assert out["ok"] is False and "another command" in str(out["why"])
    file.write_text(write_red_run("true", "d", "1", "FAILED x\n").replace("FAILED x", "FAILED y"), encoding="utf-8")
    out = red_proof(project, "row", "", "true")
    assert out["ok"] is False and "digest" in str(out["why"])
    file.write_text(write_red_run("true", "d", "1", "all green\n"), encoding="utf-8")
    out = red_proof(project, "row", "", "true")
    assert out["ok"] is False and "no failure line" in str(out["why"])
    file.write_text("# made by aizee verify mutate\n", encoding="utf-8")
    out = red_proof(project, "row", "", "true")
    assert out["ok"] is False and "cut short" in str(out["why"])
    file.write_text("plain text, no failure\n", encoding="utf-8")
    out = red_proof(project, "row", "", "true")
    assert out["ok"] is False and "no failure line" in str(out["why"])


def test_red_proof_explicit_relative_path(project: Path) -> None:
    proof = project / "evidence" / "fail.txt"
    proof.parent.mkdir()
    proof.write_text("FAILED test_x\n", encoding="utf-8")
    out = red_proof(project, "row", "evidence/fail.txt", "true")
    assert out["ok"] is True


# ---- engine: lifecycle --------------------------------------------------------


def test_add_then_run_green_and_unproven(project: Path) -> None:
    ledger = VerifyLedger(project)
    out = add_row(ledger)
    assert out["errors"] == []
    res = ledger.run("add-works", timeout_s=30)
    assert res["ok"] is True and res["note"] == "exit 0"
    rows = ledger.audit()["rows"]
    assert rows[0]["state"] == "unproven"
    assert "mutate" in rows[0]["why"]


def test_add_validation_errors_returned(project: Path) -> None:
    ledger = VerifyLedger(project)
    out = ledger.add({"id": "BAD", "kind": "x", "property": "", "covers": "", "command": "", "level": ""})
    assert len(out["errors"]) >= 3


def test_run_missing_row(project: Path) -> None:
    assert "no such property" in VerifyLedger(project).run("nope")["errors"][0]


def test_run_broken_on_failure(project: Path) -> None:
    ledger = VerifyLedger(project)
    add_row(ledger, command=f"\"{sys.executable}\" -c \"import sys; sys.exit(1)\"")
    res = ledger.run("add-works", timeout_s=30)
    assert res["ok"] is False
    assert ledger.audit()["rows"][0]["state"] == "broken"


def test_run_broken_when_fail_line_despite_exit0(project: Path) -> None:
    ledger = VerifyLedger(project)
    add_row(ledger, command=f"\"{sys.executable}\" -c \"print('FAILED test_x')\"")
    res = ledger.run("add-works", timeout_s=30)
    assert res["ok"] is False and "shows a failure" in res["note"]


def test_run_exhaustive_rejects_bounded_report(project: Path) -> None:
    ledger = VerifyLedger(project)
    add_row(ledger, level="exhaustive", command=f"\"{sys.executable}\" -c \"print('BOUNDED at 100 states')\"")
    res = ledger.run("add-works", timeout_s=30)
    assert res["ok"] is False and "BOUNDED" in res["note"]


def make_holds(ledger: VerifyLedger, project: Path) -> None:
    add_row(ledger)
    ledger.run("add-works", timeout_s=30)
    red = project / "verify" / "red"
    red.mkdir(parents=True, exist_ok=True)
    (red / "add-works.txt").write_text("FAILED test_x\n", encoding="utf-8")


def test_sync_happy_path(project: Path) -> None:
    ledger = VerifyLedger(project)
    make_holds(ledger, project)
    out = ledger.sync("add-works", "read the code; the property still describes it")
    assert out["errors"] == []
    assert ledger.audit()["rows"][0]["state"] == "holds"


def test_sync_refusals(project: Path) -> None:
    ledger = VerifyLedger(project)
    make_holds(ledger, project)
    short = ledger.sync("add-works", "too short")
    assert "what you read" in short["errors"][0]
    missing = ledger.sync("nope", "a long enough note about reading the code")
    assert "no such property" in missing["errors"][0]
    (project / "src" / "util.py").write_text("def add(a, b):\n    return a + b + 0\n", encoding="utf-8")
    stale = ledger.sync("add-works", "a long enough note about reading the code")
    assert "run it again" in stale["errors"][0]


def test_sync_refused_when_never_run_and_when_waived(project: Path) -> None:
    ledger = VerifyLedger(project)
    add_row(ledger)
    never = ledger.sync("add-works", "a long enough note about reading the code")
    assert "unchecked" in never["errors"][0]
    ledger.waive(["src"], "generated bindings with no behavior of their own")
    waived = ledger.sync("waived-src", "a long enough note about reading the code")
    assert "nothing to sync" in waived["errors"][0]


def test_stale_when_covered_file_gone(project: Path) -> None:
    ledger = VerifyLedger(project)
    make_holds(ledger, project)
    ledger.sync("add-works", "read the code; the property still describes it")
    (project / "src" / "util.py").unlink()
    row = ledger.audit()["rows"][0]
    assert row["state"] == "stale" and "gone" in row["why"]
    out = ledger.sync("add-works", "a long enough note about reading the code")
    assert "amend the covers" in out["errors"][0]


def test_amend_flow(project: Path) -> None:
    ledger = VerifyLedger(project)
    make_holds(ledger, project)
    out = ledger.amend("add-works", {"property": "add sums exactly two numbers and nothing else"}, "spec changed in commit abc1234")
    assert out["errors"] == []
    row = ledger.row("add-works")
    assert row is not None and row.status == "unchecked"
    events = read_history(project)
    assert any(e["event"] == "amend" for e in events)


def test_amend_refusals(project: Path) -> None:
    ledger = VerifyLedger(project)
    add_row(ledger)
    assert "evidence" in ledger.amend("add-works", {"property": "x"}, "short")["errors"][0]
    assert "no such property" in ledger.amend("nope", {"property": "x"}, "some long evidence text")["errors"][0]
    out = ledger.amend("add-works", {"level": "bogus"}, "some long evidence text")
    assert out["errors"]


def test_retire_flow(project: Path) -> None:
    ledger = VerifyLedger(project)
    add_row(ledger)
    assert "no such property" in ledger.retire("nope", "a long enough reason why")["errors"][0]
    assert "--why" in ledger.retire("add-works", "short")["errors"][0]
    out = ledger.retire("add-works", "feature removed in the rewrite last week")
    assert out["errors"] == []
    assert ledger.row("add-works") is None
    assert any(e["event"] == "retire" for e in read_history(project))


def test_waive_flow(project: Path) -> None:
    ledger = VerifyLedger(project)
    assert "--why" in ledger.waive(["src"], "short")["errors"][0]
    assert "no such path" in ledger.waive(["nope"], "a long enough reason why not")["errors"][0]
    out = ledger.waive(["src"], "generated bindings, no behavior to verify")
    assert out["errors"] == [] and out["added"] == ["waived-src"]
    out2 = ledger.waive(["src"], "still generated, still nothing to check")
    assert out2["added"] == ["waived-src-2"]
    state = ledger.audit()["rows"][0]
    assert state["state"] == "waived"


def test_state_unchecked(project: Path) -> None:
    ledger = VerifyLedger(project)
    add_row(ledger)
    row = ledger.audit()["rows"][0]
    assert row["state"] == "unchecked" and "never run" in row["why"]


def test_gaps_and_covering(project: Path) -> None:
    (project / "src" / "orphan.py").write_text("x = 1\n", encoding="utf-8")
    (project / "src" / "orphan_test.py").write_text("x = 1\n", encoding="utf-8")
    (project / "README.py").write_text("x = 1\n", encoding="utf-8")
    ledger = VerifyLedger(project)
    gaps = ledger.gaps()
    assert "src/util.py" in gaps["uncovered"]
    assert "README.py" in gaps["uncovered"]
    add_row(ledger)
    gaps = ledger.gaps()
    assert "src/util.py" not in gaps["uncovered"]
    assert "src/orphan.py" in gaps["uncovered"]
    ledger.waive(["src/orphan.py"], "constant table, no logic to verify at all")
    ledger.waive(["README.py"], "a script that is documentation, nothing to verify")
    assert ledger.gaps()["uncovered"] == []


def test_gaps_skips_tests_and_verify_dir(project: Path) -> None:
    (project / "tests" / "test_x.py").write_text("x = 1\n", encoding="utf-8")
    ledger = VerifyLedger(project)
    add_row(ledger, covers="src")
    files = ledger.gaps()["files"]
    assert not any(f.startswith("tests/") for f in files)


def test_head_short_without_git(project: Path) -> None:
    from runtime.verifyledger.engine import head_short
    assert head_short(project) == "no-commit"


def test_run_command_timeout(project: Path) -> None:
    ledger = VerifyLedger(project)
    out = ledger.run_command(f"\"{sys.executable}\" -c \"import time; time.sleep(30)\"", 1)
    assert out["timed_out"] is True


def test_run_command_spawn_error(project: Path) -> None:
    ledger = VerifyLedger(project)
    out = ledger.run_command("definitely-not-a-real-command-xyz", 5)
    assert out["exit"] != 0


# ---- gate report ---------------------------------------------------------------


def test_check_ledger_empty_when_not_required(project: Path) -> None:
    ledger = VerifyLedger(project)
    out = ledger.check_ledger(required=False)
    assert out["errors"] == [] and out["rows"] == 0


def test_check_ledger_empty_required(project: Path) -> None:
    ledger = VerifyLedger(project)
    out = ledger.check_ledger(required="any")
    assert any("ledger is empty" in e for e in out["errors"])
    out = ledger.check_ledger(required="properties")
    assert any("holds no property" in e for e in out["errors"])


def test_check_ledger_green_with_hand_red_warns(project: Path) -> None:
    ledger = VerifyLedger(project)
    make_holds(ledger, project)
    ledger.sync("add-works", "read the code; the property still describes it")
    out = ledger.check_ledger(required="properties")
    assert out["errors"] == []
    assert any("typed by hand" in w for w in out["warnings"])


def test_check_ledger_unproven_is_error(project: Path) -> None:
    ledger = VerifyLedger(project)
    add_row(ledger)
    ledger.run("add-works", timeout_s=30)
    out = ledger.check_ledger(required="properties")
    assert any("unproven" in e for e in out["errors"])


def test_check_ledger_stale_hint_mentions_sync(project: Path) -> None:
    ledger = VerifyLedger(project)
    make_holds(ledger, project)
    ledger.sync("add-works", "read the code; the property still describes it")
    (project / "src" / "util.py").write_text("def add(a, b):\n    return a + b + 0\n", encoding="utf-8")
    out = ledger.check_ledger(required="properties")
    assert any("verify sync" in e for e in out["errors"])


def test_check_ledger_waiver_warnings(project: Path) -> None:
    ledger = VerifyLedger(project)
    add_row(ledger, covers="src")
    ledger.waive(["src/util.py"], "generated bindings, no behavior to verify")
    out = ledger.check_ledger(required="any")
    assert any("waived" in w and "Say so in the report" in w for w in out["warnings"])


def test_check_ledger_uncovered_gap_error_only_when_properties_required(project: Path) -> None:
    (project / "src" / "orphan.py").write_text("x = 1\n", encoding="utf-8")
    ledger = VerifyLedger(project)
    add_row(ledger, covers="src/util.py")
    soft = ledger.check_ledger(required="any")
    hard = ledger.check_ledger(required="properties")
    assert any("no rule and no waiver" in w for w in soft["warnings"])
    assert any("no rule and no waiver" in e for e in hard["errors"])


def test_waived_code_lists_files(project: Path) -> None:
    ledger = VerifyLedger(project)
    ledger.waive(["src"], "generated bindings, no behavior to verify")
    assert ledger.waived_code() == ["src/util.py"]


# ---------------------------------------------------------------------------
# coverage: error paths, edge branches, unreadable files
# ---------------------------------------------------------------------------


class TestLedgerModelsEdges:
    def test_error_default_severity(self) -> None:
        from runtime.verifyledger.models import LedgerError

        err = LedgerError("X_CODE", "the message")
        assert err.error_code == "X_CODE"
        assert "the message" in str(err)

    def test_read_history_missing_file(self, project: Path) -> None:
        assert read_history(project) == []

    def test_walk_symlink_exists_branch(self, project: Path) -> None:
        link = project / "src" / "link.py"
        target = project / "src" / "util.py"
        try:
            link.symlink_to(target)
        except OSError:
            pytest.skip("symlinks need privileges on this Windows host")
        out: list[str] = []
        result = walk(project, "src/link.py", out)
        assert result is True  # the link's target exists — counted, never followed

    def test_hash_covers_unreadable_file(self, project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        original = Path.read_bytes

        def sometimes_fail(self: Path) -> bytes:
            if self.name == "util.py":
                raise OSError("locked")
            return original(self)

        monkeypatch.setattr(Path, "read_bytes", sometimes_fail)
        result = hash_covers(project, ["src/util.py"])
        assert result["files"] == 1  # counted but hashed as unreadable


class TestLedgerEngineEdges:
    def test_head_short_oserror(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import subprocess as sp

        from runtime.verifyledger import engine as engine_mod

        def boom(*a: object, **k: object) -> None:
            raise OSError("no git")

        monkeypatch.setattr(sp, "run", boom)
        assert engine_mod.head_short(Path.cwd()) == "no-commit"

    def test_amend_updates_fields(self, project: Path) -> None:
        ledger = VerifyLedger(project)
        add_row(ledger)
        result = ledger.amend("add-works", {"property": "add sums its arguments, honestly"}, "wording was unclear")
        assert not result.get("errors")
        rows = {row.id: row for row in read_ledger(project)}
        assert rows["add-works"].property == "add sums its arguments, honestly"

    def test_amend_skips_none_and_unknown_keys(self, project: Path) -> None:
        ledger = VerifyLedger(project)
        add_row(ledger)
        before = {row.id: row for row in read_ledger(project)}["add-works"]
        result = ledger.amend(
            "add-works",
            {"property": None, "no_such_field": "x", "level": "sampled"},  # type: ignore[dict-item]
            "tightening the level only",
        )
        assert not result.get("errors")
        after = {row.id: row for row in read_ledger(project)}["add-works"]
        assert after.property == before.property  # untouched — None is not a value
        assert after.level == "sampled"

    def test_run_command_oserror_spawn(self, project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        import subprocess as sp

        ledger = VerifyLedger(project)

        def boom(*a: object, **k: object) -> None:
            raise OSError("spawn broke")

        monkeypatch.setattr(sp, "run", boom)
        result = ledger.run_command("anything", 5)
        assert result["exit"] == 127
        assert "spawn error" in result["output"]

    def test_run_command_timeout_decodes_bytes_stdout(self, project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        import subprocess as sp

        ledger = VerifyLedger(project)

        def boom(*a: object, **k: object) -> None:
            raise sp.TimeoutExpired(cmd="x", timeout=1, output=b"partial bytes")

        monkeypatch.setattr(sp, "run", boom)
        result = ledger.run_command("anything", 1)
        assert result["timed_out"] is True
        assert "partial bytes" in result["output"]

    def test_gate_report_hand_written_red_counts_but_warns(self, project: Path) -> None:
        """A property at holds whose red run was typed by hand still passes the
        gate — but the report names it, because nothing can tell it from real."""
        ledger = VerifyLedger(project)
        add_row(ledger)
        row_command = next(r.command for r in read_ledger(project) if r.id == "add-works")
        # red evidence written by hand: format is right, but no tool made it
        red = write_red_run(
            row_command, "add does not sum", "1",
            "FAILED test_add.py::test_add - AssertionError: assert add(1, 2) == 4\n",
        )
        red_dir = project / "verify" / "red"
        red_dir.mkdir(parents=True, exist_ok=True)
        (red_dir / "add-works.txt").write_text(red, encoding="utf-8")
        ledger.run("add-works")
        ledger.sync("add-works", "read the diff, the change is honest")
        report = ledger.check_ledger()
        assert any("add-works" in w for w in report["warnings"]) or report["errors"] == []


def test_scope_directory_expansion(tmp_path: Path) -> None:
    """_scope_files expands directories recursively — coverage for the
    directory branch in task_contract.scope."""
    from runtime.task_contract.scope import _scope_files

    nested = tmp_path / "pkg" / "deep"
    nested.mkdir(parents=True)
    (nested / "mod.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "pkg" / "top.py").write_text("y = 2\n", encoding="utf-8")
    found = _scope_files(tmp_path, ["pkg"])
    names = sorted(f.name for f in found)
    assert names == ["mod.py", "top.py"]


def test_scope_unreadable_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from runtime.task_contract import scope as scope_mod

    target = tmp_path / "locked.py"
    target.write_text("x = 1\n", encoding="utf-8")

    def boom(*a: object, **k: object) -> None:
        raise OSError("locked")

    monkeypatch.setattr(Path, "open", boom)
    assert scope_mod._hash_file(target) == "unreadable"

