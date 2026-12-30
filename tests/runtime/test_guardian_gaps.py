"""Gap coverage for guardian.py: regex safety, kill-switch, yaml/json loaders."""

from __future__ import annotations

import pytest

from runtime.guardian import (
    _MISSING,
    ActionRequest,
    DecisionStatus,
    GuardConfig,
    Guardian,
    KillSwitchRule,
    _safe_regex_search,
    invoke,
)
from runtime.safe_regex import _COMPILED_CACHE, _MAX_CACHE_SIZE


class TestSafeRegex:
    """Guardian's regex wrapper, post safe_regex adoption.

    The compile cache now lives in ``runtime.safe_regex`` keyed by
    ``(pattern, flags)`` tuples, and timeout enforcement is the regex
    package's hard C-level timeout — no SIGALRM platform branching exists
    anymore, so the old unix/windows path tests were replaced by real
    timeout-behavior coverage.
    """

    def test_too_long_pattern(self):
        assert _safe_regex_search("a" * 10_000, "x") is False

    def test_too_long_input(self):
        assert _safe_regex_search("a", "x" * 200_000) is False

    def test_bad_pattern(self):
        assert _safe_regex_search("([", "x") is False

    def test_match_and_cache(self):
        _COMPILED_CACHE.clear()
        assert _safe_regex_search(r"\d+", "abc123") is True
        assert _safe_regex_search(r"\d+", "abc") is False
        assert (r"\d+", 0) in _COMPILED_CACHE

    def test_cache_eviction(self):
        _COMPILED_CACHE.clear()
        for i in range(_MAX_CACHE_SIZE + 5):
            _safe_regex_search(f"pat{i}", "x")
        assert len(_COMPILED_CACHE) <= _MAX_CACHE_SIZE

    def test_catastrophic_pattern_is_bounded(self):
        # The behavior the whole adoption exists for: a textbook ReDoS
        # pattern completes in bounded time on EVERY platform (no signals),
        # reported as no-match rather than hanging the guardian.
        import time

        start = time.perf_counter()
        result = _safe_regex_search(r"(a+)+$", "a" * 30 + "!")
        elapsed = time.perf_counter() - start
        assert result is False
        assert elapsed < 5.0  # unprotected stdlib re would hang for aeons

    def test_plain_match_still_works(self):
        assert _safe_regex_search("abc", "xabc") is True


class TestMissingSentinel:
    def test_falsy(self):
        assert bool(_MISSING) is False

    def test_repr(self):
        assert repr(_MISSING) == "_MISSING"

    def test_missing_never_eq(self):
        g = Guardian([{"name": "r", "predicate": {"key": "no.such", "op": "eq", "value": 1},
                       "decision": "deny"}])
        d = g.authorize(ActionRequest(tool="T", attributes={}))
        assert d.status == DecisionStatus.ALLOW  # no match -> default


class TestLoaders:
    def test_yaml_missing_file(self, tmp_path):
        with pytest.raises(ValueError):
            Guardian.from_yaml(tmp_path / "none.yaml")

    def test_yaml_bad_rules(self, tmp_path):
        f = tmp_path / "g.yaml"
        f.write_text("rules: {not: a list}")
        with pytest.raises(ValueError):
            Guardian.from_yaml(f)

    def test_json_missing_file(self, tmp_path):
        with pytest.raises(ValueError):
            Guardian.from_json(tmp_path / "none.json")

    def test_json_bad_rules(self, tmp_path):
        f = tmp_path / "g.json"
        f.write_text('{"rules": "nope"}')
        with pytest.raises(ValueError):
            Guardian.from_json(f)


def test_disabled_rule_is_skipped():
    g = Guardian([{"name": "disabled-rule", "decision": "deny"}])
    g.disabled_rule_names.add("disabled-rule")
    decision = g.authorize(ActionRequest(tool="T", attributes={}))
    assert decision.status == DecisionStatus.ALLOW


