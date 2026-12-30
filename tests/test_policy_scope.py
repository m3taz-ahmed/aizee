"""Tests for scoped policy rules and monotonic scoped approvals (gemini-cli adoption)."""

from __future__ import annotations

import pytest

from runtime.approval_cache import ApprovalCache, ApprovalScope
from runtime.policy import PolicyEngine, PolicyRule

# -- scoped policy rules ----------------------------------------------------------


def _write_policy(tmp_path, body: str) -> PolicyEngine:
    # PolicyEngine reads <os_root>/runtime/policies/, not a bare directory.
    policies = tmp_path / "runtime" / "policies"
    policies.mkdir(parents=True, exist_ok=True)
    (policies / "default.yaml").write_text(body, encoding="utf-8")
    return PolicyEngine(tmp_path)


def test_scoped_rule_applies_within_server(tmp_path) -> None:
    engine = _write_policy(tmp_path, """
default_action: deny
rules:
  - name: allow-write-on-alpha
    condition: "type == 'write'"
    action: allow
    server: alpha
""")
    result = engine.evaluate({"type": "write", "server": "alpha", "tool": "save"})
    assert result["decision"] == "allow"
    assert result["rule"] == "allow-write-on-alpha"


def test_scoped_rule_invisible_to_other_servers(tmp_path) -> None:
    # The core leak test: a permissive rule scoped to alpha must never
    # allow the same action on beta.
    engine = _write_policy(tmp_path, """
default_action: deny
rules:
  - name: allow-write-on-alpha
    condition: "type == 'write'"
    action: allow
    server: alpha
""")
    result = engine.evaluate({"type": "write", "server": "beta", "tool": "save"})
    assert result["decision"] == "deny"
    assert result["rule"] != "allow-write-on-alpha"


def test_tool_scoped_rule(tmp_path) -> None:
    engine = _write_policy(tmp_path, """
default_action: deny
rules:
  - name: allow-save-tool
    condition: "type == 'write'"
    action: allow
    tool: save
""")
    allowed = engine.evaluate({"type": "write", "server": "alpha", "tool": "save"})
    other = engine.evaluate({"type": "write", "server": "alpha", "tool": "delete"})
    assert allowed["decision"] == "allow"
    assert other["decision"] == "deny"


def test_unscoped_rule_covers_all(tmp_path) -> None:
    engine = _write_policy(tmp_path, """
default_action: deny
rules:
  - name: allow-reads
    condition: "type == 'read'"
    action: allow
""")
    assert engine.evaluate({"type": "read", "server": "anything"})["decision"] == "allow"


def test_scope_matches_unit() -> None:
    rule = PolicyRule(name="r", condition="True", action="allow", server="s1", tool="t1")
    assert rule.scope_matches({"server": "s1", "tool": "t1"}) is True
    assert rule.scope_matches({"server": "s1", "tool": "t2"}) is False
    assert rule.scope_matches({"server": "s2", "tool": "t1"}) is False
    unscoped = PolicyRule(name="r", condition="True", action="allow")
    assert unscoped.scope_matches({}) is True


def test_scope_requires_exact_match_not_substring(tmp_path) -> None:
    engine = _write_policy(tmp_path, """
default_action: deny
rules:
  - name: scoped
    condition: "type == 'write'"
    action: allow
    server: alpha
""")
    # "alpha2" and "alp" must not match the scope "alpha".
    assert engine.evaluate({"type": "write", "server": "alpha2"})["decision"] == "deny"
    assert engine.evaluate({"type": "write", "server": "alp"})["decision"] == "deny"


# -- monotonic scoped approvals ---------------------------------------------------

MCP_ACTION = {"type": "mcp", "server": "alpha", "tool": "write_file", "args": {"path": "/x"}}


def test_exact_approval_default() -> None:
    cache = ApprovalCache()
    cache.approve(MCP_ACTION)
    assert cache.is_approved(dict(MCP_ACTION)) is True
    changed = dict(MCP_ACTION, args={"path": "/y"})
    assert cache.is_approved(changed) is False


def test_tool_scope_covers_any_args() -> None:
    cache = ApprovalCache()
    cache.approve(MCP_ACTION, scope=ApprovalScope.TOOL)
    assert cache.is_approved(dict(MCP_ACTION, args={"path": "/anything"})) is True


def test_tool_scope_does_not_cross_tools() -> None:
    cache = ApprovalCache()
    cache.approve(MCP_ACTION, scope=ApprovalScope.TOOL)
    other_tool = dict(MCP_ACTION, tool="delete_file")
    assert cache.is_approved(other_tool) is False


def test_tool_scope_does_not_cross_servers() -> None:
    cache = ApprovalCache()
    cache.approve(MCP_ACTION, scope=ApprovalScope.TOOL)
    other_server = dict(MCP_ACTION, server="beta")
    assert cache.is_approved(other_server) is False


def test_server_scope_covers_all_tools() -> None:
    cache = ApprovalCache()
    cache.approve(MCP_ACTION, scope=ApprovalScope.SERVER)
    assert cache.is_approved(dict(MCP_ACTION, tool="anything_else")) is True
    assert cache.is_approved(dict(MCP_ACTION, server="beta")) is False


def test_tool_scope_requires_tool_key() -> None:
    cache = ApprovalCache()
    with pytest.raises(ValueError, match="tool"):
        cache.approve({"type": "exec"}, scope=ApprovalScope.TOOL)


def test_server_scope_requires_server_key() -> None:
    cache = ApprovalCache()
    with pytest.raises(ValueError, match="server"):
        cache.approve({"type": "exec", "tool": "x"}, scope=ApprovalScope.SERVER)


def test_monotonic_widening_subsumption() -> None:
    # The invariant: once any broader approval exists, narrower checks never
    # regress. Exact-then-tool: the exact approval remains covered AND new
    # args are covered. Widening never re-prompts.
    cache = ApprovalCache()
    cache.approve(MCP_ACTION)
    assert cache.is_approved(MCP_ACTION) is True
    cache.approve(MCP_ACTION, scope=ApprovalScope.TOOL)
    assert cache.is_approved(MCP_ACTION) is True
    assert cache.is_approved(dict(MCP_ACTION, args={"path": "/new"})) is True
    cache.approve(MCP_ACTION, scope=ApprovalScope.SERVER)
    assert cache.is_approved(dict(MCP_ACTION, tool="any_tool")) is True


def test_no_unapprove_api_by_construction() -> None:
    # Monotonic by design: the public surface has no revocation method
    # besides session-terminal clear().
    assert not hasattr(ApprovalCache, "unapprove")
    assert not hasattr(ApprovalCache, "revoke")


def test_clear_wipes_all_scopes() -> None:
    cache = ApprovalCache()
    cache.approve(MCP_ACTION, scope=ApprovalScope.SERVER)
    cache.approve(MCP_ACTION, scope=ApprovalScope.TOOL)
    cache.approve(MCP_ACTION)
    cache.clear()
    assert cache.is_approved(MCP_ACTION) is False
    assert cache.is_approved(dict(MCP_ACTION, tool="other")) is False


def test_unscoped_non_server_action_not_server_approved() -> None:
    # An action with no server key can never match a server-scope approval.
    cache = ApprovalCache()
    cache.approve(MCP_ACTION, scope=ApprovalScope.SERVER)
    assert cache.is_approved({"type": "mcp", "tool": "write_file"}) is False
