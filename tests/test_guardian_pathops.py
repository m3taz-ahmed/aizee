"""Tests for guardian path-aware predicate ops and kill-switch case semantics (P0)."""

from __future__ import annotations

import sys

from runtime.guardian import ActionRequest, DecisionStatus, Guardian, KillSwitchRule


def _guardian_with(predicate: dict) -> Guardian:
    return Guardian(
        rules=[{"name": "r1", "tool": "exec", "predicate": predicate, "decision": "deny"}]
    )


def test_path_eq_matches_windows_case_variant() -> None:
    g = _guardian_with({"key": "path", "op": "path_eq", "value": "C:/secret/x.txt"})
    req = ActionRequest(tool="exec", attributes={"path": "c:\\secret\\X.txt"})
    decision = g.authorize(req)
    assert decision.status is DecisionStatus.DENY
    assert decision.rule_name == "r1"


def test_path_eq_rejects_different_path() -> None:
    g = _guardian_with({"key": "path", "op": "path_eq", "value": "C:/secret/x.txt"})
    req = ActionRequest(tool="exec", attributes={"path": "C:/other/y.txt"})
    decision = g.authorize(req)
    assert decision.status is not DecisionStatus.DENY or decision.rule_name != "r1"


def test_path_eq_missing_attribute_fails_closed() -> None:
    g = _guardian_with({"key": "path", "op": "path_eq", "value": "C:/secret/x.txt"})
    req = ActionRequest(tool="exec", attributes={})
    decision = g.authorize(req)
    assert decision.rule_name != "r1"


def test_path_glob_matches_windows_case_and_separator() -> None:
    g = _guardian_with({"key": "path", "op": "path_glob", "value": "C:/secret/*"})
    req = ActionRequest(tool="exec", attributes={"path": "c:\\SECRET\\deep.txt"})
    decision = g.authorize(req)
    assert decision.status is DecisionStatus.DENY


def test_path_glob_no_match() -> None:
    g = _guardian_with({"key": "path", "op": "path_glob", "value": "C:/secret/*"})
    req = ActionRequest(tool="exec", attributes={"path": "C:/public/x.txt"})
    decision = g.authorize(req)
    assert decision.rule_name != "r1"


def test_path_glob_missing_attribute_fails_closed() -> None:
    g = _guardian_with({"key": "path", "op": "path_glob", "value": "C:/secret/*"})
    req = ActionRequest(tool="exec", attributes={"other": "x"})
    decision = g.authorize(req)
    assert decision.rule_name != "r1"


def test_kill_switch_windows_case_bypass_closed(monkeypatch) -> None:
    # The P0 hole: on a Windows host a "protected/*" kill-switch pattern was
    # bypassed by "PROTECTED\\secret.key" case+separator variants. With
    # pathnorm the host-default case semantics apply on win32.
    monkeypatch.setattr(sys, "platform", "win32")
    rule = KillSwitchRule(rule_type="file_touched", pattern="protected/*")
    triggered, reason = rule.evaluate({"files_touched": ["PROTECTED\\secret.key"]})
    assert triggered is True
    assert "secret.key" in reason


def test_kill_switch_linux_stays_case_sensitive(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    rule = KillSwitchRule(rule_type="file_touched", pattern="protected/*")
    triggered, _ = rule.evaluate({"files_touched": ["PROTECTED/secret.key"]})
    assert triggered is False


def test_kill_switch_drive_shaped_always_insensitive(monkeypatch) -> None:
    # Windows-shaped paths fold case even when the host is Linux, because
    # they can only ever name a Windows volume.
    monkeypatch.setattr(sys, "platform", "linux")
    rule = KillSwitchRule(rule_type="file_touched", pattern="C:/protected/*")
    triggered, _ = rule.evaluate({"files_touched": ["c:\\PROTECTED\\x.pem"]})
    assert triggered is True
