"""Tests for strict JSON object-key handling and its sensitive-surface wiring."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from runtime.strict_json import StrictJsonError, strict_json_loads


class TestStrictJsonLoads:
    def test_accepts_unambiguous_nested_objects(self) -> None:
        raw = b'{"outer": {"host": "example.test", "tags": ["a"]}, "port": 443}'
        assert strict_json_loads(raw) == {
            "outer": {"host": "example.test", "tags": ["a"]},
            "port": 443,
        }

    def test_rejects_exact_duplicate_top_level_key(self) -> None:
        with pytest.raises(StrictJsonError, match="duplicate JSON object key") as excinfo:
            strict_json_loads('{"token":"first-secret","token":"second-secret"}')
        assert "first-secret" not in str(excinfo.value)
        assert "second-secret" not in str(excinfo.value)
        assert excinfo.value.context["collision"] == "duplicate"

    def test_rejects_exact_duplicate_nested_key(self) -> None:
        raw = '{"outer":{"Host":"example.test","Host":"other.test"}}'
        with pytest.raises(StrictJsonError, match="duplicate JSON object key"):
            strict_json_loads(raw)

    def test_rejects_case_colliding_keys(self) -> None:
        with pytest.raises(StrictJsonError, match="case-colliding JSON object keys") as excinfo:
            strict_json_loads('{"Host":"example.test","host":"other.test"}')
        assert excinfo.value.context["variants"] == ["Host", "host"]

    def test_case_collision_can_be_disabled_but_exact_duplicate_cannot(self) -> None:
        assert strict_json_loads(
            '{"Host":"example.test","host":"other.test"}',
            reject_case_collisions=False,
        ) == {"Host": "example.test", "host": "other.test"}
        with pytest.raises(StrictJsonError):
            strict_json_loads('{"x":1,"x":2}', reject_case_collisions=False)

    def test_invalid_json_still_raises_json_decode_error(self) -> None:
        with pytest.raises(json.JSONDecodeError):
            strict_json_loads("{bad")

    def test_error_without_variants_has_minimal_context(self) -> None:
        err = StrictJsonError("ambiguous", key="k", collision="duplicate")
        assert err.context == {"key": "k", "collision": "duplicate"}


class TestSensitiveSurfaceWiring:
    def test_parse_mcp_command_rejects_duplicate_keys(self) -> None:
        from runtime.mcp_client import parse_mcp_command

        assert parse_mcp_command('srv.tool({"x":1,"x":2})') is None

    def test_gateway_rejects_duplicate_keys_before_gate(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import runtime.gateway_proxy as gp

        cfg = gp.GatewayConfig(providers=(gp.Provider(name="a", base_url="http://x"),))
        monkeypatch.setattr(gp, "forward", lambda *a, **k: (200, b'{"r":1}', {}))
        handler = gp.make_handler(cfg, None)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        port = srv.server_address[1]
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/messages",
                data=b'{"model":"m","model":"other"}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=5) as response:
                    status, body = response.status, response.read()
            except urllib.error.HTTPError as exc:
                status, body = exc.code, exc.read()
            assert status == 400
            assert json.loads(body)["error"]["code"] == "BAD_INPUT"
        finally:
            srv.shutdown()
            srv.server_close()

    def test_settings_duplicate_keys_are_quarantined(self, tmp_path: Path) -> None:
        from runtime.settings import SettingsManager

        state = tmp_path / "state"
        state.mkdir()
        settings = state / "settings.json"
        settings.write_text('{"version":2,"version":2,"budget":{}}', encoding="utf-8")
        mgr = SettingsManager(tmp_path, tmp_path / "missing-config.json")
        assert mgr.get_all()["version"] == 2
        assert (state / "settings.json.corrupt.bak").exists()

    def test_mcp_config_duplicate_keys_yield_no_defaults(self, tmp_path: Path) -> None:
        from runtime.settings import _default_mcp_servers

        config = tmp_path / "config.json"
        config.write_text('{"mcpServers":{},"mcpServers":{}}', encoding="utf-8")
        assert _default_mcp_servers(config) == {}

    def test_evidence_manifest_duplicate_keys_fail_closed(self, tmp_path: Path) -> None:
        from runtime.evidence_pack import verify_pack
        from runtime.schemas import ValidationError

        pack = tmp_path / "pack"
        pack.mkdir()
        (pack / "manifest.json").write_text(
            '{"schema":"aizee.evidence-pack.v1","schema":"aizee.evidence-pack.v1"}',
            encoding="utf-8",
        )
        with pytest.raises(ValidationError, match="manifest is unreadable"):
            verify_pack(pack)

    def test_guardian_json_duplicate_keys_fail_closed(self, tmp_path: Path) -> None:
        from runtime.guardian import Guardian

        path = tmp_path / "guardian.json"
        path.write_text('{"rules":[],"rules":[]}', encoding="utf-8")
        with pytest.raises(ValueError, match="Guardian JSON unreadable"):
            Guardian.from_json(path)

    def test_mcp_freeze_lock_duplicate_keys_read_as_empty(self, tmp_path: Path) -> None:
        from runtime.mcp_freeze import read_lock

        lock = tmp_path / "tool-lock.json"
        lock.write_text('{"version":1,"version":1,"servers":{}}', encoding="utf-8")
        assert read_lock(lock, "srv") == {}

    def test_trusted_folder_duplicate_keys_fall_back_to_safe_default(self, tmp_path: Path) -> None:
        from runtime.trusted_folders import TrustedFolders

        path = tmp_path / "trusted.json"
        path.write_text('{"enforce":true,"enforce":true,"folders":[]}', encoding="utf-8")
        trust = TrustedFolders(path)
        assert trust.enforced is False
        assert trust.folders == []
