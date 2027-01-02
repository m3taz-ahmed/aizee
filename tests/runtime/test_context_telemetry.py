"""Tests for runtime.context_telemetry — size-only persistent LLM telemetry."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from runtime.context_telemetry import (
    ContextSizes,
    ContextTelemetryStore,
    Usage,
    _measure_messages,
    _measure_system,
    _percentile,
    _usage_from_dict,
    extract_usage,
    measure_payload_sizes,
    telemetry_enabled,
    wire_bytes,
)

pytestmark = pytest.mark.mcp


class TestTelemetryEnabled:
    def test_default_on(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("AIZEE_CONTEXT_TELEMETRY", raising=False)
        assert telemetry_enabled() is True

    @pytest.mark.parametrize("value", ["0", "false", "off", "no", "FALSE", " Off "])
    def test_disable_values(self, value: str) -> None:
        assert telemetry_enabled({"AIZEE_CONTEXT_TELEMETRY": value}) is False

    def test_other_values_keep_on(self) -> None:
        assert telemetry_enabled({"AIZEE_CONTEXT_TELEMETRY": "1"}) is True
        assert telemetry_enabled({"AIZEE_CONTEXT_TELEMETRY": "yes"}) is True


class TestWireBytes:
    def test_compact_deterministic(self) -> None:
        assert wire_bytes({"b": 1, "a": 2}) == len('{"a":2,"b":1}')

    def test_unicode_measured_as_utf8(self) -> None:
        assert wire_bytes("é") == len('"é"'.encode())


class TestMeasureSystem:
    def test_plain_string(self) -> None:
        assert _measure_system("hello") == 5

    def test_empty_string(self) -> None:
        assert _measure_system("") == 0

    def test_non_str_non_list(self) -> None:
        assert _measure_system(42) == 0
        assert _measure_system(None) == 0

    def test_block_list_text_and_other(self) -> None:
        system = [
            {"type": "text", "text": "abcde"},
            {"type": "image", "source": {"data": "x"}},
            "not-a-dict",
        ]
        text_part = 5
        other_part = wire_bytes({"type": "image", "source": {"data": "x"}})
        assert _measure_system(system) == text_part + other_part

    def test_block_with_empty_text_falls_back_to_wire(self) -> None:
        block = {"type": "text", "text": ""}
        assert _measure_system([block]) == wire_bytes(block)


class TestMeasureMessages:
    def test_not_a_list(self) -> None:
        out = _measure_messages("nope")
        assert out["count"] == 0

    def test_empty_list(self) -> None:
        assert _measure_messages([])["count"] == 0

    def test_role_buckets_and_last(self) -> None:
        messages = [
            {"role": "system", "content": "s"},
            {"role": "user", "content": "u"},
            {"role": "assistant", "content": "a"},
            {"role": "weird", "content": "o"},
        ]
        out = _measure_messages(messages)
        assert out["count"] == 4
        assert out["system"] == wire_bytes(messages[0])
        assert out["user"] == wire_bytes(messages[1])
        assert out["assistant"] == wire_bytes(messages[2])
        assert out["other"] == wire_bytes(messages[3])
        assert out["last"] == wire_bytes(messages[3])

    def test_non_dict_messages_skipped(self) -> None:
        out = _measure_messages(["raw", {"role": "user", "content": "x"}])
        assert out["count"] == 1

    def test_missing_role_goes_other(self) -> None:
        out = _measure_messages([{"content": "x"}])
        assert out["other"] == wire_bytes({"content": "x"})

    def test_tool_result_blocks_counted(self) -> None:
        block = {"type": "tool_result", "content": "big-output"}
        msg = {"role": "user", "content": [block, {"type": "text", "text": "t"}]}
        out = _measure_messages([msg])
        assert out["tool_result"] == wire_bytes(block)

    def test_openai_tool_role_counted(self) -> None:
        msg = {"role": "tool", "content": "output"}
        out = _measure_messages([msg])
        assert out["tool_result"] == wire_bytes(msg)

    def test_string_content_no_tool_result(self) -> None:
        out = _measure_messages([{"role": "user", "content": "plain"}])
        assert out["tool_result"] == 0


class TestMeasurePayload:
    def test_empty_payload(self) -> None:
        sizes = measure_payload_sizes({})
        assert sizes == ContextSizes()
        assert sizes.total_bytes == 0

    def test_full_anthropic_payload(self) -> None:
        payload = {
            "system": "sys",
            "messages": [{"role": "user", "content": "hi"}],
            "tools": [{"name": "t"}],
        }
        sizes = measure_payload_sizes(payload)
        assert sizes.system_bytes == 3
        assert sizes.tool_count == 1
        assert sizes.tools_bytes == wire_bytes(payload["tools"])
        assert sizes.messages_user_bytes == wire_bytes(payload["messages"][0])
        assert sizes.total_bytes == (
            sizes.system_bytes + sizes.tools_bytes + sizes.messages_user_bytes
        )

    def test_prompt_field_counts_as_other(self) -> None:
        sizes = measure_payload_sizes({"prompt": "abcde"})
        assert sizes.messages_other_bytes == 5

    def test_non_list_tools_ignored(self) -> None:
        sizes = measure_payload_sizes({"tools": "not-a-list"})
        assert sizes.tools_bytes == 0
        assert sizes.tool_count == 0

    def test_empty_tools_list(self) -> None:
        sizes = measure_payload_sizes({"tools": []})
        assert sizes.tools_bytes == 0
        assert sizes.tool_count == 0

    def test_unserializable_degrades_to_zeros(self) -> None:
        sizes = measure_payload_sizes({"messages": [{"role": "user", "content": object()}]})
        assert sizes == ContextSizes()


class TestUsageExtraction:
    def test_anthropic_shape(self) -> None:
        usage = _usage_from_dict({"usage": {
            "input_tokens": 100, "output_tokens": 20,
            "cache_read_input_tokens": 60, "cache_creation_input_tokens": 10,
        }})
        assert usage == Usage(input_tokens=100, output_tokens=20, cache_read_tokens=60, cache_write_tokens=10)

    def test_openai_shape(self) -> None:
        usage = _usage_from_dict({"usage": {
            "prompt_tokens": 100, "completion_tokens": 20,
            "prompt_tokens_details": {"cached_tokens": 70},
        }})
        assert usage == Usage(input_tokens=100, output_tokens=20, cache_read_tokens=70, cache_write_tokens=0)

    def test_missing_usage(self) -> None:
        assert _usage_from_dict({}) == Usage()

    def test_non_dict_usage(self) -> None:
        assert _usage_from_dict({"usage": "x"}) == Usage()

    def test_non_numeric_values_fall_back(self) -> None:
        usage = _usage_from_dict({"usage": {"input_tokens": "NaN-ish", "output_tokens": 5}})
        assert usage.input_tokens == 0
        assert usage.output_tokens == 5

    def test_non_dict_details_and_non_numeric_cached(self) -> None:
        usage = _usage_from_dict({"usage": {"prompt_tokens": 3, "prompt_tokens_details": "x"}})
        assert usage.cache_read_tokens == 0
        usage2 = _usage_from_dict({"usage": {"prompt_tokens": 3, "prompt_tokens_details": {"cached_tokens": "x"}}})
        assert usage2.cache_read_tokens == 0


class TestExtractUsage:
    def test_json_body(self) -> None:
        body = json.dumps({"usage": {"input_tokens": 42, "output_tokens": 7}}).encode()
        assert extract_usage(body, "/v1/messages").input_tokens == 42

    def test_non_dict_json_body(self) -> None:
        assert extract_usage(b"[1,2]", "/v1/messages") == Usage()

    def test_sse_anthropic_stream(self) -> None:
        stream = (
            b'event: message_start\n'
            b'data: {"type":"message_start","usage":{"input_tokens":500,"cache_read_input_tokens":300,"cache_creation_input_tokens":50}}\n'
            b'\n'
            b'data: {"type":"content_block_delta"}\n'
            b'\n'
            b'data: {"type":"message_delta","usage":{"output_tokens":30}}\n'
            b'\n'
            b'data: {"type":"message_delta","usage":{"output_tokens":44}}\n'
            b'\n'
            b'data: [DONE]\n'
        )
        usage = extract_usage(stream, "/v1/messages")
        assert usage == Usage(input_tokens=500, output_tokens=44, cache_read_tokens=300, cache_write_tokens=50)

    def test_sse_first_input_wins(self) -> None:
        stream = (
            b'data: {"usage":{"input_tokens":100,"cache_read_input_tokens":10,"cache_creation_input_tokens":5}}\n'
            b'data: {"usage":{"input_tokens":999,"cache_read_input_tokens":99,"cache_creation_input_tokens":9}}\n'
        )
        usage = extract_usage(stream, "/v1/messages")
        assert usage.input_tokens == 100
        assert usage.cache_read_tokens == 10
        assert usage.cache_write_tokens == 5

    def test_sse_openai_final_chunk(self) -> None:
        stream = (
            b'data: {"choices":[{"delta":{"content":"hi"}}]}\n'
            b'data: {"usage":{"prompt_tokens":80,"completion_tokens":12}}\n'
            b'data: [DONE]\n'
        )
        usage = extract_usage(stream, "/v1/chat/completions")
        assert usage.input_tokens == 80
        assert usage.output_tokens == 12

    def test_garbage_body(self) -> None:
        assert extract_usage(b"\xff\xfe garbage", "/v1/messages") == Usage()


class TestPercentile:
    def test_empty(self) -> None:
        assert _percentile([], 0.5) == 0.0

    def test_single(self) -> None:
        assert _percentile([7], 0.9) == 7.0

    def test_interpolation(self) -> None:
        assert _percentile([10, 20, 30, 40], 0.5) == 25.0
        assert _percentile([10, 20, 30, 40], 0.9) == pytest.approx(37.0)


class TestStore:
    def _store(self, tmp_path: Path, **kwargs: object) -> ContextTelemetryStore:
        return ContextTelemetryStore(tmp_path / "telemetry" / "context.db", **kwargs)  # type: ignore[arg-type]

    def _record(self, store: ContextTelemetryStore, **kwargs: object) -> bool:
        base: dict[str, object] = {
            "provider": "p", "model": "m", "tier": "default", "path": "/v1/messages",
            "outcome": "ok", "status": 200,
            "sizes": ContextSizes(system_bytes=10, tools_bytes=10, message_count=2,
                                  messages_user_bytes=60, messages_assistant_bytes=20,
                                  last_message_bytes=30, tool_result_bytes=15),
            "usage": Usage(input_tokens=100, output_tokens=10, cache_read_tokens=40, cache_write_tokens=5),
        }
        base.update(kwargs)
        return store.record(**base)  # type: ignore[arg-type]

    def test_record_and_count(self, tmp_path: Path) -> None:
        store = self._store(tmp_path)
        assert self._record(store) is True
        assert store.count_rows() == 1

    def test_disabled_store_records_nothing(self, tmp_path: Path) -> None:
        store = self._store(tmp_path, enabled=False)
        assert self._record(store) is False
        assert store.count_rows() == 0

    def test_env_disable_respected(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("AIZEE_CONTEXT_TELEMETRY", "0")
        store = self._store(tmp_path)
        assert store.enabled is False
        assert self._record(store) is False

    def test_record_degrades_when_db_unwritable(self, tmp_path: Path) -> None:
        store = ContextTelemetryStore(tmp_path)  # db_path is a directory — connect fails
        assert self._record(store) is False

    def test_count_rows_degrades(self, tmp_path: Path) -> None:
        store = ContextTelemetryStore(tmp_path)  # db_path is a directory — connect fails
        assert store.count_rows() == 0

    def test_purge_degrades(self, tmp_path: Path) -> None:
        store = ContextTelemetryStore(tmp_path)
        assert store.purge(older_than_days=30) == 0

    def test_rows_since_degrades(self, tmp_path: Path) -> None:
        store = ContextTelemetryStore(tmp_path)
        assert store.rows_since(30) == []

    def test_summary_empty(self, tmp_path: Path) -> None:
        store = self._store(tmp_path)
        summary = store.summary()
        assert summary["enabled"] is True
        assert summary["rows"] == 0
        assert summary["by_provider_model"] == []

    def test_summary_aggregation(self, tmp_path: Path) -> None:
        store = self._store(tmp_path)
        self._record(store)
        self._record(store, usage=Usage(input_tokens=200, output_tokens=20, cache_read_tokens=100))
        self._record(store, provider="other", model="m2", tier="flash")
        summary = store.summary(days=30)
        assert summary["rows"] == 3
        groups = {(g["provider"], g["model"], g["tier"]): g for g in summary["by_provider_model"]}
        main = groups[("p", "m", "default")]
        assert main["calls"] == 2
        assert main["input_tokens"] == 300
        assert main["output_tokens"] == 30
        assert main["cache_read_ratio"] == round(140 / 300, 4)
        assert main["input_p50"] == 150.0
        assert main["input_max"] == 200
        shares = main["shares"]
        partition_sum = sum(v for k, v in shares.items() if k != "tool_result_subset")
        assert partition_sum == pytest.approx(1.0, abs=0.001)
        assert shares["user"] > shares["assistant"]
        assert 0 < shares["tool_result_subset"] < 1
        assert ("other", "m2", "flash") in groups

    def test_summary_zero_input_rows_have_zero_shares(self, tmp_path: Path) -> None:
        store = self._store(tmp_path)
        self._record(store, usage=Usage())
        summary = store.summary()
        entry = summary["by_provider_model"][0]
        assert entry["cache_read_ratio"] == 0.0
        assert all(v == 0.0 for v in entry["shares"].values())
        assert entry["input_max"] == 0

    def test_summary_zero_total_bytes_skipped_in_shares(self, tmp_path: Path) -> None:
        store = self._store(tmp_path)
        self._record(store, sizes=ContextSizes(), usage=Usage(input_tokens=100, output_tokens=1))
        summary = store.summary()
        assert all(v == 0.0 for v in summary["by_provider_model"][0]["shares"].values())

    def test_summary_top_slices(self, tmp_path: Path) -> None:
        store = self._store(tmp_path)
        for i in range(3):
            self._record(store, provider=f"p{i}", usage=Usage(input_tokens=(i + 1) * 100))
        summary = store.summary(top=2)
        assert len(summary["by_provider_model"]) == 2
        assert summary["by_provider_model"][0]["provider"] == "p2"

    def test_purge_removes_old_rows(self, tmp_path: Path) -> None:
        store = self._store(tmp_path)
        self._record(store)
        conn = sqlite3.connect(str(store.db_path))
        conn.execute("UPDATE llm_context SET ts = '2020-01-01T00:00:00+00:00'")
        conn.commit()
        conn.close()
        assert store.purge(older_than_days=30) == 1
        assert store.count_rows() == 0

    def test_purge_keeps_recent_rows(self, tmp_path: Path) -> None:
        store = self._store(tmp_path)
        self._record(store)
        assert store.purge(older_than_days=30) == 0
        assert store.count_rows() == 1


class TestGatewayWiring:
    """Integration: the governed gateway persists size-only rows per call."""

    def _server(self, monkeypatch: pytest.MonkeyPatch, kernel: object,
                forward_ret: tuple = (200, b"{}", {}), telemetry: object = None) -> tuple[int, object]:
        import threading
        from http.server import ThreadingHTTPServer

        import runtime.gateway_proxy as gp

        cfg = gp.GatewayConfig(providers=(gp.Provider(name="a", base_url="http://x"),))
        monkeypatch.setattr(gp, "forward", lambda *a, **k: forward_ret)
        handler = gp.make_handler(cfg, kernel, telemetry=telemetry) if telemetry is not None else gp.make_handler(cfg, kernel)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv.server_address[1], srv

    def _post(self, port: int, payload: dict) -> tuple[int, bytes]:
        import urllib.error
        import urllib.request

        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/messages", data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def _kernel(self, tmp_path: Path) -> object:
        from unittest.mock import MagicMock

        kernel = MagicMock()
        kernel.act.return_value = {"ok": True}
        kernel.root = tmp_path
        return kernel

    def test_records_size_only_row_with_usage(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        body = json.dumps({"usage": {"input_tokens": 123, "output_tokens": 45}}).encode()
        port, srv = self._server(monkeypatch, self._kernel(tmp_path), forward_ret=(200, body, {}))
        try:
            status, _ = self._post(port, {"model": "claude-x", "messages": [{"role": "user", "content": "hi"}]})
            assert status == 200
        finally:
            srv.shutdown()
        store = ContextTelemetryStore(tmp_path / "state" / "context_telemetry.db")
        rows = store.rows_since(1)
        assert len(rows) == 1
        row = rows[0]
        assert row["provider"] == "a"
        assert row["model"] == "claude-x"
        assert row["outcome"] == "ok"
        assert row["input_tokens"] == 123
        assert row["output_tokens"] == 45
        assert row["messages_user_bytes"] > 0

    def test_transport_failure_recorded(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        port, srv = self._server(monkeypatch, self._kernel(tmp_path), forward_ret=(0, b"", {}))
        try:
            status, _ = self._post(port, {"messages": []})
            assert status == 502
        finally:
            srv.shutdown()
        store = ContextTelemetryStore(tmp_path / "state" / "context_telemetry.db")
        rows = store.rows_since(1)
        assert len(rows) == 1
        assert rows[0]["outcome"] == "transport_error"
        assert rows[0]["status"] == 0
        assert rows[0]["input_tokens"] == 0

    def test_http_error_outcome(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        port, srv = self._server(monkeypatch, self._kernel(tmp_path), forward_ret=(429, b"{}", {}))
        try:
            self._post(port, {"messages": []})
        finally:
            srv.shutdown()
        store = ContextTelemetryStore(tmp_path / "state" / "context_telemetry.db")
        assert store.rows_since(1)[0]["outcome"] == "http_error"

    def test_explicit_store_injection(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from unittest.mock import MagicMock

        store = ContextTelemetryStore(tmp_path / "custom" / "telemetry.db")
        kernel = MagicMock()
        kernel.act.return_value = {"ok": True}  # no .root Path — injection must win
        port, srv = self._server(monkeypatch, kernel, telemetry=store)
        try:
            self._post(port, {"messages": [{"role": "user", "content": "x"}]})
        finally:
            srv.shutdown()
        assert store.count_rows() == 1

    def test_mock_kernel_without_path_root_writes_nothing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from unittest.mock import MagicMock

        kernel = MagicMock()
        kernel.act.return_value = {"ok": True}
        port, srv = self._server(monkeypatch, kernel)
        try:
            status, _ = self._post(port, {"messages": []})
            assert status == 200
        finally:
            srv.shutdown()
        # MagicMock.root is not a Path: telemetry stays off, no state db created.
        assert not (tmp_path / "state" / "context_telemetry.db").exists()

    def test_kernel_none_writes_nothing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        port, srv = self._server(monkeypatch, None)
        try:
            status, _ = self._post(port, {"messages": []})
            assert status == 200
        finally:
            srv.shutdown()


class TestTelemetryStoreResolver:
    def test_explicit_store_wins(self, tmp_path: Path) -> None:
        from runtime.gateway_proxy import _telemetry_store

        store = ContextTelemetryStore(tmp_path / "x.db")
        assert _telemetry_store(None, store) is store

    def test_path_root_resolves_state_db(self, tmp_path: Path) -> None:
        from types import SimpleNamespace

        from runtime.gateway_proxy import _telemetry_store

        store = _telemetry_store(SimpleNamespace(root=tmp_path), None)
        assert store is not None
        assert store.db_path == tmp_path / "state" / "context_telemetry.db"

    def test_non_path_root_disables(self) -> None:
        from types import SimpleNamespace

        from runtime.gateway_proxy import _telemetry_store

        assert _telemetry_store(SimpleNamespace(root="not-a-path"), None) is None
        assert _telemetry_store(None, None) is None
