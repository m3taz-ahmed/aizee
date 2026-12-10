"""Tests for dashboard settings -> runtime override wiring.

Verifies that apply_settings_to_kernel() actually applies each settings
section onto the live kernel components (budget, guardian, mcp_firewall,
policy, loop_detector, injection_defense, persona, audit, telemetry).

FAST tier - no MCP, no model loading, no network.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from runtime.settings import (
    clear_settings_cache,
    get_settings_manager,
)


@pytest.fixture
def tmp_root(tmp_path: Path) -> Path:
    """Temp OS root with state/ + a minimal MCP config.json."""
    (tmp_path / "state").mkdir()
    mcp_config = tmp_path / "aizee_mcp" / "config.json"
    mcp_config.parent.mkdir()
    mcp_config.write_text(
        json.dumps({"mcpServers": {"aizee": {}}}),
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture(autouse=True)
def _reset_caches():
    clear_settings_cache()
    yield
    clear_settings_cache()


def _make_kernel(tmp_root: Path) -> Any:
    """Create a real Kernel for testing (with settings overrides applied)."""
    from runtime.kernel import Kernel

    return Kernel(root=tmp_root, project_root=tmp_root)


class TestBudgetOverride:
    def test_budget_max_tokens_applied(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("budget", {"global": {"max_tokens": 999_999}})
        kernel = _make_kernel(tmp_root)
        assert kernel.budget.budgets["global"].max_tokens == 999_999

    def test_budget_zero_means_unlimited(self, tmp_root: Path) -> None:
        """Legacy max_tokens=0 is normalized to BudgetManager's unlimited None."""
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("budget", {"global": {"max_tokens": 0}})
        kernel = _make_kernel(tmp_root)
        assert kernel.budget.budgets["global"].max_tokens is None

    def test_budget_null_means_unlimited(self, tmp_root: Path) -> None:
        """Explicit null is the dashboard's machine-readable unlimited value."""
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("budget", {"global": {"max_cost_usd": None}})
        kernel = _make_kernel(tmp_root)
        assert kernel.budget.budgets["global"].max_cost_usd is None

    def test_budget_missing_numeric_key_does_not_remove_limit(self, tmp_root: Path) -> None:
        """Partial updates only touch the keys they explicitly include."""
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("budget", {"global": {"on_exceed": "warn"}})
        kernel = _make_kernel(tmp_root)
        assert kernel.budget.budgets["global"].max_tokens == 1_000_000

    def test_budget_on_exceed_applied(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("budget", {"session": {"on_exceed": "warn"}})
        kernel = _make_kernel(tmp_root)
        assert kernel.budget.budgets["session"].on_exceed == "warn"


class TestGuardianOverride:
    def test_guardian_default_decision_applied(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("guardian", {"default_decision": "deny"})
        kernel = _make_kernel(tmp_root)
        from runtime.enums import Decision
        assert kernel.guardian.config.default_decision == Decision.DENY

    def test_guardian_on_error_applied(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("guardian", {"on_evaluation_error": "allow"})
        kernel = _make_kernel(tmp_root)
        from runtime.enums import Decision
        assert kernel.guardian.config.on_evaluation_error == Decision.ALLOW


class TestFirewallOverride:
    def test_firewall_catch_all_applied(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("mcp_firewall", {"catch_all_action": "deny"})
        kernel = _make_kernel(tmp_root)
        from runtime.mcp_firewall import FirewallAction
        assert kernel.mcp_firewall.default_action == FirewallAction.DENY


class TestPolicyOverride:
    def test_policy_default_action_applied(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("policy", {"default_action": "allow"})
        kernel = _make_kernel(tmp_root)
        assert kernel.policy.default_action == "allow"


class TestLoopDetectorOverride:
    def test_loop_detector_window_applied(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("loop_detector", {"window": 50, "threshold": 10})
        kernel = _make_kernel(tmp_root)
        assert kernel.loop_detector.window == 50
        assert kernel.loop_detector.threshold == 10


class TestInjectionDefenseOverride:
    def test_block_threshold_applied(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("injection_defense", {"block_threshold": 20, "suspicious_threshold": 8})
        kernel = _make_kernel(tmp_root)
        assert kernel.injection_detector.block_threshold == 20
        assert kernel.injection_detector.suspicious_threshold == 8


class TestPersonaOverride:
    def test_persona_default_applied(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("persona", {"default": "DEV"})
        kernel = _make_kernel(tmp_root)
        assert kernel.persona.default == "DEV"

    def test_persona_multi_applied(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("persona", {"multi": False})
        kernel = _make_kernel(tmp_root)
        assert kernel.persona.multi is False


class TestAuditOverride:
    def test_audit_retention_applied(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("audit", {"retention_days": 90})
        kernel = _make_kernel(tmp_root)
        assert kernel.audit.retention_days == 90


class TestTelemetryOverride:
    def test_telemetry_enabled_applied(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("telemetry", {"enabled": False, "sse_interval": 10})
        kernel = _make_kernel(tmp_root)
        assert kernel.telemetry.enabled is False
        assert kernel.telemetry.sse_interval == 10


class TestReapplyOnReload:
    def test_settings_change_picked_up_on_new_kernel(self, tmp_root: Path) -> None:
        """A new Kernel after settings change picks up the new values."""
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        kernel1 = _make_kernel(tmp_root)
        assert kernel1.policy.default_action == "ask"  # default
        sm.update_section("policy", {"default_action": "deny"})
        # Simulate dashboard restart: reload settings + new kernel
        from runtime.settings import reload_settings_manager
        reload_settings_manager(tmp_root)
        kernel2 = _make_kernel(tmp_root)
        assert kernel2.policy.default_action == "deny"


# --- Behavioral enforcement tests: the toggle must actually DO something ---


class TestGuardianKillSwitchBehavior:
    def test_kill_switch_rule_created_from_settings(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("guardian", {"kill_switch": {"cost_ceiling": 0.5}})
        kernel = _make_kernel(tmp_root)
        rules = kernel.guardian.settings_kill_switch_rules
        assert len(rules) == 1
        assert rules[0].rule_type == "cost_ceiling"
        assert rules[0].limit == 0.5

    def test_kill_switch_zero_disables_type(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("guardian", {"kill_switch": {"cost_ceiling": 0, "tool_call_count": 0}})
        kernel = _make_kernel(tmp_root)
        assert kernel.guardian.settings_kill_switch_rules == []

    def test_cost_ceiling_rule_triggers_behaviorally(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("guardian", {"kill_switch": {"cost_ceiling": 0.5}})
        kernel = _make_kernel(tmp_root)
        rule = kernel.guardian.settings_kill_switch_rules[0]
        triggered, reason = rule.evaluate({"total_cost": 1.0})
        assert triggered is True
        assert "ceiling" in reason
        triggered_below, _ = rule.evaluate({"total_cost": 0.1})
        assert triggered_below is False

    def test_file_touched_count_rule_triggers(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("guardian", {"kill_switch": {"file_touched_count": 2}})
        kernel = _make_kernel(tmp_root)
        rule = kernel.guardian.settings_kill_switch_rules[0]
        assert rule.rule_type == "file_touched_count"
        triggered, _ = rule.evaluate({"files_touched": ["a.py", "b.py"]})
        assert triggered is True
        not_triggered, _ = rule.evaluate({"files_touched": ["a.py"]})
        assert not_triggered is False

    def test_disabled_rule_names_collected(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("guardian", {"rules": {"some_rule": {"enabled": False}, "other": {"enabled": True}}})
        kernel = _make_kernel(tmp_root)
        assert "some_rule" in kernel.guardian.disabled_rule_names
        assert "other" not in kernel.guardian.disabled_rule_names

    def test_firewall_disabled_rule_names_collected(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("mcp_firewall", {"rules": {"fw_rule": {"enabled": False}}})
        kernel = _make_kernel(tmp_root)
        assert "fw_rule" in kernel.mcp_firewall.disabled_rule_names


class TestTelemetryBehavior:
    def test_disabled_collector_writes_nothing(self, tmp_root: Path) -> None:
        from runtime.telemetry import TelemetryCollector
        tc = TelemetryCollector(tmp_root)
        tc.enabled = False
        tc.record("action", "test_action", "ok")
        log = tmp_root / "state" / "telemetry.jsonl"
        assert not log.exists() or log.read_text(encoding="utf-8").strip() == ""

    def test_enabled_collector_writes_event(self, tmp_root: Path) -> None:
        from runtime.telemetry import TelemetryCollector
        tc = TelemetryCollector(tmp_root)
        tc.enabled = True
        tc.record("action", "test_action", "ok")
        log = tmp_root / "state" / "telemetry.jsonl"
        content = log.read_text(encoding="utf-8")
        assert "test_action" in content

    def test_settings_toggle_reaches_kernel_collector(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("telemetry", {"enabled": False})
        kernel = _make_kernel(tmp_root)
        assert kernel.telemetry.enabled is False
        kernel.telemetry.record("action", "should_not_persist", "ok")
        log = tmp_root / "state" / "telemetry.jsonl"
        assert not log.exists() or "should_not_persist" not in log.read_text(encoding="utf-8")


class TestMemorySettingsGate:
    def test_vector_search_flag_false_when_disabled(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("memory", {"vector_search": False, "decay_enabled": False})
        from memory.store import MemoryStore
        store = MemoryStore(tmp_root)
        try:
            assert store.vector_active() is False
            assert store.decay_active() is False
        finally:
            store.close()

    def test_vector_search_defaults_true(self, tmp_root: Path) -> None:
        get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        from memory.store import MemoryStore
        store = MemoryStore(tmp_root)
        try:
            # vector_active() also requires the sqlite-vec backend, which may
            # be absent in CI - assert the settings layer itself instead.
            assert store._memory_flag("vector_search", True) is True
            assert store.decay_active() is True
        finally:
            store.close()


class TestPersonaBehavior:
    def test_multi_false_clamps_to_single_persona(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("persona", {"multi": False})
        kernel = _make_kernel(tmp_root)
        text = "security audit the authentication flow and design the marketing page and deploy kubernetes"
        result = kernel.persona.detect_multiple(text)
        assert len(result["personas"]) == 1

    def test_autoload_lords_false_yields_no_lords(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("persona", {"autoload_lords": False})
        kernel = _make_kernel(tmp_root)
        text = "security audit the authentication flow and review the code architecture"
        result = kernel.persona.detect_multiple(text)
        assert result["lords"] == []


class TestInjectionEnforcementMap:
    def test_toggle_map_stored_on_kernel(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("injection_defense", {"taint_enforcement": False, "agent_baseline": False})
        kernel = _make_kernel(tmp_root)
        inj = getattr(kernel, "_settings_injection", {})
        assert inj.get("taint_enforcement") is False
        assert inj.get("agent_baseline") is False

    def test_untrusted_boundary_toggle_reaches_sanitizer(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("injection_defense", {"untrusted_boundary": False})
        kernel = _make_kernel(tmp_root)
        assert kernel.tool_output_sanitizer.boundary_enabled is False

    def test_semantic_jailbreak_toggle_reaches_detector(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("injection_defense", {"semantic_jailbreak": False})
        kernel = _make_kernel(tmp_root)
        assert kernel.injection_detector.semantic_jailbreak_enabled is False

    def test_gateway_sync_failure_is_fail_soft(self, tmp_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        import runtime.agent_gateway as gateway

        monkeypatch.setattr(
            gateway,
            "configure_shared_detector",
            lambda **_kw: (_ for _ in ()).throw(RuntimeError("gateway unavailable")),
        )
        kernel = _make_kernel(tmp_root)
        assert kernel is not None


class TestDesignToggleStorage:
    def test_design_settings_stored_on_kernel(self, tmp_root: Path) -> None:
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("design", {"slop_verifier": False, "library_autoload": False})
        kernel = _make_kernel(tmp_root)
        design = getattr(kernel, "_settings_design", {})
        assert design.get("slop_verifier") is False
        assert design.get("library_autoload") is False


class TestAuditEnvPrecedence:
    def test_env_var_beats_settings(self, tmp_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("AIZEE_AUDIT_RETENTION_DAYS", "30")
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("audit", {"retention_days": 90})
        kernel = _make_kernel(tmp_root)
        assert kernel.audit.retention_days == 30

    def test_settings_apply_when_env_absent(self, tmp_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("AIZEE_AUDIT_RETENTION_DAYS", raising=False)
        sm = get_settings_manager(tmp_root, tmp_root / "aizee_mcp" / "config.json")
        sm.update_section("audit", {"retention_days": 90})
        kernel = _make_kernel(tmp_root)
        assert kernel.audit.retention_days == 90
