"""Tests for cache-aware cost accounting and its budget/gateway integration."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from runtime.budget import Budget, BudgetManager
from runtime.budget_advanced import ModelCostOptimizer
from runtime.cost_accounting import compute_cost, normalize_model_key, pricing_for, rates_for

pytestmark = pytest.mark.mcp


class TestRatesFor:
    def test_anthropic(self) -> None:
        rates = rates_for("anthropic")
        assert rates.read_multiplier == 0.1
        assert rates.write_multiplier == 1.25
        assert rates.input_includes_cached is False

    def test_openai(self) -> None:
        rates = rates_for("openai")
        assert rates.read_multiplier == 0.5
        assert rates.input_includes_cached is True

    def test_unknown_is_conservative(self) -> None:
        rates = rates_for("some-proxy")
        assert rates.read_multiplier == 1.0
        assert rates.write_multiplier == 1.0

    def test_case_and_whitespace_insensitive(self) -> None:
        assert rates_for("  Anthropic ").read_multiplier == 0.1


class TestComputeCost:
    def test_anthropic_disjoint_buckets(self) -> None:
        # claude-3.5-sonnet pricing: $3 in / $15 out per MTok.
        cost = compute_cost(
            3.0, 15.0,
            input_tokens=1_000_000, output_tokens=100_000,
            cache_read_tokens=500_000, cache_write_tokens=200_000,
            kind="anthropic",
        )
        assert cost.input_cost == pytest.approx(3.0)
        assert cost.cache_read_cost == pytest.approx(500_000 / 1e6 * 3.0 * 0.1)
        assert cost.cache_write_cost == pytest.approx(200_000 / 1e6 * 3.0 * 1.25)
        assert cost.output_cost == pytest.approx(1.5)
        assert cost.total == pytest.approx(3.0 + 0.15 + 0.75 + 1.5)

    def test_openai_inclusive_cache_subset(self) -> None:
        cost = compute_cost(
            2.5, 10.0,
            input_tokens=1_000_000, output_tokens=0,
            cache_read_tokens=400_000,
            kind="openai",
        )
        # fresh = 600k full price + 400k at half price
        assert cost.fresh_input_tokens == 600_000
        assert cost.input_cost == pytest.approx(600_000 / 1e6 * 2.5)
        assert cost.cache_read_cost == pytest.approx(400_000 / 1e6 * 2.5 * 0.5)

    def test_openai_cached_exceeding_input_clamps(self) -> None:
        cost = compute_cost(
            2.5, 10.0, input_tokens=100, output_tokens=0,
            cache_read_tokens=500, kind="openai",
        )
        assert cost.fresh_input_tokens == 0

    def test_unknown_kind_charges_full_price(self) -> None:
        cost = compute_cost(
            3.0, 15.0, input_tokens=1000, output_tokens=0,
            cache_read_tokens=1000, cache_write_tokens=1000, kind="mystery",
        )
        assert cost.cache_read_cost == pytest.approx(1000 / 1e6 * 3.0)
        assert cost.cache_write_cost == pytest.approx(1000 / 1e6 * 3.0)

    def test_negative_tokens_clamped(self) -> None:
        cost = compute_cost(
            3.0, 15.0, input_tokens=-5, output_tokens=-5,
            cache_read_tokens=-5, cache_write_tokens=-5,
        )
        assert cost.total == 0.0

    def test_zero_usage_zero_cost(self) -> None:
        assert compute_cost(3.0, 15.0, input_tokens=0, output_tokens=0).total == 0.0

    def test_to_dict_rounds(self) -> None:
        cost = compute_cost(3.0, 15.0, input_tokens=1, output_tokens=1)
        out = cost.to_dict()
        assert out["total"] == round(cost.total, 8)
        assert out["fresh_input_tokens"] == 1


class TestPricingFor:
    def test_exact_hit(self) -> None:
        assert pricing_for("gpt-4o", {"gpt-4o": (2.5, 10.0)}) == (2.5, 10.0)

    def test_date_suffix_stripped(self) -> None:
        table = {"claude-3.5-sonnet": (3.0, 15.0)}
        assert pricing_for("claude-3-5-sonnet-20241022", table) == (3.0, 15.0)

    def test_dashed_date_suffix_stripped(self) -> None:
        table = {"gpt-4o": (2.5, 10.0)}
        assert pricing_for("gpt-4o-2024-08-06", table) == (2.5, 10.0)

    def test_case_insensitive(self) -> None:
        assert pricing_for("GPT-4O", {"gpt-4o": (2.5, 10.0)}) == (2.5, 10.0)

    def test_unknown_returns_none(self) -> None:
        assert pricing_for("local-llama-custom", {"gpt-4o": (2.5, 10.0)}) is None

    def test_empty_model_returns_none(self) -> None:
        assert pricing_for("", {"gpt-4o": (2.5, 10.0)}) is None

    def test_normalize_key(self) -> None:
        assert normalize_model_key("Claude-3.5-Sonnet-20241022") == "claude-3-5-sonnet"


class TestOptimizerCacheAwareness:
    def test_cache_read_lowers_cost(self) -> None:
        opt = ModelCostOptimizer()
        plain = opt._cost_per_call("claude-3.5-sonnet", 100_000, 10_000)
        cached = opt._cost_per_call("claude-3.5-sonnet", 100_000, 10_000, cache_read_tokens=100_000)
        # anthropic semantics: input is fresh either way; cache reads are extra-cheap additions,
        # so same-input calls cost less than treating those reads as full-price input
        full_price = (100_000 / 1e6) * 3.0 + (10_000 / 1e6) * 15.0 + (100_000 / 1e6) * 3.0
        assert plain == pytest.approx((100_000 / 1e6) * 3.0 + (10_000 / 1e6) * 15.0)
        assert cached < full_price

    def test_cache_write_adds_premium(self) -> None:
        opt = ModelCostOptimizer()
        plain = opt._cost_per_call("claude-3.5-sonnet", 100_000, 10_000)
        written = opt._cost_per_call("claude-3.5-sonnet", 100_000, 10_000, cache_write_tokens=100_000)
        assert written > plain

    def test_default_args_match_legacy_formula(self) -> None:
        opt = ModelCostOptimizer()
        cost = opt._cost_per_call("gpt-4o", 1000, 500)
        assert cost == pytest.approx((1000 / 1e6) * 2.5 + (500 / 1e6) * 10.0)


class TestRecordUsage:
    def _manager(self, tmp_path: Path) -> BudgetManager:
        return BudgetManager(tmp_path)

    def test_records_into_scope(self, tmp_path: Path) -> None:
        mgr = self._manager(tmp_path)
        mgr.record_usage("session", tokens=0, cost=0.42, calls=0)
        assert mgr.usage["session"]["cost"] == pytest.approx(0.42)
        assert mgr.usage["session"]["tokens"] == 0

    def test_accumulates(self, tmp_path: Path) -> None:
        mgr = self._manager(tmp_path)
        mgr.record_usage("session", cost=0.1)
        mgr.record_usage("session", cost=0.2)
        assert mgr.usage["session"]["cost"] == pytest.approx(0.3)

    def test_unknown_scope_noop(self, tmp_path: Path) -> None:
        mgr = self._manager(tmp_path)
        mgr.record_usage("nonexistent-scope", cost=1.0)
        assert "nonexistent-scope" not in mgr.usage or mgr.usage.get("nonexistent-scope", {}).get("cost", 0) == 0

    def test_negative_values_clamped(self, tmp_path: Path) -> None:
        mgr = self._manager(tmp_path)
        mgr.record_usage("session", tokens=-10, cost=-1.0, calls=-1)
        assert mgr.usage["session"]["cost"] == 0
        assert mgr.usage["session"]["tokens"] == 0

    def test_records_even_when_budget_exceeded(self, tmp_path: Path) -> None:
        mgr = self._manager(tmp_path)
        mgr.budgets["session"] = Budget(max_tokens=1, max_cost_usd=0.01, period="daily", on_exceed="block")
        # check() would block and refuse to record; record_usage still accounts.
        blocked = mgr.check("session", tokens=999999, cost=999.0)
        assert blocked["ok"] is False
        mgr.record_usage("session", cost=5.0)
        assert mgr.usage["session"]["cost"] == pytest.approx(5.0)


class TestGatewayCostWiring:
    def _server(self, monkeypatch: pytest.MonkeyPatch, kernel: object,
                forward_ret: tuple, provider_kind: str = "anthropic") -> tuple[int, object]:
        import threading
        from http.server import ThreadingHTTPServer

        import runtime.gateway_proxy as gp

        cfg = gp.GatewayConfig(providers=(gp.Provider(name="a", base_url="http://x", kind=provider_kind),))
        monkeypatch.setattr(gp, "forward", lambda *a, **k: forward_ret)
        handler = gp.make_handler(cfg, kernel)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv.server_address[1], srv

    def _post(self, port: int, payload: dict) -> int:
        import urllib.error
        import urllib.request

        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/messages", data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5):
                return 200
        except urllib.error.HTTPError as e:
            return e.code

    def _kernel(self, tmp_path: Path) -> object:
        kernel = MagicMock()
        kernel.act.return_value = {"ok": True}
        kernel.root = tmp_path
        return kernel

    def test_priced_call_records_cost_and_charges_budget(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        usage = {"usage": {"input_tokens": 1_000_000, "output_tokens": 0,
                           "cache_read_input_tokens": 1_000_000}}
        body = json.dumps(usage).encode()
        kernel = self._kernel(tmp_path)
        port, srv = self._server(monkeypatch, kernel, forward_ret=(200, body, {}))
        try:
            self._post(port, {"model": "claude-3.5-sonnet", "messages": []})
        finally:
            srv.shutdown()
        # cost = 1M fresh * $3 + 1M read * $3 * 0.1 = 3.0 + 0.3
        kernel.budget.record_usage.assert_called_once_with("session", tokens=0, cost=pytest.approx(3.3), calls=0)
        from runtime.context_telemetry import ContextTelemetryStore

        store = ContextTelemetryStore(tmp_path / "state" / "context_telemetry.db")
        row = store.rows_since(1)[0]
        assert row["cost_priced"] == 1
        assert float(row["cost_usd"]) == pytest.approx(3.3)

    def test_unpriced_model_not_charged(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        body = json.dumps({"usage": {"input_tokens": 5000, "output_tokens": 100}}).encode()
        kernel = self._kernel(tmp_path)
        port, srv = self._server(monkeypatch, kernel, forward_ret=(200, body, {}))
        try:
            self._post(port, {"model": "my-local-llama", "messages": []})
        finally:
            srv.shutdown()
        kernel.budget.record_usage.assert_not_called()
        from runtime.context_telemetry import ContextTelemetryStore

        store = ContextTelemetryStore(tmp_path / "state" / "context_telemetry.db")
        row = store.rows_since(1)[0]
        assert row["cost_priced"] == 0
        assert float(row["cost_usd"]) == 0.0

    def test_actual_cost_unknown_provider_conservative(self) -> None:
        import runtime.gateway_proxy as gp
        from runtime.context_telemetry import Usage

        cfg = gp.GatewayConfig(providers=(gp.Provider(name="a", base_url="http://x"),))
        cost, priced = gp._actual_cost(
            cfg, "no-such-provider", {"model": "claude-3.5-sonnet"},
            Usage(input_tokens=1_000_000, output_tokens=0, cache_read_tokens=1_000_000),
        )
        assert priced is True
        # unknown kind: cache charged at full input price
        assert cost == pytest.approx(3.0 + 3.0)


class TestTelemetryCostColumns:
    def test_cost_roundtrip_and_summary(self, tmp_path: Path) -> None:
        from runtime.context_telemetry import ContextSizes, ContextTelemetryStore, Usage

        store = ContextTelemetryStore(tmp_path / "c.db")
        store.record(
            provider="p", model="m", tier="default", path="/v1/messages",
            outcome="ok", status=200,
            sizes=ContextSizes(system_bytes=10, messages_user_bytes=90),
            usage=Usage(input_tokens=100, output_tokens=10),
            cost_usd=0.005, cost_priced=True,
        )
        store.record(
            provider="p", model="m", tier="default", path="/v1/messages",
            outcome="ok", status=200,
            sizes=ContextSizes(system_bytes=10, messages_user_bytes=90),
            usage=Usage(input_tokens=100, output_tokens=10),
        )
        summary = store.summary()
        entry = summary["by_provider_model"][0]
        assert entry["cost_usd"] == pytest.approx(0.005)
        assert entry["priced_calls"] == 1

    def test_existing_db_upgraded_with_cost_columns(self, tmp_path: Path) -> None:
        from runtime.context_telemetry import ContextSizes, ContextTelemetryStore, Usage

        db = tmp_path / "old.db"
        conn = sqlite3.connect(str(db))
        conn.execute(
            "CREATE TABLE llm_context ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, provider TEXT NOT NULL,"
            "model TEXT NOT NULL, tier TEXT NOT NULL, path TEXT NOT NULL, outcome TEXT NOT NULL,"
            "status INTEGER NOT NULL, system_bytes INTEGER NOT NULL, tools_bytes INTEGER NOT NULL,"
            "tool_count INTEGER NOT NULL, message_count INTEGER NOT NULL,"
            "messages_system_bytes INTEGER NOT NULL, messages_user_bytes INTEGER NOT NULL,"
            "messages_assistant_bytes INTEGER NOT NULL, messages_other_bytes INTEGER NOT NULL,"
            "last_message_bytes INTEGER NOT NULL, tool_result_bytes INTEGER NOT NULL,"
            "input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,"
            "cache_read_tokens INTEGER NOT NULL, cache_write_tokens INTEGER NOT NULL)"
        )
        conn.commit()
        conn.close()
        store = ContextTelemetryStore(db)
        ok = store.record(
            provider="p", model="m", tier="default", path="/v1/messages",
            outcome="ok", status=200, sizes=ContextSizes(), usage=Usage(),
            cost_usd=0.001, cost_priced=True,
        )
        assert ok is True
        row = store.rows_since(30)[0]
        assert float(row["cost_usd"]) == pytest.approx(0.001)
        assert int(row["cost_priced"]) == 1
