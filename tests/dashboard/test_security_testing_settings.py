"""Dashboard security_testing settings roundtrip — GET/POST through the real server."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
from pathlib import Path
from urllib.request import Request, urlopen

import pytest

import dashboard.server as srv
from dashboard.server import DashboardHandler, ThreadingHTTPServer

pytestmark = pytest.mark.slow


@pytest.fixture(autouse=True)
def _isolate_dashboard_settings(monkeypatch):
    monkeypatch.setattr(srv, "_dashboard_settings", lambda: {})


def _serve(tmp_root: Path, monkeypatch: pytest.MonkeyPatch):
    for sub in ("runtime/policies", "workflows", "rules", "tech-stack", "state", "brain"):
        (tmp_root / sub).mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("AIZEE_ROOT", str(tmp_root))
    monkeypatch.setenv("AGENT_OS_DASHBOARD_ALLOW_NO_TOKEN", "1")
    monkeypatch.chdir(tmp_root)
    server = ThreadingHTTPServer(("127.0.0.1", 0), DashboardHandler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    time.sleep(0.1)
    return server, port


def _get(port: int, path: str):
    req = Request(f"http://127.0.0.1:{port}{path}")
    try:
        with urlopen(req) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def _post(port: int, path: str, payload):
    data = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "X-Requested-With": "AIOS-Dashboard"}
    req = Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers, method="POST")
    try:
        with urlopen(req) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


class TestSecurityTestingSection:
    def test_get_defaults_off(self, tmp_path, monkeypatch):
        server, port = _serve(tmp_path, monkeypatch)
        try:
            status, body = _get(port, "/api/settings?section=security_testing")
            assert status == 200
            data = json.loads(body)
            assert data["session_vault"] is False
            assert data["auth_matrix"] is False
            assert data["allow_mutating"] is False
            assert data["authorized_hosts"] == []
        finally:
            server.shutdown()

    def test_roundtrip_enable_and_hosts(self, tmp_path, monkeypatch):
        server, port = _serve(tmp_path, monkeypatch)
        try:
            payload = {
                "section": "security_testing",
                "data": {
                    "session_vault": True,
                    "authorized_hosts": ["app.example.com", "staging.internal.example"],
                },
            }
            status, _ = _post(port, "/api/settings", payload)
            assert status == 200
            status, body = _get(port, "/api/settings?section=security_testing")
            assert status == 200
            data = json.loads(body)
            assert data["session_vault"] is True
            assert data["authorized_hosts"] == ["app.example.com", "staging.internal.example"]
            # Raw partial posts drop unrendered keys in-memory (replace semantics);
            # falsy either way, and a fresh process reload re-merges section defaults.
            assert data.get("auth_matrix", False) is False
        finally:
            server.shutdown()

    def test_carried_forward_keys_roundtrip(self, tmp_path, monkeypatch):
        """The dashboard UI carries unimplemented keys forward ? the API preserves what is posted."""
        server, port = _serve(tmp_path, monkeypatch)
        try:
            payload = {
                "section": "security_testing",
                "data": {
                    "session_vault": True,
                    "authorized_hosts": [],
                    "auth_matrix": True,
                    "allow_mutating": False,
                },
            }
            status, _ = _post(port, "/api/settings", payload)
            assert status == 200
            status, body = _get(port, "/api/settings?section=security_testing")
            assert status == 200
            data = json.loads(body)
            assert data["auth_matrix"] is True
            assert data["allow_mutating"] is False
        finally:
            server.shutdown()

    def test_validation_rejects_bad_hosts(self, tmp_path, monkeypatch):
        server, port = _serve(tmp_path, monkeypatch)
        try:
            payload = {
                "section": "security_testing",
                "data": {"session_vault": True, "authorized_hosts": ["ok.example.com", ""]},
            }
            status, body = _post(port, "/api/settings", payload)
            assert status == 400
            assert "authorized_hosts" in body
        finally:
            server.shutdown()

    def test_validation_rejects_non_boolean(self, tmp_path, monkeypatch):
        server, port = _serve(tmp_path, monkeypatch)
        try:
            payload = {"section": "security_testing", "data": {"session_vault": "yes"}}
            status, body = _post(port, "/api/settings", payload)
            assert status == 400
            assert "must be boolean" in body
        finally:
            server.shutdown()
