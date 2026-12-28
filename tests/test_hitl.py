#!/usr/bin/env python3
"""Tests for runtime/hitl — human-in-the-loop approval gate."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

from runtime.hitl import (
    ApprovalDecision,
    ApprovalPolicyRule,
    FileApprovalTransport,
    HITLError,
    HITLGate,
    InProcessApprovalTransport,
    redact_args,
)


def rule(pattern: str, **kwargs) -> ApprovalPolicyRule:
    return ApprovalPolicyRule(tool_pattern=pattern, **kwargs)

def operator_thread(transport, decide):
    """Start a thread that answers the first request the moment it appears.

    Sleep is a no-op under the project test harness, so waiting goes through
    Event.wait — real OS timing — and never depends on sleep durations.
    """
    def operator():
        deadline = time.monotonic() + 5
        wake = threading.Event()
        while not transport.requests:
            if time.monotonic() > deadline:
                raise AssertionError("the request was never submitted")
            wake.wait(0.001)
        decide(transport.requests[0])
    thread = threading.Thread(target=operator, daemon=True)
    thread.start()
    return thread




# -- policy validation -----------------------------------------------------------


def test_rule_requires_pattern():
    with pytest.raises(HITLError, match="tool_pattern"):
        ApprovalPolicyRule(tool_pattern="")


def test_rule_rejects_bad_regex():
    with pytest.raises(HITLError, match="regex"):
        ApprovalPolicyRule(tool_pattern="[unclosed")


def test_rule_rejects_bad_arg_regex():
    with pytest.raises(HITLError, match="arg_pattern"):
        ApprovalPolicyRule(tool_pattern="rm", arg_pattern="[unclosed")


def test_rule_rejects_bad_timeout_default():
    with pytest.raises(HITLError, match="default_on_timeout"):
        ApprovalPolicyRule(tool_pattern="rm", default_on_timeout="yolo")


def test_rule_rejects_nonpositive_timeout():
    with pytest.raises(HITLError, match="positive"):
        ApprovalPolicyRule(tool_pattern="rm", timeout_seconds=0)


def test_decision_rejects_unknown_action():
    with pytest.raises(HITLError, match="unknown decision"):
        ApprovalDecision(request_id="x", action="maybe")


def test_redirect_requires_args():
    with pytest.raises(HITLError, match="redirect_args"):
        ApprovalDecision(request_id="x", action="redirect")


# -- rule matching -----------------------------------------------------------------


def test_tool_pattern_matches():
    r = rule(r"^rm$|^delete")
    assert r.matches("rm", "{}")
    assert r.matches("delete_file", "{}")
    assert not r.matches("ls", "{}")


def test_arg_pattern_constrains_match():
    r = rule(r"^rm$", arg_pattern=r"/etc")
    assert r.matches("rm", '{"path": "/etc/passwd"}')
    assert not r.matches("rm", '{"path": "/tmp/x"}')


# -- redaction -----------------------------------------------------------------


def test_redact_secret_keys():
    args = {"password": "hunter2", "host": "10.0.0.1"}
    redacted = redact_args(args)
    assert redacted["password"] == "***"
    assert redacted["host"] == "10.0.0.1"


def test_redact_nested():
    args = {"creds": {"api_token": "abc", "user": "bob"}, "items": [{"secret_key": "x"}, "plain"]}
    redacted = redact_args(args)
    assert redacted["creds"]["api_token"] == "***"
    assert redacted["creds"]["user"] == "bob"
    assert redacted["items"][0]["secret_key"] == "***"
    assert redacted["items"][1] == "plain"


def test_redact_case_insensitive():
    assert redact_args({"PASSWORD": "x"})["PASSWORD"] == "***"
    assert redact_args({"Api_Key": "x"})["Api_Key"] == "***"


# -- ungated passthrough ---------------------------------------------------------


def test_ungated_tool_passes_through():
    gate = HITLGate([rule(r"^rm$")], InProcessApprovalTransport())
    verdict = gate.evaluate("ls", {"path": "/tmp"})
    assert verdict.allowed
    assert verdict.outcome == "allow"
    assert verdict.request is None


def test_first_matching_rule_wins():
    transport = InProcessApprovalTransport()
    rules = [
        rule(r"^dd$", audit_only=True),
        rule(r"^dd$", audit_only=False),
    ]
    gate = HITLGate(rules, transport)
    verdict = gate.evaluate("dd", {"of": "/dev/sda"})
    assert verdict.outcome == "audit"  # first rule matched


def test_rules_property():
    gate = HITLGate([rule("a"), rule("b")], InProcessApprovalTransport())
    assert len(gate.rules) == 2


# -- audit-only mode -----------------------------------------------------------


def test_audit_only_records_and_allows():
    transport = InProcessApprovalTransport()
    gate = HITLGate([rule(r"^dd$", audit_only=True, reason="observe destructive io")], transport)
    verdict = gate.evaluate("dd", {"of": "/dev/sda"})
    assert verdict.allowed
    assert verdict.outcome == "audit"
    assert len(transport.requests) == 1
    assert transport.requests[0].audit_only
    line = transport.requests[0].to_jsonl()
    assert "approval_audit" in line


# -- decision actions ---------------------------------------------------------------


def test_allow_decision_passes():
    transport = InProcessApprovalTransport()
    gate = HITLGate([rule(r"^rm$")], transport)

    operator_thread(
        transport,
        lambda req: transport.provide_decision(
            ApprovalDecision(request_id=req.request_id, action="allow")
        ),
    )
    verdict = gate.evaluate("rm", {"path": "/tmp/x"})
    assert verdict.allowed
    assert verdict.decision is not None and verdict.decision.action == "allow"


def test_deny_decision_blocks():
    transport = InProcessApprovalTransport()
    gate = HITLGate([rule(r"^rm$")], transport)

    operator_thread(
        transport,
        lambda req: transport.provide_decision(
            ApprovalDecision(request_id=req.request_id, action="deny", operator_note="not today")
        ),
    )
    verdict = gate.evaluate("rm", {"path": "/etc"})
    assert not verdict.allowed
    assert verdict.outcome == "deny"
    assert verdict.decision.operator_note == "not today"


def test_redirect_substitutes_args():
    transport = InProcessApprovalTransport()
    gate = HITLGate([rule(r"^rm$")], transport)

    operator_thread(
        transport,
        lambda req: transport.provide_decision(
            ApprovalDecision(
                request_id=req.request_id, action="redirect",
                redirect_args={"path": "/tmp/safer"},
            )
        ),
    )
    verdict = gate.evaluate("rm", {"path": "/etc"})
    assert verdict.allowed
    assert verdict.outcome == "redirect"
    assert verdict.effective_args == {"path": "/tmp/safer"}


# -- timeout semantics ---------------------------------------------------------------


def test_timeout_defaults_to_deny():
    gate = HITLGate(
        [rule(r"^rm$", timeout_seconds=0.1)], InProcessApprovalTransport()
    )
    verdict = gate.evaluate("rm", {"path": "/etc"})
    assert not verdict.allowed
    assert verdict.timed_out
    assert verdict.outcome == "deny"


def test_timeout_allow_when_configured():
    gate = HITLGate(
        [rule(r"^scan$", timeout_seconds=0.1, default_on_timeout="allow")],
        InProcessApprovalTransport(),
    )
    verdict = gate.evaluate("scan", {"target": "10.0.0.1"})
    assert verdict.allowed
    assert verdict.timed_out


def test_inprocess_timeout_final_check():
    transport = InProcessApprovalTransport()
    gate = HITLGate([rule(r"^rm$", timeout_seconds=0.05)], transport)
    verdict = gate.evaluate("rm", {})
    assert verdict.timed_out


# -- redaction applied to requests ---------------------------------------------------


def test_request_args_are_redacted():
    transport = InProcessApprovalTransport()
    gate = HITLGate([rule(r"^login$", audit_only=True)], transport)
    gate.evaluate("login", {"user": "bob", "password": "hunter2"})
    assert transport.requests[0].tool_args_redacted["password"] == "***"
    assert transport.requests[0].tool_args_redacted["user"] == "bob"


def test_metadata_carried():
    transport = InProcessApprovalTransport()
    gate = HITLGate([rule(r"^rm$", audit_only=True)], transport)
    verdict = gate.evaluate("rm", {}, metadata={"engagement": "test-op"})
    assert verdict.request is not None
    assert verdict.request.metadata["engagement"] == "test-op"


# -- file transport -----------------------------------------------------------------


def test_file_transport_round_trip(tmp_path: Path):
    transport = FileApprovalTransport(tmp_path, poll_seconds=0.01)
    gate = HITLGate([rule(r"^rm$")], transport)

    def operator():
        deadline = time.monotonic() + 5
        wake = threading.Event()
        while time.monotonic() < deadline and not transport.requests_path.exists():
            wake.wait(0.005)
        lines = transport.requests_path.read_text(encoding="utf-8").splitlines()
        req = json.loads(lines[0])
        transport.post_decision(
            ApprovalDecision(request_id=req["request_id"], action="deny", operator_note="no")
        )

    threading.Thread(target=operator).start()
    verdict = gate.evaluate("rm", {"path": "/etc"})
    assert verdict.outcome == "deny"
    assert verdict.decision is not None
    assert verdict.decision.operator_note == "no"


def test_file_transport_corrupt_decisions_tolerated(tmp_path: Path):
    transport = FileApprovalTransport(tmp_path, poll_seconds=0.01)
    transport.decisions_path.write_text(
        'garbage\n{"request_id": "x", "action": "invalid-action"}\n[1,2]\n'
        '{"request_id": "x", "action": "allow"}\n',
        encoding="utf-8",
    )
    decisions = transport._read_decisions()
    assert decisions["x"].action == "allow"


def test_file_transport_missing_decisions_file(tmp_path: Path):
    transport = FileApprovalTransport(tmp_path)
    assert transport._read_decisions() == {}


def test_file_transport_unreadable_decisions(tmp_path: Path, monkeypatch):
    transport = FileApprovalTransport(tmp_path)
    transport.decisions_path.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(Path, "read_text", lambda *a, **k: (_ for _ in ()).throw(OSError("x")))
    assert transport._read_decisions() == {}


def test_file_transport_blank_lines_skipped(tmp_path: Path):
    transport = FileApprovalTransport(tmp_path)
    transport.decisions_path.write_text(
        '\n{"request_id": "x", "action": "deny"}\n\n', encoding="utf-8"
    )
    assert "x" in transport._read_decisions()


def test_decision_from_dict_defaults():
    decision = ApprovalDecision.from_dict({"request_id": "x", "action": "allow"})
    assert decision.operator_note == ""
    assert decision.decided_at == 0.0


def test_file_transport_timeout(tmp_path: Path):
    transport = FileApprovalTransport(tmp_path, poll_seconds=0.01)
    assert transport.wait_for_decision("never-comes", timeout=0.05) is None
