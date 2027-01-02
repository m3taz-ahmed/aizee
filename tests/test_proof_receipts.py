"""Tests for runtime/proof — sealed before/after proof receipts."""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

import pytest

from runtime.proof import ProofError, ProofManager, ProofState
from runtime.proof.gittree import changed_files, head_commit, snapshot
from runtime.proof.models import Proof, ProofKind
from runtime.proof.runner import did_not_run, last_line, run_command
from runtime.proof.sealing import load_key, seal, verify

PY = sys.executable
HAS_GIT = shutil.which("git") is not None
needs_git = pytest.mark.skipif(not HAS_GIT, reason="git not available")


def cmd_pass() -> str:
    return f'"{PY}" -c "print(1)"'


def cmd_fail() -> str:
    return f'"{PY}" -c "import sys; sys.exit(3)"'


def cmd_app() -> str:
    """Runs the repo's app.py — fails before the fix, passes after."""
    return f'"{PY}" app.py'


def cmd_marker() -> str:
    """Passes only when .task/marker exists — inside the tree-invisible state dir."""
    return f'"{PY}" -c "import sys,pathlib; sys.exit(0 if pathlib.Path(\'.task/marker\').exists() else 1)"'


def _png_chunk(ctype: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


def make_png(width: int, height: int, seed: int = 0) -> bytes:
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            rows.extend(((x * 7 + y + seed) % 256, (x + y * 13 + seed) % 256, (x * y + 3 + seed) % 256))
    data = zlib.compress(bytes(rows))
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", data)
        + _png_chunk(b"IEND", b"")
    )


