#!/usr/bin/env python3
"""Tests for the context-reset handoff machine."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from runtime.handoff import HandoffError, HandoffManager, note_problems

GOOD_NOTE = """Stage: building the checkout
Next: wire the payment webhook
Open risks: stripe keys not yet in keyring

## What changed
Built the checkout flow end to end, three commits landed.

## First action
Run `python -m pytest tests/test_checkout.py -x` and see it green.

## Read first
src/checkout.py — the state machine is the heart of it.

## Tried and failed
Stripe test mode rejects the sandbox card in this region.

## Evidence
pytest output in the proofs folder, commit a1b2c3d.
"""

STATE_MD = """Stage: building the checkout
Next: wire the payment webhook
Open risks: stripe keys not yet in keyring
"""


def git_available() -> bool:
    try:
        return subprocess.run(["git", "--version"], capture_output=True, timeout=5).returncode == 0
    except OSError:
        return False


def init_repo(root: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "--allow-empty", "-qm", "init"], cwd=root, check=True, capture_output=True)


needs_git = pytest.mark.skipif(not git_available(), reason="git not available")


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    (tmp_path / ".task").mkdir()
    (tmp_path / ".task" / "STATE.md").write_text(STATE_MD, encoding="utf-8")
    return tmp_path


# ---- note validation ----------------------------------------------------------


def test_good_note_passes(project: Path) -> None:
    state = {"stage": "building the checkout", "next": "wire the payment webhook", "risks": "stripe keys not yet in keyring"}
    assert note_problems(GOOD_NOTE, state) == []


def test_missing_sections_flagged() -> None:
    state = {"stage": "s", "next": "n", "risks": "r"}
    problems = note_problems("Stage: s\nNext: n\nOpen risks: r\n", state)
    assert len(problems) == len(("What changed", "First action", "Read first", "Tried and failed", "Evidence"))


def test_template_placeholders_flagged() -> None:
    note = GOOD_NOTE.replace("Built the checkout flow end to end, three commits landed.", "<what changed, in one paragraph>")
    state = {"stage": "building the checkout", "next": "wire the payment webhook", "risks": "stripe keys not yet in keyring"}
    assert any("placeholder" in p for p in note_problems(note, state))


def test_first_action_needs_backtick_command() -> None:
    note = GOOD_NOTE.replace("Run `python -m pytest tests/test_checkout.py -x` and see it green.", "Run the tests and see them green.")
    state = {"stage": "building the checkout", "next": "wire the payment webhook", "risks": "stripe keys not yet in keyring"}
    assert any("backticks" in p for p in note_problems(note, state))


def test_state_disagreement_flagged() -> None:
    note = GOOD_NOTE.replace("Next: wire the payment webhook", "Next: something else entirely")
    state = {"stage": "building the checkout", "next": "wire the payment webhook", "risks": "stripe keys not yet in keyring"}
    assert any("disagrees with STATE.md" in p for p in note_problems(note, state))


def test_missing_state_file_flagged() -> None:
    assert any("nothing to agree with" in p for p in note_problems(GOOD_NOTE, None))


def test_empty_section_flagged() -> None:
    note = GOOD_NOTE.replace("Built the checkout flow end to end, three commits landed.\n", "")
    state = {"stage": "building the checkout", "next": "wire the payment webhook", "risks": "stripe keys not yet in keyring"}
    assert any("empty" in p for p in note_problems(note, state))


# ---- manager mechanics ----------------------------------------------------------


def test_request_and_cancel(project: Path) -> None:
    mgr = HandoffManager(project)
    mgr.request("finish the tests first")
    req = mgr.read_request()
    assert req is not None and req["note"] == "finish the tests first"
    assert mgr.cancel_request() is True
    assert mgr.read_request() is None


def test_damaged_request_still_a_request(project: Path) -> None:
    mgr = HandoffManager(project)
    mgr.request_file.write_text("{broken json", encoding="utf-8")
    req = mgr.read_request()
    assert req is not None and req.get("damaged") is True


def test_read_pending_none_and_damaged(project: Path) -> None:
    mgr = HandoffManager(project)
    assert mgr.read_pending()["state"] == "none"
    mgr.pending_file.write_text("not json at all", encoding="utf-8")
    damaged = mgr.read_pending()
    assert damaged["state"] == "damaged" and damaged["reason"] == "it is not JSON"
    mgr.pending_file.write_text(json.dumps({"id": "bogus"}), encoding="utf-8")
    assert mgr.read_pending()["reason"] == "its id is not a handoff id"
    mgr.pending_file.write_text(json.dumps(["a list"]), encoding="utf-8")
    assert mgr.read_pending()["reason"] == "it is not a record"


def test_check_records_boundary(project: Path) -> None:
    mgr = HandoffManager(project)
    out = mgr.check(used=1000, window=200000)
    assert out["verdict"] == "NO HANDOFF"
    rows = mgr.read_ledger()
    assert len(rows) == 1 and rows[0]["kind"] == "check"


def test_check_triggers_on_token_limit(project: Path) -> None:
    mgr = HandoffManager(project)
    out = mgr.check(used=150000, handoff_at=120000)
    assert out["verdict"] == "HANDOFF"
    assert any("at or above the limit" in r for r in out["reasons"])


def test_check_owner_request_triggers(project: Path) -> None:
    mgr = HandoffManager(project)
    mgr.request()
    out = mgr.check()
    assert out["verdict"] == "HANDOFF"
    assert any("owner asked" in r for r in out["reasons"])


def test_check_unattended_suppression(project: Path) -> None:
    mgr = HandoffManager(project)
    out = mgr.check(used=150000, handoff_at=120000, unattended=True)
    assert out["verdict"] == "NO HANDOFF"
    assert out["suppressed"], "a threshold in an unattended run is logged, not acted on"


def test_check_damaged_pending_refuses(project: Path) -> None:
    mgr = HandoffManager(project)
    mgr.pending_file.write_text("garbage", encoding="utf-8")
    with pytest.raises(HandoffError, match="cannot be trusted"):
        mgr.check()


@needs_git
def test_check_already_pending_refuses(project: Path) -> None:
    init_repo(project)
    mgr = HandoffManager(project)
    mgr.check()
    (project / ".task" / "HANDOFF.md").write_text(GOOD_NOTE, encoding="utf-8")
    mgr.done()
    with pytest.raises(HandoffError, match="already pending"):
        mgr.check()


@needs_git
def test_done_gates_and_resume(project: Path) -> None:
    init_repo(project)
    mgr = HandoffManager(project)
    mgr.check()
    # no note yet — refused
    with pytest.raises(HandoffError, match="HANDOFF.md does not exist"):
        mgr.done()
    (project / ".task" / "HANDOFF.md").write_text(GOOD_NOTE, encoding="utf-8")
    record = mgr.done()
    assert record["id"] and record["stage"] == "building the checkout"
    assert mgr.read_pending()["state"] == "pending"
    # second done refused
    with pytest.raises(HandoffError, match="already pending"):
        mgr.done()
    # resume picks it up
    out = mgr.resume()
    assert out["pending"] is True and out["stale"] is False
    assert out["text"] and "What changed" in out["text"]
    assert "not new orders" in out["trust"]
    assert mgr.read_pending()["state"] == "none"
    assert (mgr.archive_dir / f"{record['id']}.md").exists()


@needs_git
def test_resume_stale_when_head_moves(project: Path) -> None:
    init_repo(project)
    mgr = HandoffManager(project)
    mgr.check()
    (project / ".task" / "HANDOFF.md").write_text(GOOD_NOTE, encoding="utf-8")
    record = mgr.done()
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "--allow-empty", "-qm", "move head"], cwd=project, check=True, capture_output=True)
    out = mgr.resume()
    assert out["stale"] is True
    assert (mgr.archive_dir / f"{record['id']}.stale.md").exists()


@needs_git
def test_resume_refused_with_watchdog(project: Path) -> None:
    init_repo(project)
    mgr = HandoffManager(project)
    mgr.check()
    (project / ".task" / "HANDOFF.md").write_text(GOOD_NOTE, encoding="utf-8")
    mgr.done()
    mgr.watchdog_file.write_text("{}", encoding="utf-8")
    with pytest.raises(HandoffError, match="watchdog"):
        mgr.resume()


@needs_git
def test_done_refused_without_boundary_at_head(project: Path) -> None:
    init_repo(project)
    mgr = HandoffManager(project)
    (project / ".task" / "HANDOFF.md").write_text(GOOD_NOTE, encoding="utf-8")
    with pytest.raises(HandoffError, match="No boundary was declared"):
        mgr.done()


@needs_git
def test_done_refused_with_dirty_tree(project: Path) -> None:
    init_repo(project)
    mgr = HandoffManager(project)
    mgr.check()
    (project / ".task" / "HANDOFF.md").write_text(GOOD_NOTE, encoding="utf-8")
    (project / "dirty.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "dirty.py"], cwd=project, check=True, capture_output=True)
    with pytest.raises(HandoffError, match="not clean"):
        mgr.done()


@needs_git
def test_done_refused_without_state_md(tmp_path: Path) -> None:
    init_repo(tmp_path)
    (tmp_path / ".task").mkdir()
    mgr = HandoffManager(tmp_path)
    with pytest.raises(HandoffError, match="nowhere to continue"):
        mgr.done()


# ---------------------------------------------------------------------------
# coverage: damaged records, boundary counting, gate edge paths
# ---------------------------------------------------------------------------


class TestNoteValidationEdges:
    def test_empty_field_in_note_flagged(self) -> None:
        note = GOOD_NOTE.replace("Stage: building the checkout", "Stage:")
        state = {"stage": "building the checkout", "next": "wire the payment webhook", "risks": "stripe keys not yet in keyring"}
        assert any("must be filled in" in p for p in note_problems(note, state))

    def test_note_filled_but_state_empty_flagged(self) -> None:
        state = {"stage": None, "next": "wire the payment webhook", "risks": "stripe keys not yet in keyring"}
        problems = note_problems(GOOD_NOTE, state)
        assert any("nothing to agree with" in p for p in problems)


class TestDamagedRecords:
    def test_pending_commit_not_in_repo(self, project: Path) -> None:
        init_repo(project)
        mgr = HandoffManager(project)
        record = {
            "id": "20261224T120000Z-abcdef1",
            "commit": "0" * 40,  # well-formed but not a commit in this folder
            "stage": "building", "at": "2026-12-24T12:00:00+00:00",
        }
        mgr.pending_file.write_text(json.dumps(record), encoding="utf-8")
        pending = mgr.read_pending()
        assert pending["state"] == "damaged"
        assert "commit" in pending["reason"]

    def test_pending_stage_not_plain(self, project: Path) -> None:
        init_repo(project)
        mgr = HandoffManager(project)
        commit = mgr.head_commit()
        record = {
            "id": "20261224T120000Z-abcdef1",
            "commit": commit,
            "stage": "line one\nline two",  # a stage is one plain line
            "at": "2026-12-24T12:00:00+00:00",
        }
        mgr.pending_file.write_text(json.dumps(record), encoding="utf-8")
        pending = mgr.read_pending()
        assert pending["state"] == "damaged"
        assert "plain line" in pending["reason"]

    def test_damaged_request_file_is_still_a_request(self, project: Path) -> None:
        mgr = HandoffManager(project)
        mgr.request_file.write_text("{not json at all", encoding="utf-8")
        record = mgr.read_request()
        assert record is not None and record.get("damaged") is True

    def test_corrupt_ledger_lines_are_skipped(self, project: Path) -> None:
        init_repo(project)
        mgr = HandoffManager(project)
        mgr.ledger_file.parent.mkdir(parents=True, exist_ok=True)
        mgr.ledger_file.write_text(
            '{"kind": "check", "commit": "abc", "stage": "s"}\n{corrupt\n{"kind": "check", "commit": "def", "stage": "s"}\n',
            encoding="utf-8",
        )
        rows = mgr.read_ledger()
        assert len(rows) == 2

    def test_done_refused_when_pending_damaged(self, project: Path) -> None:
        init_repo(project)
        mgr = HandoffManager(project)
        mgr.pending_file.write_text("{not json", encoding="utf-8")
        with pytest.raises(HandoffError, match="cannot be trusted"):
            mgr.done()

    def test_resume_refused_when_pending_damaged(self, project: Path) -> None:
        init_repo(project)
        mgr = HandoffManager(project)
        mgr.pending_file.write_text("{not json", encoding="utf-8")
        with pytest.raises(HandoffError, match="cannot be trusted"):
            mgr.resume()

    def test_resume_without_pending_is_plain_false(self, project: Path) -> None:
        mgr = HandoffManager(project)
        assert mgr.resume() == {"pending": False}


class TestBoundaryCounting:
    def test_counting_starts_after_last_done_or_resume(self, project: Path) -> None:
        init_repo(project)
        mgr = HandoffManager(project)
        mgr.ledger_file.parent.mkdir(parents=True, exist_ok=True)
        commit = mgr.head_commit()
        rows = [
            {"kind": "check", "commit": commit, "stage": "old"},
            {"kind": "done", "commit": commit, "stage": "old"},
            {"kind": "check", "commit": commit, "stage": "new"},
        ]
        with mgr.ledger_file.open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")
        assert len(mgr.boundary_rows()) == 1  # only the check after the done

    def test_handoff_after_limit_reason(self, project: Path) -> None:
        init_repo(project)
        mgr = HandoffManager(project)
        result = mgr.check(handoff_after=1)
        assert result["handoff"] is True
        assert any("boundaries since the last handoff" in r for r in result["reasons"])


class TestDoneGateEdges:
    def test_done_refused_without_commit(self, tmp_path: Path) -> None:
        """A folder that is not a git repository has no boundary to hand off from."""
        (tmp_path / ".task").mkdir()
        (tmp_path / ".task" / "STATE.md").write_text(STATE_MD, encoding="utf-8")
        (tmp_path / ".task" / "HANDOFF.md").write_text(GOOD_NOTE, encoding="utf-8")
        mgr = HandoffManager(tmp_path)
        with pytest.raises(HandoffError, match="not a git repository"):
            mgr.done()

    def test_done_refused_when_status_unreadable(self, project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        init_repo(project)
        mgr = HandoffManager(project)
        mgr.check()
        (project / ".task" / "HANDOFF.md").write_text(GOOD_NOTE, encoding="utf-8")
        real_git = mgr._git

        def fake_git(args: list[str]) -> object:
            if args and args[0] == "status":
                return None
            return real_git(args)

        monkeypatch.setattr(mgr, "_git", fake_git)
        with pytest.raises(HandoffError, match="status could not be read"):
            mgr.done()

    def test_done_missing_state_lines_flagged(self, project: Path) -> None:
        init_repo(project)
        (project / ".task" / "STATE.md").write_text("Stage: only stage here\n", encoding="utf-8")
        mgr = HandoffManager(project)
        mgr.check()
        note = GOOD_NOTE.replace("Next: wire the payment webhook", "Next:").replace("Open risks: stripe keys not yet in keyring", "Open risks:")
        (project / ".task" / "HANDOFF.md").write_text(note, encoding="utf-8")
        with pytest.raises(HandoffError) as exc:
            mgr.done()
        assert "STATE.md has no" in str(exc.value)

    def test_done_non_plain_stage_flagged(self, project: Path) -> None:
        init_repo(project)
        (project / ".task" / "STATE.md").write_text("Stage: has a `backtick` inside\nNext: n\nOpen risks: r\n", encoding="utf-8")
        mgr = HandoffManager(project)
        mgr.check()
        (project / ".task" / "HANDOFF.md").write_text(GOOD_NOTE, encoding="utf-8")
        with pytest.raises(HandoffError) as exc:
            mgr.done()
        assert "one plain line" in str(exc.value)

    def test_damaged_request_valid_json_wrong_shape(self, project: Path) -> None:
        """A request file holding valid JSON without an 'at' field is damaged,
        not a request the owner wrote."""
        mgr = HandoffManager(project)
        mgr.request_file.write_text('{"unexpected": true}', encoding="utf-8")
        record = mgr.read_request()
        assert record is not None and record.get("damaged") is True

    def test_resume_without_any_note_file(self, project: Path) -> None:
        """A pending record whose note vanished entirely still resumes — the
        missing note is named, nothing is invented."""
        init_repo(project)
        mgr = HandoffManager(project)
        mgr.check()
        (project / ".task" / "HANDOFF.md").write_text(GOOD_NOTE, encoding="utf-8")
        mgr.done()
        mgr.handoff_file.unlink()  # the note is gone before the fresh session reads it
        result = mgr.resume()
        assert result["pending"] is True
        assert result["archive"] is None
        assert not mgr.pending_file.exists()

    def test_done_with_request_cancels_it(self, project: Path) -> None:
        init_repo(project)
        mgr = HandoffManager(project)
        mgr.request()
        mgr.check()
        (project / ".task" / "HANDOFF.md").write_text(GOOD_NOTE, encoding="utf-8")
        record = mgr.done()
        assert record["reason"] == "requested"
        assert not mgr.request_file.exists()

    def test_git_oserror_returns_none(self, project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        import subprocess as sp

        mgr = HandoffManager(project)

        def boom(*a: object, **k: object) -> None:
            raise OSError("git vanished")

        monkeypatch.setattr(sp, "run", boom)
        assert mgr._git(["status"]) is None


class TestResumeEdges:
    def _pending_cycle(self, project: Path) -> HandoffManager:
        init_repo(project)
        mgr = HandoffManager(project)
        mgr.check()
        (project / ".task" / "HANDOFF.md").write_text(GOOD_NOTE, encoding="utf-8")
        mgr.done()
        return mgr

    def test_resume_archives_note_and_clears_pending(self, project: Path) -> None:
        mgr = self._pending_cycle(project)
        result = mgr.resume()
        assert result["pending"] is True
        assert result["archive"] is not None
        assert not mgr.pending_file.exists()
        assert not mgr.handoff_file.exists()  # renamed into the archive

    def test_resume_unreadable_note_is_named_missing(self, project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        mgr = self._pending_cycle(project)

        real_read = Path.read_text

        def sometimes_fail(self: Path, *a: object, **k: object) -> str:
            if self.name == "HANDOFF.md":
                raise OSError("vanished mid-read")
            return real_read(self, *a, **k)

        monkeypatch.setattr(Path, "read_text", sometimes_fail)
        result = mgr.resume()
        assert result["pending"] is True
        assert result["text"] is None
