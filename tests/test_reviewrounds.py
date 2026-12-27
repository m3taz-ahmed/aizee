#!/usr/bin/env python3
"""Tests for the independent judge rounds machinery."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from runtime.reviewrounds import (
    ReviewRounds,
    check_triage,
    converged,
    lens_for,
    parse_findings,
    parse_ready,
    parse_triage,
)
from runtime.reviewrounds.findings import severity_counts
from runtime.reviewrounds.rounds import grind_verdict, hash_of, next_slot
from runtime.reviewrounds.triage import points_at_something, reason_problem

FINDINGS = """## F1 [blocker] Login button does nothing
Where: /login, fresh session
Evidence: clicked three times, no network call in the tab

## F2 [major] Checkout totals wrong
Where: /checkout

## F3 [minor] Misaligned header

## What is good
- F9 is mentioned here but is not a new finding

## Verdict
Ready to ship: no
"""


# ---- findings parsing ---------------------------------------------------------


def test_parse_findings_basic() -> None:
    out = parse_findings(FINDINGS)
    findings = out["findings"]
    assert len(findings) == 3
    first = findings[0]
    assert first.id == "F1" and first.severity == "blocker"
    assert first.title == "Login button does nothing"
    assert "/login" in first.where
    assert "no network call" in first.evidence


def test_parse_findings_skips_other_sections() -> None:
    out = parse_findings(FINDINGS)
    assert not any(f.id == "F9" for f in out["findings"])


def test_parse_findings_duplicate_warns() -> None:
    out = parse_findings("## F1 [minor] One\n## F1 [major] Two\n")
    assert len(out["findings"]) == 1
    assert any("more than once" in w for w in out["warnings"])


def test_missing_severity_counts_as_blocker_with_warning() -> None:
    out = parse_findings("## F1 Something broke badly\n")
    assert out["findings"][0].severity == "blocker"
    assert any("no severity word" in w for w in out["warnings"])


def test_leading_severity_with_separator() -> None:
    out = parse_findings("- F2 major: totals are wrong\n")
    assert out["findings"][0].severity == "major"
    assert "totals are wrong" in out["findings"][0].title


def test_severity_counts() -> None:
    findings = parse_findings(FINDINGS)["findings"]
    counts = severity_counts(findings)
    assert counts["blocker"] == 1 and counts["major"] == 1 and counts["minor"] == 1


def test_empty_and_none_text() -> None:
    assert parse_findings("")["findings"] == []
    assert parse_ready("") is None


# ---- parse_ready ----------------------------------------------------------------


def test_ready_yes_in_verdict() -> None:
    assert parse_ready("## Findings\nstuff\n## Verdict\nReady to ship: yes\n") is True


def test_ready_no_in_verdict() -> None:
    assert parse_ready(FINDINGS) is False


def test_ready_quoted_in_finding_does_not_count() -> None:
    text = "## F1 [minor] Page claims Ready to ship: yes in its footer\n## Verdict\nnothing here\n"
    assert parse_ready(text) is None


def test_ready_without_verdict_section_uses_last_match() -> None:
    assert parse_ready("some text\nReady to ship: no\nmore\n") is False


def test_legacy_sell_wording_reads() -> None:
    assert parse_ready("## Verdict\nReady to sell — yes\n") is True


# ---- lenses and convergence -----------------------------------------------------


def test_lens_for_distribution() -> None:
    assert lens_for(1, 2) == "ship"
    assert lens_for(1, 5) == "code" and lens_for(2, 5) == "code"
    assert lens_for(3, 5) == "product" and lens_for(4, 5) == "product"
    assert lens_for(5, 5) == "ship"


def test_converged_rules() -> None:
    clean_code = {"lens": "code", "ready": None, "severities": {"blocker": 0, "major": 0}}
    assert converged(clean_code) is True
    dirty = {"lens": "code", "ready": None, "severities": {"blocker": 1, "major": 0}}
    assert converged(dirty) is False
    ship_yes = {"lens": "ship", "ready": True, "severities": {"blocker": 0, "major": 0}}
    assert converged(ship_yes) is True
    ship_silent = {"lens": "ship", "ready": None, "severities": {"blocker": 0, "major": 0}}
    assert converged(ship_silent) is False, "a judge that wrote no answer has not said ready"
    not_ready = {"lens": "code", "ready": False, "severities": {"blocker": 0, "major": 0}}
    assert converged(not_ready) is False


def test_next_slot_skips_clean_lens() -> None:
    clean = [{"slot": 1, "lens": "code", "ready": None, "severities": {"blocker": 0, "major": 0}, "counts": {"flags": 0}}]
    assert next_slot(clean, 4) == 3, "a clean code round moves on to the product lens"
    dirty = [{"slot": 1, "lens": "code", "ready": None, "severities": {"blocker": 1, "major": 0}, "counts": {"flags": 1}}]
    assert next_slot(dirty, 4) == 2
    assert next_slot([], 4) == 1
    done = [{"slot": 4, "lens": "ship", "ready": True, "severities": {"blocker": 0, "major": 0}, "counts": {"flags": 0}}]
    assert next_slot(done, 4) is None


# ---- triage -----------------------------------------------------------------------


def test_parse_triage_decisions() -> None:
    out = parse_triage("F1 accept. fixed in a1b2c3d\nF2 reject. hidden on purpose, see docs/x.md\nF3 defer. needs a backend first\n")
    entries = out["entries"]
    assert entries["F1"].decision == "accept"
    assert entries["F2"].decision == "reject"
    assert entries["F3"].decision == "defer"
    assert out["errors"] == []


def test_parse_triage_duplicate_is_error() -> None:
    out = parse_triage("F1 accept. fixed in a1b2c3d\nF1 reject. no wait\n")
    assert any("twice" in e for e in out["errors"])


def test_reason_problem_rules() -> None:
    assert reason_problem("accept", "short") is not None
    assert reason_problem("accept", "fixed in commit a1b2c3d yesterday") is None
    assert reason_problem("reject", "this is intentional design forever") is not None, "reject needs something checkable"
    assert reason_problem("reject", "intentional, documented in docs/spec.md") is None
    assert reason_problem("defer", "needs a backend first") is None, "defer reasons need no checkable pointer"
    assert points_at_something("`pytest -x`") is True
    assert points_at_something("plain words only here") is False


def test_check_triage_missing_decision() -> None:
    out = check_triage(FINDINGS, "F1 accept. fixed in a1b2c3d\n")
    assert any("F2 has no decision" in e for e in out["errors"])
    assert any("F3 has no decision" in e for e in out["errors"])


def test_check_triage_blocker_cannot_defer() -> None:
    triage = "F1 defer. needs a backend first\nF2 accept. fixed in a1b2c3d\nF3 defer. cosmetic fix later\n"
    out = check_triage(FINDINGS, triage)
    assert any("blocker and cannot be deferred" in e for e in out["errors"])


def test_check_triage_clean_pass() -> None:
    triage = "F1 accept. fixed in a1b2c3d\nF2 accept. fixed in b2c3d4e\nF3 defer. cosmetic, issue 42\n"
    out = check_triage(FINDINGS, triage)
    assert out["errors"] == []
    summary = out["summary"]
    assert summary["flags"] == 3 and summary["accepted"] == 2 and summary["deferred"] == 1


def test_check_triage_no_findings_text() -> None:
    out = check_triage("## Findings\nNo findings.\n\n## Verdict\nReady to ship: yes\n", "")
    assert out["errors"] == []
    assert out["summary"]["flags"] == 0


def test_check_triage_text_without_findings_is_error() -> None:
    out = check_triage("the judge wrote a poem instead\n", "")
    assert any("what did the judge see" in e for e in out["errors"])


def test_check_triage_orphan_entry_warns() -> None:
    triage = "F1 accept. fixed in a1b2c3d\nF2 accept. fixed in a1b2c3d\nF3 defer. cosmetic, issue 42\nF7 accept. ghost finding fixed in a1b2c3d\n"
    out = check_triage(FINDINGS, triage)
    assert any("F7" in w and "not a finding" in w for w in out["warnings"])


# ---- rounds state machine ----------------------------------------------------------


@pytest.fixture()
def rounds(tmp_path: Path) -> ReviewRounds:
    return ReviewRounds(tmp_path)


def drive_round(rr: ReviewRounds, findings: str, triage: str, total: int = 2) -> dict | None:
    rr.start_round(total)
    rr.write_brief("judge this build")
    rr.write_findings(findings)
    rr.write_triage(triage)
    result = check_triage(findings, triage)
    return rr.close_round(total, result)


def test_round_lifecycle(rounds: ReviewRounds) -> None:
    started = rounds.start_round(2)
    assert started["fresh"] is True and started["slot"] == 1
    rounds.write_brief("brief")
    rounds.write_findings("## Verdict\nReady to ship: yes\n\nNo findings.\n")
    rounds.write_triage("")
    result = check_triage("No findings.\n", "")
    entry = rounds.close_round(2, result)
    assert entry is not None and entry["slot"] == 1
    assert entry["ready"] is True
    state = rounds.read_state()
    assert state["current"] is None and len(state["entries"]) == 1
    assert (rounds.round_dir(1) / "findings.md").exists()


def test_close_refused_with_bad_triage(rounds: ReviewRounds) -> None:
    rounds.start_round(2)
    rounds.write_findings(FINDINGS)
    rounds.write_triage("F1 accept. fixed in a1b2c3d\n")
    result = check_triage(FINDINGS, "F1 accept. fixed in a1b2c3d\n")
    assert result["errors"]
    assert rounds.close_round(2, result) is None


def test_edited_after_close_detected(rounds: ReviewRounds) -> None:
    drive_round(rounds, "No findings.\n\n## Verdict\nReady to ship: yes\n", "")
    assert rounds.edited_after_close() == []
    archived = rounds.round_dir(1) / "findings.md"
    archived.write_text(archived.read_text(encoding="utf-8") + "\nsneaky addition\n", encoding="utf-8")
    assert rounds.edited_after_close() == [1]


def test_edited_open_copy_detected(rounds: ReviewRounds) -> None:
    drive_round(rounds, "No findings.\n\n## Verdict\nReady to ship: yes\n", "")
    rounds.write_findings("No findings.\n\n## Verdict\nReady to ship: yes\n\ntampered\n")
    assert rounds.edited_after_close() == [1]


def test_done_after_all_rounds(rounds: ReviewRounds) -> None:
    drive_round(rounds, "No findings.\n\n## Verdict\nReady to ship: yes\n", "", total=1)
    st = rounds.status(1)
    assert st["done"] is True
    started = rounds.start_round(1)
    assert started.get("done") is True


def test_pending_entry_none_without_progress(rounds: ReviewRounds) -> None:
    assert rounds.pending_entry(2, {"errors": [], "summary": {"flags": 0}}) is None


def test_summary_accounting(rounds: ReviewRounds) -> None:
    drive_round(rounds, FINDINGS, "F1 accept. fixed in a1b2c3d\nF2 accept. fixed in b2c3d4e\nF3 defer. cosmetic, issue 42\n")
    summary = rounds.summary(2)
    assert summary is not None
    assert summary["counts"]["flags"] == 3 and summary["counts"]["accepted"] == 2
    assert summary["severities"]["blocker"] == 1
    assert summary["last_ready"] is False


def test_summary_none_without_rounds(rounds: ReviewRounds) -> None:
    assert rounds.summary(2) is None


def test_in_progress_round_resumes(rounds: ReviewRounds) -> None:
    rounds.start_round(2)
    rounds.write_brief("brief")
    rounds.write_findings("## F1 [minor] something\n")
    again = rounds.start_round(2)
    assert again["fresh"] is False, "an open round keeps its findings"


def test_grind_verdict_states() -> None:
    assert grind_verdict([])["state"] == "go-on"
    green = [{"slot": 1, "lens": "ship", "ready": True, "severities": {"blocker": 0, "major": 0}, "counts": {"flags": 0}}]
    assert grind_verdict(green)["state"] == "green"
    stalled = [
        {"slot": i, "lens": "ship", "ready": False, "severities": {"blocker": 1, "major": 0}, "counts": {"flags": 2}}
        for i in range(1, 5)
    ]
    verdict = grind_verdict(stalled)
    assert verdict["state"] == "stalled" and verdict["since"] >= 3
    limit = [{"slot": i, "lens": "code", "ready": None, "severities": {"blocker": 0, "major": 0}, "counts": {"flags": 0}} for i in range(1, 16)]
    assert grind_verdict(limit)["state"] == "limit"


def test_hash_of_stable() -> None:
    assert hash_of("abc") == hash_of("abc")
    assert hash_of("abc") != hash_of("abd")


def test_state_corruption_tolerated(rounds: ReviewRounds) -> None:
    rounds.review_dir.mkdir(parents=True, exist_ok=True)
    rounds.rounds_file.write_text("{not json", encoding="utf-8")
    assert rounds.read_state() == {"entries": [], "current": None}


# ---------------------------------------------------------------------------
# coverage: parser edge branches, grind states, tamper detection paths
# ---------------------------------------------------------------------------


class TestFindingsParserEdges:
    def test_same_level_heading_ends_skipped_section(self) -> None:
        text = "## F1 [minor] real finding\n\n## Verdict\nReady to ship: no\n\n## F2 [major] after the verdict\n"
        out = parse_findings(text)
        ids = [f.id for f in out["findings"]]
        assert ids == ["F1", "F2"]

    def test_empty_detail_line_waits_for_continuation(self) -> None:
        text = "## F1 [major] broken thing\nWhere:\nthe login page, fresh session\nEvidence: clicked\n"
        out = parse_findings(text)
        finding = out["findings"][0]
        assert finding.where == "the login page, fresh session"

    def test_duplicate_detail_field_is_ignored(self) -> None:
        text = "## F1 [major] broken thing\nWhere: first place\nWhere: second place\n"
        out = parse_findings(text)
        assert out["findings"][0].where == "first place"

    def test_continuation_after_fix_line_does_not_fill(self) -> None:
        text = "## F1 [major] broken thing\nWhere:\nFix: repair it\n"
        out = parse_findings(text)
        assert out["findings"][0].where == ""


class TestGrindVerdictStates:
    def test_stall_not_reached_goes_on(self) -> None:
        entries = [
            {"slot": i, "lens": "ship", "severities": {"blocker": 1, "major": 0}, "counts": {"flags": 2}}
            for i in range(1, 4)
        ]
        assert grind_verdict(entries)["state"] == "go-on"

    def test_limit_without_ship_tests(self) -> None:
        entries = [
            {"slot": i, "lens": "code", "severities": {"blocker": 0, "major": 0}, "counts": {"flags": 1}}
            for i in range(1, 16)
        ]
        assert grind_verdict(entries)["state"] == "limit"


class TestHeadCommitFailure:
    def test_oserror_returns_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import subprocess as sp

        from runtime.reviewrounds import rounds as rounds_mod

        def boom(*a: object, **k: object) -> None:
            raise OSError("no git binary")

        monkeypatch.setattr(sp, "run", boom)
        assert rounds_mod.head_commit(Path.cwd()) is None


class TestRoundMachineEdges:
    def test_status_in_progress_without_current(self, rounds: ReviewRounds) -> None:
        """A findings file with no matching closed round and no current state
        is a round in progress whose slot falls back to the next one."""
        rounds.review_dir.mkdir(parents=True, exist_ok=True)
        rounds.findings_file.write_text("## F1 [minor] x\n", encoding="utf-8")
        st = rounds.status(3)
        assert st["in_progress"] is True
        assert st["slot"] == 1

    def test_start_round_rewrites_missing_current(self, rounds: ReviewRounds) -> None:
        rounds.review_dir.mkdir(parents=True, exist_ok=True)
        rounds.findings_file.write_text("## F1 [minor] x\n", encoding="utf-8")
        result = rounds.start_round(3)
        assert result["fresh"] is False
        assert rounds.read_state()["current"] is not None

    def test_pending_entry_without_brief(self, rounds: ReviewRounds) -> None:
        rounds.review_dir.mkdir(parents=True, exist_ok=True)
        rounds.findings_file.write_text(FINDINGS, encoding="utf-8")
        rounds.triage_file.write_text(_good_triage(), encoding="utf-8")
        rounds.start_round(3)
        triage = check_triage(FINDINGS, _good_triage())
        entry = rounds.pending_entry(3, triage)
        assert entry is not None
        assert entry["briefed_at"] is None

    def test_close_round_archives_present_files(self, rounds: ReviewRounds) -> None:
        rounds.review_dir.mkdir(parents=True, exist_ok=True)
        rounds.brief_file.write_text("the brief", encoding="utf-8")
        rounds.findings_file.write_text(FINDINGS, encoding="utf-8")
        rounds.triage_file.write_text(_good_triage(), encoding="utf-8")
        rounds.start_round(3)
        triage = check_triage(FINDINGS, _good_triage())
        entry = rounds.close_round(3, triage)
        assert entry is not None
        archived = rounds.round_dir(entry["slot"])
        assert (archived / "brief.md").exists()
        assert (archived / "findings.md").exists()
        assert (archived / "triage.md").exists()

    def test_edited_after_close_detects_tampering(self, rounds: ReviewRounds) -> None:
        rounds.review_dir.mkdir(parents=True, exist_ok=True)
        rounds.findings_file.write_text(FINDINGS, encoding="utf-8")
        rounds.triage_file.write_text(_good_triage(), encoding="utf-8")
        rounds.start_round(3)
        triage = check_triage(FINDINGS, _good_triage())
        entry = rounds.close_round(3, triage)
        assert entry is not None
        assert rounds.edited_after_close() == []
        # tamper with the archived copy — the hash no longer matches
        archived = rounds.round_dir(entry["slot"]) / "findings.md"
        archived.write_text("## F1 [nit] edited after the fact\n", encoding="utf-8")
        assert rounds.edited_after_close() == [entry["slot"]]

    def test_edited_after_close_open_copy_checked_for_last_round(self, rounds: ReviewRounds) -> None:
        rounds.review_dir.mkdir(parents=True, exist_ok=True)
        rounds.findings_file.write_text(FINDINGS, encoding="utf-8")
        rounds.triage_file.write_text(_good_triage(), encoding="utf-8")
        rounds.start_round(3)
        triage = check_triage(FINDINGS, _good_triage())
        entry = rounds.close_round(3, triage)
        assert entry is not None
        # the open findings.md still holds the closed round's text — editing it is detected
        rounds.findings_file.write_text("tampered open copy\n", encoding="utf-8")
        assert rounds.edited_after_close() == [entry["slot"]]

    def test_entries_without_hash_are_skipped(self, rounds: ReviewRounds) -> None:
        rounds.review_dir.mkdir(parents=True, exist_ok=True)
        rounds.write_state({"entries": [{"slot": 1, "lens": "code"}], "current": None})
        assert rounds.edited_after_close() == []

    def test_missing_archive_and_empty_open_copy(self, rounds: ReviewRounds) -> None:
        """A round whose archived findings.md was deleted, with no open copy,
        has nothing to compare — no tampering can be claimed either way."""
        rounds.review_dir.mkdir(parents=True, exist_ok=True)
        rounds.findings_file.write_text(FINDINGS, encoding="utf-8")
        rounds.triage_file.write_text(_good_triage(), encoding="utf-8")
        rounds.start_round(3)
        triage = check_triage(FINDINGS, _good_triage())
        entry = rounds.close_round(3, triage)
        assert entry is not None
        (rounds.round_dir(entry["slot"]) / "findings.md").unlink()
        rounds.findings_file.unlink(missing_ok=True)
        assert rounds.edited_after_close() == []


class TestTriageReasonProblems:
    def test_vague_reason_is_an_error(self) -> None:
        triage_text = (
            "F1 accept. fixed it\n"
            "F2 reject. not a bug — the totals include the shipping fee, see checkout.py line 42\n"
            "F3 defer. cosmetic only, deferred to the polish round numbered 9\n"
        )
        result = check_triage(FINDINGS, triage_text)
        assert any("F1" in e and "accept" in e for e in result["errors"])


def _good_triage() -> str:
    return (
        "F1 accept. fixed in a1b2c3d, the button now wires the handler\n"
        "F2 reject. not a bug — the totals include the shipping fee, see checkout.py line 42\n"
        "F3 defer. cosmetic only, deferred to the polish round numbered 9\n"
    )