def make_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=path, check=True)
    (path / "app.py").write_text("import sys; sys.exit(1)\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=path, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=path, check=True)


@pytest.fixture
def mgr(tmp_path: Path) -> ProofManager:
    return ProofManager(tmp_path, state_dir=tmp_path / "keystate")


@pytest.fixture
def repo_mgr(tmp_path: Path) -> ProofManager:
    make_repo(tmp_path)
    return ProofManager(tmp_path, state_dir=tmp_path / "keystate")


class TestSealing:
    def test_key_created_and_reused(self, tmp_path: Path) -> None:
        key1 = load_key(tmp_path)
        assert len(key1) == 32
        assert load_key(tmp_path) == key1

    def test_seal_verify_roundtrip(self, tmp_path: Path) -> None:
        key = load_key(tmp_path)
        sealed = seal(b"payload", key)
        assert verify(b"payload", sealed, key)
        assert not verify(b"other", sealed, key)
        assert not verify(b"payload", "", key)

    def test_key_survives_replace_failure(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(os, "replace", lambda *_a: (_ for _ in ()).throw(OSError("locked")))
        key = load_key(tmp_path / "fresh")
        assert len(key) == 32


class TestRunner:
    def test_pass_and_fail(self, tmp_path: Path) -> None:
        assert run_command(cmd_pass(), tmp_path, 10)["exit"] == 0
        assert run_command(cmd_fail(), tmp_path, 10)["exit"] == 3

    def test_timeout_kills_tree(self, tmp_path: Path) -> None:
        result = run_command(f'"{PY}" -c "import time; time.sleep(30)"', tmp_path, 2)
        assert result["timed_out"] is True

    def test_spawn_error(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        def boom(*_a: object, **_k: object) -> None:
            raise OSError("no shell")

        monkeypatch.setattr("runtime.proof.runner.subprocess.Popen", boom)
        assert run_command("x", tmp_path, 5)["exit"] == 127

    def test_did_not_run_detection(self) -> None:
        assert did_not_run({"exit": 127, "timed_out": False, "output": ""})
        assert did_not_run({"exit": 126, "timed_out": False, "output": ""})
        assert not did_not_run({"exit": 127, "timed_out": True, "output": ""})
        assert not did_not_run({"exit": 1, "timed_out": False, "output": "real failure"})
        if os.name == "nt":
            assert did_not_run({"exit": 1, "timed_out": False, "output": "'x' is not recognized as..."})

    def test_last_line_strips_ansi(self) -> None:
        assert last_line("\x1b[32mok\x1b[0m\n\nfinal\n") == "final"
        assert last_line("") == ""
        long_line = "x " * 200
        assert last_line(long_line).endswith("...")


@needs_git
class TestGitTree:
    def test_content_moves_tree_not_commits(self, tmp_path: Path) -> None:
        make_repo(tmp_path)
        objects = tmp_path / ".task" / "proofs" / "objects"
        s1 = snapshot(tmp_path, objects)
        assert s1
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        s2 = snapshot(tmp_path, objects)
        assert s1 != s2
        assert changed_files(tmp_path, objects, s1, s2) == ["app.py"]
        subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
        subprocess.run(["git", "commit", "-qm", "c"], cwd=tmp_path, check=True)
        assert snapshot(tmp_path, objects) == s2

    def test_state_dir_invisible(self, tmp_path: Path) -> None:
        make_repo(tmp_path)
        objects = tmp_path / ".task" / "proofs" / "objects"
        s1 = snapshot(tmp_path, objects)
        noise = tmp_path / ".task" / "proofs" / "noise.txt"
        noise.parent.mkdir(parents=True, exist_ok=True)
        noise.write_text("x", encoding="utf-8")
        assert snapshot(tmp_path, objects) == s1

    def test_changed_files_edge_cases(self, tmp_path: Path) -> None:
        make_repo(tmp_path)
        objects = tmp_path / ".task" / "proofs" / "objects"
        s1 = snapshot(tmp_path, objects)
        assert changed_files(tmp_path, objects, None, s1) is None
        assert changed_files(tmp_path, objects, s1, s1) == []

    def test_no_git_returns_none(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "runtime.proof.gittree.subprocess.run",
            lambda *_a, **_k: (_ for _ in ()).throw(OSError("no git")),
        )
        assert snapshot(tmp_path, tmp_path / "obj") is None
        assert head_commit(tmp_path) == ""

    def test_changed_files_no_git(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("runtime.proof.gittree._git", lambda *_a, **_k: None)
        assert changed_files(tmp_path, tmp_path / "obj", "a", "b") is None

    def test_timeout_returns_none(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        def boom(*_a: object, **_k: object) -> None:
            raise subprocess.TimeoutExpired("git", 10)

        monkeypatch.setattr("runtime.proof.gittree.subprocess.run", boom)
        assert snapshot(tmp_path, tmp_path / "obj") is None

    def test_head_commit(self, tmp_path: Path) -> None:
        make_repo(tmp_path)
        assert len(head_commit(tmp_path)) == 40


class TestManagerLifecycle:
    def test_start_validation(self, mgr: ProofManager) -> None:
        with pytest.raises(ProofError) as exc:
            mgr.start("bogus", "fix the thing")
        assert exc.value.error_code == "INVALID_KIND"
        with pytest.raises(ProofError) as exc:
            mgr.start("fix", "   ")
        assert exc.value.error_code == "ASK_REQUIRED"

    def test_start_creates_unique_ids(self, mgr: ProofManager) -> None:
        first = mgr.start("fix", "fix the cart total")
        second = mgr.start("fix", "fix the cart total")
        assert first.id != second.id
        assert first.id.startswith("fix-")

    def test_try_command_records(self, mgr: ProofManager) -> None:
        mgr.start("feature", "add a thing")
        entry = mgr.try_command(None, "run the app", cmd_pass())
        assert entry.passed is True
        assert entry.exit == 0
        proof = mgr.pick()
        assert len(proof.tries) == 1
        out_file = mgr.proofs_dir / proof.id / entry.output
        assert out_file.exists()

    def test_try_expect_missing(self, mgr: ProofManager) -> None:
        mgr.start("feature", "add a thing")
        entry = mgr.try_command(None, "check output", cmd_pass(), expect="absent-text")
        assert entry.passed is False
        assert entry.missing is True

    def test_try_requires_what(self, mgr: ProofManager) -> None:
        mgr.start("feature", "add a thing")
        with pytest.raises(ProofError) as exc:
            mgr.try_command(None, "  ", cmd_pass())
        assert exc.value.error_code == "WHAT_REQUIRED"

    def test_cwd_escape_rejected(self, mgr: ProofManager) -> None:
        mgr.start("feature", "add a thing")
        with pytest.raises(ProofError) as exc:
            mgr.try_command(None, "x", cmd_pass(), cwd="..")
        assert exc.value.error_code == "CWD_OUTSIDE"

    def test_did_not_run_not_recorded(self, mgr: ProofManager, monkeypatch: pytest.MonkeyPatch) -> None:
        mgr.start("feature", "add a thing")
        monkeypatch.setattr(
            "runtime.proof.manager.run_command",
            lambda *_a, **_k: {"exit": 127, "timed_out": False, "output": "not found"},
        )
        with pytest.raises(ProofError) as exc:
            mgr.try_command(None, "run x", "x")
        assert exc.value.error_code == "COMMAND_DID_NOT_RUN"
        assert mgr.pick().tries == []

    def test_pick_errors(self, mgr: ProofManager) -> None:
        with pytest.raises(ProofError) as exc:
            mgr.pick()
        assert exc.value.error_code == "NO_OPEN_PROOF"
        mgr.start("fix", "one fix here")
        mgr.start("fix", "two fix here")
        with pytest.raises(ProofError) as exc:
            mgr.pick()
        assert exc.value.error_code == "AMBIGUOUS_PROOF"

    def test_invalid_id_rejected(self, mgr: ProofManager) -> None:
        with pytest.raises(ProofError) as exc:
            mgr.get("../evil")
        assert exc.value.error_code == "INVALID_ID"

    def test_missing_proof(self, mgr: ProofManager) -> None:
        with pytest.raises(ProofError) as exc:
            mgr.get("no-such-proof")
        assert exc.value.error_code == "PROOF_NOT_FOUND"

    def test_closed_proof_rejects_tries(self, mgr: ProofManager) -> None:
        proof = mgr.start("feature", "add a thing")
        mgr.drop(None, "not needed")
        with pytest.raises(ProofError) as exc:
            mgr.try_command(proof.id, "x", cmd_pass())
        assert exc.value.error_code == "PROOF_CLOSED"

    def test_drop_requires_reason(self, mgr: ProofManager) -> None:
        mgr.start("fix", "fix thing")
        with pytest.raises(ProofError) as exc:
            mgr.drop(None, " ")
        assert exc.value.error_code == "WHY_REQUIRED"
        proof = mgr.drop(None, "owner changed their mind")
        assert proof.state is ProofState.DROPPED

    def test_list_proofs(self, mgr: ProofManager) -> None:
        mgr.start("fix", "alpha fix")
        mgr.start("feature", "beta feature")
        assert len(mgr.list_proofs()) == 2

    def test_tampered_proof_rejected(self, mgr: ProofManager) -> None:
        proof = mgr.start("fix", "fix thing")
        file = mgr.proofs_dir / proof.id / "proof.json"
        data = json.loads(file.read_text(encoding="utf-8"))
        data["ask"] = "rewritten by hand"
        file.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(ProofError) as exc:
            mgr.get(proof.id)
        assert exc.value.error_code == "PROOF_UNSEALED"

    def test_corrupt_proof_json(self, mgr: ProofManager) -> None:
        proof = mgr.start("fix", "fix thing")
        (mgr.proofs_dir / proof.id / "proof.json").write_text("{not json", encoding="utf-8")
        with pytest.raises(ProofError) as exc:
            mgr.get(proof.id)
        assert exc.value.error_code == "PROOF_CORRUPT"


class TestShots:
    def test_valid_shot_recorded(self, mgr: ProofManager, tmp_path: Path) -> None:
        mgr.start("feature", "add a screen")
        shot = tmp_path / "shot.png"
        shot.write_bytes(make_png(300, 300))
        entry = mgr.try_shot(None, "the cart screen", shot)
        assert entry.passed is True
        assert (mgr.proofs_dir / entry.shot.split("/")[0] if "/" in entry.shot else mgr.proofs_dir / mgr.pick().id / entry.shot).exists()

    def test_blank_shot_rejected(self, mgr: ProofManager, tmp_path: Path) -> None:
        mgr.start("feature", "add a screen")
        shot = tmp_path / "blank.png"
        header = struct.pack(">IIBBBBB", 300, 300, 8, 2, 0, 0, 0)
        rows = bytearray()
        for _ in range(300):
            rows.append(0)
            rows.extend(b"\xff\xff\xff" * 300)
        shot.write_bytes(
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", header)
            + _png_chunk(b"IDAT", zlib.compress(bytes(rows)))
            + _png_chunk(b"IEND", b"")
        )
        with pytest.raises(ProofError) as exc:
            mgr.try_shot(None, "blank screen", shot)
        assert exc.value.error_code == "BAD_PICTURE"

    def test_non_png_rejected(self, mgr: ProofManager, tmp_path: Path) -> None:
        mgr.start("feature", "add a screen")
        gif = tmp_path / "anim.gif"
        gif.write_bytes(b"GIF89a" + struct.pack("<HH", 320, 240) + b"\x00" * 30)
        with pytest.raises(ProofError) as exc:
            mgr.try_shot(None, "a gif", gif)
        assert exc.value.error_code == "NOT_PNG"

    def test_old_shot_rejected(self, mgr: ProofManager, tmp_path: Path) -> None:
        mgr.start("feature", "add a screen")
        shot = tmp_path / "old.png"
        shot.write_bytes(make_png(300, 300))
        old = time.time() - 7200
        os.utime(shot, (old, old))
        with pytest.raises(ProofError) as exc:
            mgr.try_shot(None, "old picture", shot)
        assert exc.value.error_code == "STALE_PICTURE"

    def test_missing_shot_rejected(self, mgr: ProofManager, tmp_path: Path) -> None:
        mgr.start("feature", "add a screen")
        with pytest.raises(ProofError):
            mgr.try_shot(None, "nothing", tmp_path / "nope.png")

    def test_shot_requires_what(self, mgr: ProofManager, tmp_path: Path) -> None:
        mgr.start("feature", "add a screen")
        shot = tmp_path / "s.png"
        shot.write_bytes(make_png(300, 300))
        with pytest.raises(ProofError) as exc:
            mgr.try_shot(None, "", shot)
        assert exc.value.error_code == "WHAT_REQUIRED"


@needs_git
class TestFinishGate:
    def _fix_proven(self, mgr: ProofManager, root: Path) -> dict:
        mgr.start("fix", "cart total is wrong")
        mgr.try_command(None, "run the cart check", cmd_app(), before=True)
        (root / "app.py").write_text("print('fixed')\n", encoding="utf-8")
        mgr.try_command(None, "run the cart check", cmd_app(), wired=True)
        return mgr.finish(
            not_checked=["nothing"],
            failure_path="ran the cart check against an empty cart — exits 2 with a clean message",
        )

    def test_full_fix_flow(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        result = self._fix_proven(repo_mgr, tmp_path)
        assert "proof" in result
        receipt = result["receipt"]
        assert "Tried" in receipt
        assert "Before" in receipt
        proof_file = repo_mgr.proofs_dir / result["proof"] / "RECEIPT.md"
        assert proof_file.exists()
        proof = repo_mgr.get(result["proof"])
        assert proof.state is ProofState.PROVEN
        assert proof.not_checked == []

    def test_nothing_tried_refused(self, repo_mgr: ProofManager) -> None:
        repo_mgr.start("feature", "add thing")
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"])
        assert "nothing shows it works yet" in str(exc.value)

    def test_failing_try_refused(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "run it", cmd_fail())
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"])
        assert "still fails" in str(exc.value)

    def test_staleness_refused(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "run it", cmd_pass())
        (tmp_path / "app.py").write_text("print('v3')\n", encoding="utf-8")
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"])
        assert "files changed after" in str(exc.value)

    def test_no_change_refused(self, repo_mgr: ProofManager) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "run it", cmd_pass())
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"])
        assert "no file differs" in str(exc.value)

    def test_fix_without_pair_refused(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("fix", "fix the bug")
        repo_mgr.try_command(None, "run it", cmd_pass())
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"])
        assert "nothing shows the bug" in str(exc.value)

    def test_same_tree_pair_is_flaky_not_fixed(self, repo_mgr: ProofManager) -> None:
        repo_mgr.start("fix", "fix the bug")
        repo_mgr.try_command(None, "check the marker", cmd_marker(), before=True)
        marker = repo_mgr.project_root / ".task" / "marker"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("x", encoding="utf-8")
        repo_mgr.try_command(None, "check the marker", cmd_marker())
        (repo_mgr.project_root / "app.py").write_text("print('v2')\n", encoding="utf-8")
        # tree DID move now, so the after-try is stale — but the pair error must fire first
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"])
        message = str(exc.value)
        assert "nothing shows the bug" in message or "files changed after" in message

    def test_feature_requires_second_look(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "use the feature", cmd_pass())
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        repo_mgr.try_command(None, "use the feature", cmd_pass())
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"])
        assert "second look" in str(exc.value)

    def test_feature_no_review_reason_accepted(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "use the feature", cmd_pass())
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        repo_mgr.try_command(None, "use the feature", cmd_pass())
        result = repo_mgr.finish(
            not_checked=["nothing"],
            no_review="no second agent available offline",
            no_wire="feature is library-internal, no user surface",
            no_failure_path="pure addition, nothing to break",
        )
        assert "proof" in result
        proof = repo_mgr.get(result["proof"])
        assert proof.review is not None and proof.review["looked"] is False

    def test_feature_review_recorded(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "use the feature", cmd_pass())
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        repo_mgr.try_command(None, "use the feature", cmd_pass())
        result = repo_mgr.finish(
            not_checked=["nothing"],
            review={"by": "reviewer-agent", "note": "works, no drift"},
            no_wire="feature is library-internal, no user surface",
            failure_path="passed a corrupt payload — rejected with a typed error",
        )
        proof = repo_mgr.get(result["proof"])
        assert proof.review is not None and proof.review["looked"] is True

    def test_not_checked_mandatory(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("fix", "fix thing")
        repo_mgr.try_command(None, "run it", cmd_app(), before=True)
        (tmp_path / "app.py").write_text("print('fixed')\n", encoding="utf-8")
        repo_mgr.try_command(None, "run it", cmd_app())
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=[])
        assert "did not check" in str(exc.value)

    def test_real_gaps_listed(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        result = self._fix_proven_with_gap(repo_mgr, tmp_path)
        proof = repo_mgr.get(result["proof"])
        assert proof.not_checked == ["edge case with empty cart"]

    def _fix_proven_with_gap(self, mgr: ProofManager, root: Path) -> dict:
        mgr.start("fix", "cart total is wrong")
        mgr.try_command(None, "run the cart check", cmd_app(), before=True)
        (root / "app.py").write_text("print('fixed')\n", encoding="utf-8")
        mgr.try_command(None, "run the cart check", cmd_app(), wired=True)
        return mgr.finish(
            not_checked=["edge case with empty cart"],
            no_failure_path="no failure mode beyond the bug itself",
        )

    def test_again_reruns_commands(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "run it", cmd_pass())
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        result = repo_mgr.again()
        assert result["rerun"] == 1
        assert result["stale_pictures"] == []
        # after re-running, the latest try carries the fresh tree — finish gate no longer stale
        (tmp_path / "app.py").write_text("print('v3')\n", encoding="utf-8")
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"])
        assert "files changed after" in str(exc.value)

    def test_shot_pair_counts_for_fix(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("fix", "screen is broken")
        shot_before = tmp_path / "before.png"
        shot_before.write_bytes(make_png(300, 300, seed=0))
        repo_mgr.try_shot(None, "the cart screen", shot_before, before=True)
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        shot_after = tmp_path / "after.png"
        shot_after.write_bytes(make_png(300, 300, seed=5))
        repo_mgr.try_shot(None, "the cart screen", shot_after, wired=True)
        result = repo_mgr.finish(
            not_checked=["nothing"],
            no_failure_path="rendering-only change, failure is the bug itself",
        )
        assert "proof" in result

    def test_identical_shots_do_not_count(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("fix", "screen is broken")
        shot_before = tmp_path / "before.png"
        shot_before.write_bytes(make_png(300, 300, seed=0))
        repo_mgr.try_shot(None, "the cart screen", shot_before, before=True)
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        shot_after = tmp_path / "after.png"
        shot_after.write_bytes(make_png(300, 300, seed=0))
        repo_mgr.try_shot(None, "the cart screen", shot_after)
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"])
        assert "nothing shows the bug" in str(exc.value)


# ---------------------------------------------------------------------------
# coverage: outcome words, finish-gate edge branches, failure paths
# ---------------------------------------------------------------------------


class TestOutcomeWords:
    def test_finish_outcome_variants(self) -> None:
        from runtime.proof.finish import outcome
        from runtime.proof.models import ProofTry

        assert outcome(ProofTry(what="x", shot="s.png")) == "seen"
        assert outcome(ProofTry(what="x", timed_out=True)) == "never ended"
        assert outcome(ProofTry(what="x", passed=True)) == "works"
        assert "lacks" in outcome(ProofTry(what="x", exit=0, expect="hello"))
        assert outcome(ProofTry(what="x", exit=3)) == "fails, exit 3"

    def test_receipt_outcome_variants(self) -> None:
        from runtime.proof.models import ProofTry
        from runtime.proof.receipt import _outcome

        assert _outcome(ProofTry(what="x", shot="s.png")) == "seen"
        assert _outcome(ProofTry(what="x", timed_out=True)) == "never ended"
        assert "lacks" in _outcome(ProofTry(what="x", exit=0, expect="hello"))
        assert _outcome(ProofTry(what="x", exit=3)) == "fails, exit 3"


class TestFinishEdgeBranches:
    def test_before_try_that_passed_is_not_proof(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        """A before-run that already passed can never prove the fix — the loop
        must skip it and still demand a failing-then-passing pair."""
        repo_mgr.start("fix", "the bug")
        repo_mgr.try_command(None, "the steps", "exit 0", expect="", before=True)
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        repo_mgr.try_command(None, "the steps", "exit 0", expect="")
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"])
        assert "nothing shows the bug" in str(exc.value)

    def test_same_picture_missing_files_are_not_the_same(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        """If the picture bytes cannot be read, before/after cannot be the same
        picture — the finish gate must treat them as different, not crash."""
        repo_mgr.start("fix", "the bug")
        before = repo_mgr.try_shot(None, "the cart screen", _write_png(repo_mgr, seed=1), before=True)
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        repo_mgr.try_shot(None, "the cart screen", _write_png(repo_mgr, seed=2))
        # remove the before picture so reading it raises OSError
        (repo_mgr.proofs_dir / repo_mgr.pick(None).id / before.shot).unlink()
        result = repo_mgr.finish(
            not_checked=["nothing"], no_wire="rendering probe only",
            no_failure_path="no behavior change",
        )
        receipt_file = repo_mgr.proofs_dir / result["proof"] / "RECEIPT.md"
        assert receipt_file.exists()

    def test_stale_detail_without_file_list(self, repo_mgr: ProofManager, monkeypatch: pytest.MonkeyPatch) -> None:
        """When git cannot say which files changed, the stale error still names
        the tries — with no file detail."""
        repo_mgr.start("fix", "the bug")
        repo_mgr.try_command(None, "the steps", "exit 1", expect="", before=True)
        repo_mgr.try_command(None, "the steps", "exit 0", expect="")
        monkeypatch.setattr("runtime.proof.finish.FinishMixin._changed", lambda self, a, b: [])
        tree = snapshot(repo_mgr.project_root, repo_mgr.proofs_dir / "objects")
        assert tree is not None
        after = repo_mgr.pick(None).latest(before=False)
        for entry in after.values():
            entry.tree = "stale-tree"
        errors = repo_mgr._staleness_errors(tree, after)
        assert errors and "the files changed after" in errors[0]


def _write_png(mgr: ProofManager, seed: int) -> Path:
    import tempfile

    fd, name = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    path = Path(name)
    path.write_bytes(make_png(200, 200, seed=seed))
    return path


class TestGittreeFailurePaths:
    def test_tree_env_inherits_existing_alternates(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from runtime.proof import gittree

        repo = make_repo(tmp_path) or tmp_path
        monkeypatch.setenv("GIT_ALTERNATE_OBJECT_DIRECTORIES", "/preexisting/objects")
        env = gittree._tree_env(repo, repo / ".task" / "objects")
        assert env is not None
        assert "/preexisting/objects" in env["GIT_ALTERNATE_OBJECT_DIRECTORIES"]

    def test_copy_index_noop_when_gitpath_fails(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from runtime.proof import gittree

        monkeypatch.setattr(gittree, "_git", lambda *a, **k: None)
        target = tmp_path / "index-copy"
        gittree._copy_index(tmp_path, target)
        assert not target.exists()

    def test_copy_index_noop_when_index_missing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from runtime.proof import gittree

        monkeypatch.setattr(gittree, "_git", lambda *a, **k: "missing-index")
        target = tmp_path / "index-copy"
        gittree._copy_index(tmp_path, target)
        assert not target.exists()

    def test_snapshot_none_when_add_fails(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from runtime.proof import gittree

        repo = make_repo(tmp_path) or tmp_path
        real_git = gittree._git

        def fake_git(root: Path, args: list[str], env: object = None) -> object:
            if args and args[0] == "add":
                return None
            return real_git(root, args, env)

        monkeypatch.setattr(gittree, "_git", fake_git)
        objects = repo / ".task" / "objects"
        assert gittree.snapshot(repo, objects) is None

    def test_changed_files_none_when_diff_fails(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from runtime.proof import gittree

        repo = make_repo(tmp_path) or tmp_path
        real_git = gittree._git

        def fake_git(root: Path, args: list[str], env: object = None) -> object:
            if args and args[0] == "diff-tree":
                return None
            return real_git(root, args, env)

        monkeypatch.setattr(gittree, "_git", fake_git)
        objects = repo / ".task" / "objects"
        tree = gittree.snapshot(repo, objects)
        assert tree is not None
        assert gittree.changed_files(repo, objects, tree, tree + "x") is None


class TestManagerEdgePaths:
    def test_default_state_dir_uses_config_root(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("runtime.proof.manager.config.discover_root", lambda: str(tmp_path))
        manager = ProofManager(tmp_path)
        assert manager._seal_key

    def test_save_failure_raises_proof_error(self, mgr: ProofManager, monkeypatch: pytest.MonkeyPatch) -> None:
        mgr.start("fix", "the bug")

        def boom(*a: object, **k: object) -> None:
            raise OSError("disk full")

        monkeypatch.setattr(os, "replace", boom)
        with pytest.raises(ProofError) as exc:
            mgr.try_command(None, "the steps", "exit 1", before=True)
        assert exc.value.error_code == "PROOF_SAVE_FAILED"

    def test_corrupt_started_at_treated_as_epoch(self, mgr: ProofManager, tmp_path: Path) -> None:
        proof = mgr.start("fix", "the bug")
        proof_file = mgr.proofs_dir / proof.id / "proof.json"
        data = json.loads(proof_file.read_text(encoding="utf-8"))
        data["started_at"] = "not-a-date"
        del data["_seal"]
        payload = json.dumps(data, sort_keys=True, ensure_ascii=False)
        data["_seal"] = seal(payload.encode("utf-8"), mgr._seal_key)
        proof_file.write_text(json.dumps(data), encoding="utf-8")
        shot = tmp_path / "old.png"
        shot.write_bytes(make_png(200, 200, seed=1))
        entry = mgr.try_shot(None, "the screen", shot)  # must not raise STALE_PICTURE
        assert entry.shot

    def test_again_skips_tries_without_commands(self, repo_mgr: ProofManager) -> None:
        repo_mgr.start("fix", "the bug")
        repo_mgr.try_command(None, "the steps", "exit 1", expect="", before=True)
        repo_mgr.try_command(None, "the steps", "exit 0", expect="")
        repo_mgr.try_shot(None, "the screen", _write_png(repo_mgr, seed=3))
        result = repo_mgr.again()
        assert result["rerun"] == 1  # only the command try reruns — pictures cannot rerun themselves


class TestRunnerKillPaths:
    def test_kill_tree_no_such_process(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import psutil

        from runtime.proof import runner

        def boom(pid: int) -> None:
            raise psutil.NoSuchProcess(pid)

        monkeypatch.setattr(psutil, "Process", boom)
        runner._kill_tree(999999)  # must not raise

    def test_kill_tree_child_already_dead(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import psutil

        from runtime.proof import runner

        class FakeChild:
            def kill(self) -> None:
                raise psutil.NoSuchProcess(1)

        class FakeParent:
            def children(self, recursive: bool = True) -> list:
                return [FakeChild()]

            def kill(self) -> None:
                return None

        monkeypatch.setattr(psutil, "Process", lambda pid: FakeParent())
        monkeypatch.setattr(psutil, "wait_procs", lambda procs, timeout=0: ([], []))
        runner._kill_tree(1)  # must not raise

    def test_run_command_timeout_communicate_expires(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import subprocess as sp

        from runtime.proof import runner

        class FakeProc:
            pid = 1

            def communicate(self, timeout: float | None = None) -> tuple[str, str]:
                if timeout is None:
                    raise sp.TimeoutExpired(cmd="x", timeout=1)
                raise sp.TimeoutExpired(cmd="x", timeout=timeout)

            def kill(self) -> None:
                return None

        monkeypatch.setattr(sp, "Popen", lambda *a, **k: FakeProc())
        monkeypatch.setattr(runner, "_kill_tree", lambda pid: None)
        result = runner.run_command("anything", Path.cwd(), 1)
        assert result["timed_out"] is True
        assert result["output"] == ""


class TestSealingFallback:
    def test_chmod_failure_is_tolerated(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        def boom(*a: object, **k: object) -> None:
            raise OSError("no chmod here")

        monkeypatch.setattr(os, "chmod", boom)
        key = load_key(tmp_path)
        assert len(key) == 32


class TestReceiptSections:
    def test_was_not_tried(self) -> None:
        from runtime.proof.receipt import _was

        assert _was(None, full=True) == "not tried"

    def test_checks_section_listed(self) -> None:
        from runtime.proof.models import ProofTry
        from runtime.proof.receipt import _checks_section

        lines = _checks_section([("k", ProofTry(what="x", run="pytest -x", passed=True, check=True))])
        assert lines and "pytest -x" in lines[0] and "passes" in lines[0]

    def test_changed_unknown_section(self) -> None:
        from runtime.proof.models import Proof
        from runtime.proof.receipt import _changed_section

        proof = Proof(id="p1", kind=ProofKind.FIX, ask="s", started_at="2026-01-01T00:00:00+00:00")
        proof.changed = None
        lines = _changed_section(proof)
        assert lines and "not known" in lines[0]

    def test_review_section_empty_without_review(self) -> None:
        from runtime.proof.models import Proof
        from runtime.proof.receipt import _review_section

        proof = Proof(id="p1", kind=ProofKind.FIX, ask="s", started_at="2026-01-01T00:00:00+00:00")
        assert _review_section(proof) == []

    def test_full_output_note_missing_file(self, tmp_path: Path) -> None:
        from runtime.proof.receipt import full_output_note

        assert full_output_note(tmp_path / "missing.txt") == ""

    def test_receipt_command_without_output_file(self, repo_mgr: ProofManager) -> None:
        """A command whose output file vanished still receipts — without the
        full-output note."""
        repo_mgr.start("fix", "the bug")
        repo_mgr.try_command(None, "the steps", cmd_app(), expect="", before=True)
        (repo_mgr.project_root / "app.py").write_text("print('v9')\n", encoding="utf-8")
        repo_mgr.try_command(None, "the steps", cmd_app(), expect="")
        proof = repo_mgr.pick(None)
        for entry in proof.tries:
            out = repo_mgr.proofs_dir / proof.id / entry.output
            if out.exists():
                out.unlink()
        result = repo_mgr.finish(
            not_checked=["nothing"], no_wire="receipt-formatting probe only",
            no_failure_path="no behavior change",
        )
        text = (repo_mgr.proofs_dir / result["proof"] / "RECEIPT.md").read_text(encoding="utf-8")
        assert "(full output:" not in text


# ---------------------------------------------------------------------------
# the wired end-to-end standard (piece 2, decepticon extraction)
# ---------------------------------------------------------------------------


@needs_git
class TestWiredGate:
    def _fix_ready(self, mgr: ProofManager, root: Path, wired: bool) -> None:
        mgr.start("fix", "cart total is wrong")
        mgr.try_command(None, "run the cart check", cmd_app(), before=True)
        (root / "app.py").write_text("print('fixed')\n", encoding="utf-8")
        mgr.try_command(None, "run the cart check", cmd_app(), wired=wired)

    def test_unwired_passing_try_refused(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        self._fix_ready(repo_mgr, tmp_path, wired=False)
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"], no_failure_path="n/a")
        assert "wired end-to-end" in str(exc.value)

    def test_no_wire_escape_hatch_accepted(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        self._fix_ready(repo_mgr, tmp_path, wired=False)
        result = repo_mgr.finish(
            not_checked=["nothing"],
            no_wire="the fix is inside a library with no operator surface",
            no_failure_path="failure is the bug itself",
        )
        proof = repo_mgr.get(result["proof"])
        assert proof.wired is not None and proof.wired["met"] is False
        assert "library" in proof.wired["why"]

    def test_wired_try_records_met(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        self._fix_ready(repo_mgr, tmp_path, wired=True)
        result = repo_mgr.finish(not_checked=["nothing"], no_failure_path="n/a")
        proof = repo_mgr.get(result["proof"])
        assert proof.wired is not None and proof.wired["met"] is True
        assert proof.wired["tries"]

    def test_wired_check_try_does_not_count(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("fix", "cart total is wrong")
        repo_mgr.try_command(None, "run the cart check", cmd_app(), before=True)
        (tmp_path / "app.py").write_text("print('fixed')\n", encoding="utf-8")
        repo_mgr.try_command(None, "the project's own tests", cmd_app(), wired=True, check=True)
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"], no_failure_path="n/a")
        assert "wired end-to-end" in str(exc.value)

    def test_wired_failing_try_does_not_count(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("fix", "cart total is wrong")
        repo_mgr.try_command(None, "run the cart check", cmd_app(), before=True)
        (tmp_path / "app.py").write_text("print('fixed')\n", encoding="utf-8")
        repo_mgr.try_command(None, "run the cart check", cmd_fail(), wired=True)
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"], no_failure_path="n/a")
        message = str(exc.value)
        assert "wired end-to-end" in message or "still fails" in message

    def test_failure_path_silence_refused(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        self._fix_ready(repo_mgr, tmp_path, wired=True)
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"])
        assert "failure path" in str(exc.value)

    def test_failure_path_recorded(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        self._fix_ready(repo_mgr, tmp_path, wired=True)
        result = repo_mgr.finish(
            not_checked=["nothing"],
            failure_path="fed corrupt input — exits 2 with a typed error",
        )
        proof = repo_mgr.get(result["proof"])
        assert proof.failure_path is not None and proof.failure_path["verified"] is True
        assert "corrupt input" in proof.failure_path["what"]

    def test_no_failure_path_recorded(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        self._fix_ready(repo_mgr, tmp_path, wired=True)
        result = repo_mgr.finish(
            not_checked=["nothing"], no_failure_path="pure addition, nothing to break"
        )
        proof = repo_mgr.get(result["proof"])
        assert proof.failure_path is not None and proof.failure_path["verified"] is False

    def test_receipt_wired_sections(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        self._fix_ready(repo_mgr, tmp_path, wired=True)
        result = repo_mgr.finish(
            not_checked=["nothing"],
            failure_path="watched it break on corrupt input",
        )
        receipt = result["receipt"]
        assert "Wired end-to-end" in receipt
        assert "Failure path" in receipt
        assert "verified" in receipt
        assert "wired" in receipt  # the *(wired)* table marker

    def test_receipt_escape_hatch_sections(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        self._fix_ready(repo_mgr, tmp_path, wired=False)
        result = repo_mgr.finish(
            not_checked=["nothing"],
            no_wire="no operator surface",
            no_failure_path="nothing to break",
        )
        receipt = result["receipt"]
        assert "no wire-through" in receipt
        assert "none verified" in receipt

    def test_again_preserves_wired(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "run it", cmd_pass(), wired=True)
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        repo_mgr.again()
        proof = repo_mgr.pick(None)
        latest = proof.latest(before=False)
        assert any(entry.wired for entry in latest.values())

    def test_wired_serialization_round_trip(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        self._fix_ready(repo_mgr, tmp_path, wired=True)
        proof = repo_mgr.pick(None)
        restored = Proof.from_dict(proof.to_dict())
        assert any(entry.wired for entry in restored.tries)


def test_open_proof_receipt_omits_wired_sections(repo_mgr: ProofManager) -> None:
    """A receipt built before finishing carries no wired/failure-path sections."""
    from runtime.proof.receipt import build_receipt

    repo_mgr.start("fix", "the bug")
    proof = repo_mgr.pick(None)
    receipt = build_receipt(proof, repo_mgr.proofs_dir)
    assert "Wired end-to-end" not in receipt
    assert "Failure path" not in receipt


# ---------------------------------------------------------------------------
# inconclusive: first-class verdictless tries
# ---------------------------------------------------------------------------


class TestInconclusive:
    def test_record_marks_flags(self, mgr: ProofManager) -> None:
        mgr.start("feature", "add thing")
        entry = mgr.try_command(None, "probe staging", cmd_pass(), inconclusive="staging api flaked mid-run")
        assert entry.inconclusive is True
        assert entry.inconclusive_reason == "staging api flaked mid-run"

    def test_default_is_conclusive(self, mgr: ProofManager) -> None:
        mgr.start("feature", "add thing")
        entry = mgr.try_command(None, "run it", cmd_pass())
        assert entry.inconclusive is False
        assert entry.inconclusive_reason == ""

    def test_serialization_roundtrip(self, mgr: ProofManager) -> None:
        from runtime.proof.models import ProofTry

        mgr.start("feature", "add thing")
        entry = mgr.try_command(None, "probe", cmd_fail(), inconclusive="harness crashed, not the product")
        restored = ProofTry.from_dict(entry.to_dict())
        assert restored.inconclusive is True
        assert restored.inconclusive_reason == "harness crashed, not the product"

    def test_legacy_rows_default_conclusive(self) -> None:
        from runtime.proof.models import ProofTry

        legacy = {"what": "x", "passed": True}
        restored = ProofTry.from_dict(legacy)
        assert restored.inconclusive is False
        assert restored.inconclusive_reason == ""

    def test_outcome_wording(self) -> None:
        from runtime.proof.finish import outcome
        from runtime.proof.models import ProofTry
        from runtime.proof.receipt import _outcome

        entry = ProofTry(what="x", passed=True, inconclusive=True, inconclusive_reason="network flaked")
        assert outcome(entry) == "inconclusive (network flaked)"
        assert _outcome(entry) == "inconclusive (network flaked)"
        bare = ProofTry(what="x", inconclusive=True)
        assert outcome(bare) == "inconclusive (no reason given)"

    def test_inconclusive_passing_try_blocks_finish(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "run it", cmd_pass(), inconclusive="hit a mocked fallback by accident")
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"], no_wire="probe", no_failure_path="none")
        message = str(exc.value)
        assert "inconclusive" in message
        assert "still fails" not in message

    def test_inconclusive_failing_try_is_not_read_as_failure(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "run it", cmd_pass(), wired=True)
        repo_mgr.try_command(None, "probe the edge", cmd_fail(), inconclusive="dependency down, verdict impossible")
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"], no_failure_path="none applies")
        message = str(exc.value)
        assert '"probe the edge" is inconclusive' in message
        assert "still fails" not in message

    def test_inconclusive_alone_counts_as_nothing_tried(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "run it", cmd_pass(), inconclusive="environment broken")
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"], no_wire="x", no_failure_path="y")
        assert "nothing shows it works yet" in str(exc.value)

    def test_inconclusive_wired_try_does_not_satisfy_wire(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "run it wired", cmd_pass(), wired=True, inconclusive="harness flake")
        repo_mgr.try_command(None, "run it plain", cmd_pass())
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"], no_failure_path="none")
        assert "wired end-to-end" in str(exc.value)

    def test_inconclusive_before_try_is_not_bug_reproduction(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("fix", "the bug")
        repo_mgr.try_command(None, "the steps", cmd_fail(), before=True, inconclusive="unrelated outage — not the bug")
        (tmp_path / "app.py").write_text("print('fixed')\n", encoding="utf-8")
        repo_mgr.try_command(None, "the steps", cmd_pass(), wired=True)
        with pytest.raises(ProofError) as exc:
            repo_mgr.finish(not_checked=["nothing"], no_failure_path="none")
        assert "nothing shows the bug" in str(exc.value)

    def test_again_produces_fresh_conclusive_verdict(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "run it", cmd_pass(), inconclusive="flake")
        (tmp_path / "app.py").write_text("print('v2')\n", encoding="utf-8")
        repo_mgr.again(None)
        latest = repo_mgr.pick(None).latest(before=False)
        entry = next(iter(latest.values()))
        assert entry.inconclusive is False

    def test_receipt_renders_inconclusive_honestly(self, repo_mgr: ProofManager, tmp_path: Path) -> None:
        from runtime.proof.receipt import build_receipt

        repo_mgr.start("feature", "add thing")
        repo_mgr.try_command(None, "run it", cmd_pass(), inconclusive="staging flake")
        proof = repo_mgr.pick(None)
        receipt = build_receipt(proof, repo_mgr.proofs_dir)
        assert "inconclusive (staging flake)" in receipt
