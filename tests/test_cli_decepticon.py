#!/usr/bin/env python3
"""CLI smoke tests for the decepticon-extraction commands.

Each test drives the real ``main()`` entrypoint — argument parsing,
dispatch, handler wiring — the surface a user actually touches.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import config
from aizee_cli import main


@pytest.fixture(autouse=True)
def _isolated_project_root(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "discover_project_root", lambda: tmp_path)
    monkeypatch.delenv("AGENT_PROJECT_ROOT", raising=False)
    return tmp_path


# -- slop ---------------------------------------------------------------------


def test_slop_scan_clean_file(tmp_path, capsys):
    target = tmp_path / "clean.py"
    target.write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    rc = main(["slop", "scan", str(target)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "gate" in out


def test_slop_scan_flagged_file_exits_one(tmp_path, capsys):
    target = tmp_path / "sloppy.py"
    target.write_text(
        "def f(x):\n    try:\n        y = g(x)\n    except Exception:\n        pass\n    return y\n",
        encoding="utf-8",
    )
    rc = main(["slop", "scan", str(target)])
    assert rc == 1


# -- guard --------------------------------------------------------------------


def test_guard_scan_clean_file(tmp_path):
    target = tmp_path / "safe.py"
    target.write_text("import hashlib\nh = hashlib.sha256(b'x')\n", encoding="utf-8")
    rc = main(["guard", "scan", str(target)])
    assert rc == 0


def test_guard_scan_violation_exits_one(tmp_path, capsys):
    target = tmp_path / "bad.py"
    target.write_text("import subprocess\nsubprocess.run('ls', shell=True)\n", encoding="utf-8")
    rc = main(["guard", "scan", str(target)])
    out = capsys.readouterr().out
    assert rc == 1
    assert "shell-true" in out


# -- steer --------------------------------------------------------------------


def test_steer_post_pending_drain_cycle(tmp_path, capsys):
    rc = main(["steer", "post", "focus on the parser first", "--priority", "high"])
    assert rc == 0
    capsys.readouterr()
    rc = main(["steer", "pending"])
    out = capsys.readouterr().out
    assert "1 guidance message(s) pending" in out
    rc = main(["steer", "drain"])
    out = capsys.readouterr().out
    assert "focus on the parser first" in out
    rc = main(["steer", "pending"])
    out = capsys.readouterr().out
    assert "0 guidance message(s) pending" in out


def test_steer_drain_empty(tmp_path, capsys):
    rc = main(["steer", "drain"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "empty" in out.lower()


# -- hitl ---------------------------------------------------------------------


def test_hitl_pending_empty(tmp_path, capsys):
    rc = main(["hitl", "pending"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "No approval requests" in out


def test_hitl_decide_records(tmp_path, capsys):
    rc = main(["hitl", "decide", "req-42", "--action", "allow", "--note", "safe"])
    assert rc == 0
    decisions = tmp_path / ".task" / "hitl" / "decisions.jsonl"
    assert decisions.exists()
    payload = json.loads(decisions.read_text(encoding="utf-8").splitlines()[0])
    assert payload["action"] == "allow"
    assert payload["request_id"] == "req-42"


def test_hitl_pending_lists_undecided(tmp_path, capsys):
    hitl_dir = tmp_path / ".task" / "hitl"
    hitl_dir.mkdir(parents=True)
    request = {"request_id": "req-7", "tool_name": "rm", "tool_args_redacted": {"path": "/x"}}
    (hitl_dir / "requests.jsonl").write_text(json.dumps(request) + "\n", encoding="utf-8")
    rc = main(["hitl", "pending"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "req-7" in out


def test_hitl_decide_redirect_bad_json(tmp_path, capsys):
    rc = main(["hitl", "decide", "req-1", "--action", "redirect", "--redirect-json", "{broken"])
    assert rc == 1


# -- plandag ------------------------------------------------------------------


def _commit_plan(tmp_path, capsys):
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps([
        {"id": "recon", "title": "Recon", "priority": 1},
        {"id": "exploit", "title": "Exploit", "blocked_by": ["recon"], "priority": 2},
    ]), encoding="utf-8")
    rc = main(["plandag", "commit", str(plan)])
    assert rc == 0
    capsys.readouterr()


def test_plandag_full_flow(tmp_path, capsys):
    _commit_plan(tmp_path, capsys)
    rc = main(["plandag", "ready"])
    out = capsys.readouterr().out
    assert "recon" in out and "exploit" not in out

    rc = main(["plandag", "update", "recon", "--status", "in-progress"])
    assert rc == 0
    capsys.readouterr()
    rc = main([
        "plandag", "update", "recon", "--status", "completed",
        "--outcome", "finding", "--evidence", "/w/evidence.md",
    ])
    assert rc == 0
    capsys.readouterr()

    rc = main([
        "plandag", "fact", "open-port", "--producer", "recon",
        "--claim", "port 22 open", "--verified", "--evidence", "/w/evidence.md",
    ])
    assert rc == 0
    capsys.readouterr()

    rc = main(["plandag", "revoke", "open-port", "--reason", "scan was wrong"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "revoked" in out.lower()

    rc = main(["plandag", "status"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "recon" in out


def test_plandag_ready_empty(tmp_path, capsys):
    rc = main(["plandag", "ready"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "Nothing ready" in out


# -- outbounds ------------------------------------------------------------------


def test_outbounds_cap_stdin_passthrough(tmp_path, capsys, monkeypatch):
    class FakeStdin:
        def read(self):
            return "small output\n"

    monkeypatch.setattr(sys, "stdin", FakeStdin())
    rc = main(["outbounds", "cap", "--max-lines", "100"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "small output" in out


def test_outbounds_cap_file_truncates(tmp_path, capsys):
    big = tmp_path / "big.txt"
    big.write_text("\n".join(f"line {i}" for i in range(600)), encoding="utf-8")
    rc = main(["outbounds", "cap", "--file", str(big), "--max-lines", "50"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "TRUNCATED" in out


def test_outbounds_cap_text_arg(tmp_path, capsys):
    rc = main(["outbounds", "cap", "--text", "hello world"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "hello world" in out


# -- stepbudget ------------------------------------------------------------------


def test_stepbudget_ok_phase(tmp_path, capsys):
    rc = main(["stepbudget", "status", "--used", "5", "--cap", "20"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "ok" in out


def test_stepbudget_hard_stop_exits_one(tmp_path, capsys):
    rc = main(["stepbudget", "status", "--used", "20", "--cap", "20"])
    out = capsys.readouterr().out
    assert rc == 1
    assert "hard-stop" in out
    assert "HARD STOP" in out


# -- fallback ------------------------------------------------------------------


def test_fallback_parse_valid_chain(tmp_path, capsys):
    rc = main(["fallback", "parse", "gpt-5,claude-4"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "gpt-5" in out


def test_fallback_parse_auto(tmp_path, capsys):
    rc = main(["fallback", "parse", "auto"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "no fallback configured" in out


# -- proof wired (piece 2 cli surface) ------------------------------------------


def test_proof_try_parser_accepts_wired():
    import aizee_cli

    # parse-level check: the --wired flag exists on the try subparser
    # (full flow is covered in test_proof_receipts; this guards the wiring)
    source = (Path(aizee_cli.__file__).read_text(encoding="utf-8"))
    assert '"--wired"' in source
    assert '"--failure-path"' in source
    assert '"--no-wire"' in source
    assert '"--no-failure-path"' in source
    assert "wired=args.wired" in source
