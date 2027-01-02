"""Integration tests for gateway provider egress pinning."""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

import runtime.gateway_proxy as gp


class _ProviderHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # stdlib handler API
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{self.server.server_address[1]}/v1/messages")
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        response = json.dumps({
            "path": self.path,
            "host": self.headers.get("Host", ""),
            "body": body.decode("utf-8"),
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    def log_message(self, _format: str, *_args: object) -> None:
        return


@pytest.fixture
def provider_server() -> Iterator[int]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _ProviderHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class TestGatewayProviderEgress:
    def test_loopback_provider_forward_preserves_host_and_succeeds(self, provider_server: int) -> None:
        provider = gp.Provider(name="local", base_url=f"http://127.0.0.1:{provider_server}", kind="openai")
        status, body, _headers = gp.forward(provider, "/v1/chat/completions", b'{"x":1}', {})
        assert status == 200
        decoded = json.loads(body)
        assert decoded["path"] == "/v1/chat/completions"
        assert decoded["host"] == f"127.0.0.1:{provider_server}"
        assert decoded["body"] == '{"x":1}'

    def test_provider_redirect_to_different_exact_host_is_denied(self, provider_server: int) -> None:
        provider = gp.Provider(name="local", base_url=f"http://127.0.0.1:{provider_server}", kind="openai")
        status, body, _headers = gp.forward(provider, "/redirect", b"{}", {})
        assert status == 0
        assert body == b""

    def test_public_provider_name_resolving_private_is_denied_before_connect(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            lambda *_args, **_kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("10.0.0.8", 80))],
        )
        dialed: list[object] = []
        original_create_connection = socket.create_connection

        def spy_create_connection(address: object, *args: object, **kwargs: object) -> socket.socket:
            dialed.append(address)
            return original_create_connection(address, *args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(socket, "create_connection", spy_create_connection)
        provider = gp.Provider(name="remote", base_url="http://provider.example", kind="openai")
        status, body, _headers = gp.forward(provider, "/v1/chat/completions", b"{}", {})
        assert status == 0
        assert body == b""
        assert dialed == []

    def test_allow_non_global_is_explicit_operator_escape_hatch(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            lambda *_args, **_kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("10.0.0.8", 80))],
        )
        provider = gp.Provider(
            name="compose",
            base_url="http://ollama",
            kind="openai",
            allow_non_global=True,
        )
        decision = gp._provider_egress_gate(provider).evaluate("http://ollama/v1/chat")
        assert decision.pinned_ip == "10.0.0.8"

    def test_gateway_config_loads_allow_non_global(self, tmp_path: Path) -> None:
        config = tmp_path / "gateway.yaml"
        config.write_text(
            "providers:\n"
            "  - name: local\n"
            "    base_url: http://ollama:11434\n"
            "    allow_non_global: true\n",
            encoding="utf-8",
        )
        loaded = gp.GatewayConfig.load(config)
        assert loaded.providers[0].allow_non_global is True