class TestKillSwitch:
    def test_cost_ceiling(self):
        ks = KillSwitchRule("cost_ceiling", limit=10.0, pattern="")
        g = Guardian([], kill_switch_rules=[ks])
        d = g.authorize(ActionRequest(tool="T", attributes={"total_cost": 11.0}))
        assert d.status == DecisionStatus.DENY
        assert "kill_switch" in d.rule_name

    def test_file_touched(self):
        ks = KillSwitchRule("file_touched", limit=0, pattern="*.env")
        g = Guardian([], kill_switch_rules=[ks])
        d = g.authorize(ActionRequest(tool="T", attributes={"files_touched": ["x/.env"]}))
        assert d.status == DecisionStatus.DENY

    def test_tool_call_count(self):
        ks = KillSwitchRule("tool_call_count", limit=5, pattern="")
        g = Guardian([], kill_switch_rules=[ks])
        d = g.authorize(ActionRequest(tool="T", attributes={"tool_call_count": 5}))
        assert d.status == DecisionStatus.DENY

    def test_time_limit(self):
        ks = KillSwitchRule("time_limit", limit=60.0, pattern="")
        g = Guardian([], kill_switch_rules=[ks])
        d = g.authorize(ActionRequest(tool="T", attributes={"elapsed_seconds": 61.0}))
        assert d.status == DecisionStatus.DENY

    def test_not_triggered(self):
        ks = KillSwitchRule("cost_ceiling", limit=10.0, pattern="")
        g = Guardian([], kill_switch_rules=[ks])
        d = g.authorize(ActionRequest(tool="T", attributes={"total_cost": 1.0}))
        assert d.status == DecisionStatus.ALLOW

    def test_bad_context_fails_open(self):
        ks = KillSwitchRule("cost_ceiling", limit=10.0, pattern="")
        triggered, _ = ks.evaluate({"total_cost": "not-a-number"})
        assert triggered is False

    def test_files_not_list(self):
        ks = KillSwitchRule("file_touched", limit=0, pattern="*.env")
        triggered, _ = ks.evaluate({"files_touched": "notalist"})
        assert triggered is False


class TestDisabledRules:
    def test_disabled_rule_skipped(self):
        g = Guardian([
            {"name": "off", "decision": "deny"},
            {"name": "on", "decision": "allow"},
        ])
        g.disabled_rule_names.add("off")
        d = g.authorize(ActionRequest(tool="T", attributes={}))
        assert d.status == DecisionStatus.ALLOW
        assert d.rule_name == "on"


class TestInvokeArgs:
    def test_positional_args_mapped(self):
        seen = {}

        g = Guardian([{"name": "r", "tool": "fn",
                       "predicate": {"key": "path", "op": "eq", "value": "x"},
                       "decision": "deny"}])

        @invoke(g)
        def fn(path, mode="r"):
            seen["called"] = True
            return path

        import pytest as _pt

        from runtime.schemas import PolicyDeniedError
        with _pt.raises(PolicyDeniedError):
            fn("x")
        assert "called" not in seen
        assert fn("y") == "y"

    def test_async_positional_args(self):
        import asyncio

        g = Guardian([{"name": "r", "tool": "afn",
                       "predicate": {"key": "path", "op": "eq", "value": "x"},
                       "decision": "deny"}])

        @invoke(g)
        async def afn(path):
            return path

        import pytest as _pt

        from runtime.schemas import PolicyDeniedError
        with _pt.raises(PolicyDeniedError):
            asyncio.run(afn("x"))
        assert asyncio.run(afn("y")) == "y"


class TestRequireApproval:
    def test_error_approval(self):
        cfg = GuardConfig(on_evaluation_error=DecisionStatus.REQUIRE_APPROVAL)
        g = Guardian([{"name": "r", "predicate": {"key": "x", "op": "bad", "value": 1}}], cfg)
        d = g.authorize(ActionRequest(tool="T", attributes={}))
        assert d.status == DecisionStatus.REQUIRE_APPROVAL

    def test_error_allow_continues(self):
        cfg = GuardConfig(on_evaluation_error=DecisionStatus.ALLOW)
        g = Guardian([
            {"name": "bad", "predicate": {"key": "x", "op": "bad", "value": 1}},
            {"name": "ok", "decision": "deny"},
        ], cfg)
        d = g.authorize(ActionRequest(tool="T", attributes={}))
        assert d.status == DecisionStatus.DENY and d.rule_name == "ok"

    def test_invalid_decision_string(self):
        g = Guardian([{"name": "r", "decision": "bogus"}],
                     GuardConfig(on_evaluation_error=DecisionStatus.DENY))
        d = g.authorize(ActionRequest(tool="T", attributes={}))
        assert d.status == DecisionStatus.DENY
