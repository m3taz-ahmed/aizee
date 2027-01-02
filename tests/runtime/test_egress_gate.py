"""Tests for the unified exact-target egress gate."""

from __future__ import annotations

import json
import socket
import ssl
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from runtime.egress_gate import (
    EgressAction,
    EgressDeniedError,
    EgressGate,
    EgressPolicy,
    EgressRule,
    _PinnedHTTPSHandler,
    _system_resolver,
    public_policy,
    rule_for_url,
    scoped_allow_rule_for_url,
)


def _gate(
    addresses: list[str] | tuple[str, ...] = ("93.184.216.34",),
    *,
    policy: EgressPolicy | None = None,
) -> EgressGate:
    return EgressGate(policy or EgressPolicy(), resolver=lambda _host, _port: addresses)


class TestTargetParsingAndRules:
    def test_evaluate_normalizes_idn_host_and_deduplicates_addresses(self) -> None:
        seen: list[tuple[str, int]] = []

        def resolver(host: str, port: int) -> list[str]:
            seen.append((host, port))
            return ["93.184.216.34", "93.184.216.34"]

        gate = EgressGate(EgressPolicy(), resolver=resolver)
        decision = gate.evaluate("https://bücher.example./")
        assert decision.target.host == "xn--bcher-kva.example"
        assert decision.target.port == 443
        assert decision.resolved_ips == ("93.184.216.34",)
        assert decision.pinned_ip == "93.184.216.34"
        assert seen == [("xn--bcher-kva.example", 443)]

    def test_evaluate_normalizes_ipv6_literal(self) -> None:
        gate = _gate(["2001:4860:4860::8888"])
        decision = gate.evaluate("https://[2001:4860:4860:0:0:0:0:8888]:444/")
        assert decision.target.host == "2001:4860:4860::8888"
        assert decision.target.hostport == "2001:4860:4860::8888:444"
        assert decision.target.port == 444

    def test_malformed_port_is_denied(self) -> None:
        with pytest.raises(EgressDeniedError, match="malformed"):
            _gate().evaluate("https://example.test:bad/")

    def test_missing_scheme_or_host_is_denied(self) -> None:
        with pytest.raises(EgressDeniedError, match="explicit scheme and host"):
            _gate().evaluate("example.test/path")

    def test_userinfo_is_denied(self) -> None:
        with pytest.raises(EgressDeniedError, match="userinfo"):
            _gate().evaluate("https://user@example.test/")

    def test_unknown_scheme_without_port_is_denied(self) -> None:
        policy = EgressPolicy(schemes=("custom",))
        with pytest.raises(EgressDeniedError, match="well-known port"):
            _gate(policy=policy).evaluate("custom://example.test/")

    def test_empty_rule_host_is_denied(self) -> None:
        with pytest.raises(EgressDeniedError, match="no host"):
            EgressRule(EgressAction.ALLOW, "", 443)

    def test_invalid_idna_host_is_denied(self) -> None:
        with pytest.raises(EgressDeniedError, match="not valid IDNA"):
            EgressRule(EgressAction.ALLOW, "\ud800", 443)

    @pytest.mark.parametrize("port", [0, 65536])
    def test_rule_port_must_be_valid(self, port: int) -> None:
        with pytest.raises(EgressDeniedError, match="1..65535"):
            EgressRule(EgressAction.ALLOW, "example.test", port)

    def test_rule_matching_is_exact_and_scheme_aware(self) -> None:
        rule = EgressRule(EgressAction.ALLOW, "EXAMPLE.test.", 443, "HTTPS")
        target = rule_for_url(EgressAction.ALLOW, "https://example.test/")
        assert rule.matches(target)
        assert not rule.matches(rule_for_url(EgressAction.ALLOW, "http://example.test/"))
        assert not rule.matches(rule_for_url(EgressAction.ALLOW, "https://other.test/"))
        assert not rule.matches(rule_for_url(EgressAction.ALLOW, "https://example.test:444/"))

    def test_rule_for_url_preserves_exact_target(self) -> None:
        rule = rule_for_url(EgressAction.BLOCK, "https://example.test:444/", allow_non_global=True)
        assert rule.action is EgressAction.BLOCK
        assert rule.host == "example.test"
        assert rule.port == 444
        assert rule.scheme == "https"
        assert rule.allow_non_global is True

    def test_scoped_allow_rule_keeps_public_hostname_network_checked(self) -> None:
        rule = scoped_allow_rule_for_url("https://api.example.test/")
        assert rule.allow_non_global is False

    def test_scoped_allow_rule_trusts_localhost_name(self) -> None:
        rule = scoped_allow_rule_for_url("http://localhost:11434/")
        assert rule.allow_non_global is True

    def test_scoped_allow_rule_trusts_private_ip_literal(self) -> None:
        assert scoped_allow_rule_for_url("http://192.168.1.20:11434/").allow_non_global is True
        assert scoped_allow_rule_for_url("http://[fd00::1]:11434/").allow_non_global is True

    def test_scoped_allow_rule_requires_opt_in_for_other_non_global_literals(self) -> None:
        assert scoped_allow_rule_for_url("http://169.254.169.254/").allow_non_global is False
        assert scoped_allow_rule_for_url(
            "http://169.254.169.254/",
            allow_non_global=True,
        ).allow_non_global is True


class TestPolicyEvaluation:
    def test_disallowed_scheme_fails_closed(self) -> None:
        with pytest.raises(EgressDeniedError, match="scheme is not allowed"):
            _gate().evaluate("http://example.test/")

    def test_block_rule_wins_before_allow_rule(self) -> None:
        rules = (
            EgressRule(EgressAction.ALLOW, "example.test", 443, "https", allow_non_global=True),
            EgressRule(EgressAction.BLOCK, "example.test", 443, "https"),
        )
        policy = EgressPolicy(rules=rules)
        with pytest.raises(EgressDeniedError, match="block rule"):
            _gate(policy=policy).evaluate("https://example.test/")

    def test_default_deny_requires_exact_allow(self) -> None:
        policy = EgressPolicy(default_allow=False)
        with pytest.raises(EgressDeniedError, match="no exact allow"):
            _gate(policy=policy).evaluate("https://example.test/")

    def test_exact_allow_admits_public_target_when_default_is_deny(self) -> None:
        policy = EgressPolicy(
            default_allow=False,
            rules=(EgressRule(EgressAction.ALLOW, "example.test", 443, "https"),),
        )
        assert _gate(policy=policy).evaluate("https://example.test/").pinned_ip == "93.184.216.34"

    def test_exact_allow_does_not_weaken_network_range_checks(self) -> None:
        policy = EgressPolicy(
            default_allow=False,
            rules=(EgressRule(EgressAction.ALLOW, "example.test", 443, "https"),),
        )
        with pytest.raises(EgressDeniedError, match="non-global"):
            _gate(["10.0.0.8"], policy=policy).evaluate("https://example.test/")

    def test_trusted_exact_allow_accepts_scoped_loopback_target(self) -> None:
        policy = EgressPolicy(
            schemes=("http",),
            default_allow=False,
            rules=(EgressRule(EgressAction.ALLOW, "127.0.0.1", 8080, "http", allow_non_global=True),),
        )
        decision = _gate(["127.0.0.1"], policy=policy).evaluate("http://127.0.0.1:8080/")
        assert decision.pinned_ip == "127.0.0.1"

    def test_dns_failure_fails_closed(self) -> None:
        def resolver(_host: str, _port: int) -> list[str]:
            raise OSError("resolver unavailable")

        with pytest.raises(EgressDeniedError, match="DNS resolution failed"):
            EgressGate(EgressPolicy(), resolver=resolver).evaluate("https://example.test/")

    def test_empty_dns_answer_fails_closed(self) -> None:
        with pytest.raises(EgressDeniedError, match="no addresses"):
            _gate([]).evaluate("https://example.test/")

    def test_unparseable_resolved_address_fails_closed(self) -> None:
        with pytest.raises(EgressDeniedError, match="non-global"):
            _gate(["not-an-ip"]).evaluate("https://example.test/")

    def test_loopback_is_denied_by_default(self) -> None:
        with pytest.raises(EgressDeniedError, match="non-global"):
            _gate(["127.0.0.1"]).evaluate("https://example.test/")

    def test_loopback_can_be_policy_allowed(self) -> None:
        policy = EgressPolicy(allow_loopback=True)
        assert _gate(["127.0.0.1"], policy=policy).evaluate("https://example.test/").pinned_ip == "127.0.0.1"

    @pytest.mark.parametrize("address", ["169.254.169.254", "224.0.0.1", "0.0.0.0", "192.0.2.1"])
    def test_link_local_multicast_unspecified_and_reserved_are_denied(self, address: str) -> None:
        with pytest.raises(EgressDeniedError, match="non-global"):
            _gate([address]).evaluate("https://example.test/")

    def test_private_range_is_denied_by_default_and_allowed_explicitly(self) -> None:
        with pytest.raises(EgressDeniedError, match="non-global"):
            _gate(["10.0.0.8"]).evaluate("https://example.test/")
        policy = EgressPolicy(allow_private=True)
        assert _gate(["10.0.0.8"], policy=policy).evaluate("https://example.test/").pinned_ip == "10.0.0.8"

    def test_one_bad_resolved_address_denies_the_whole_target(self) -> None:
        with pytest.raises(EgressDeniedError, match="non-global"):
            _gate(["93.184.216.34", "10.0.0.8"]).evaluate("https://example.test/")

    def test_scoped_ipv6_zone_is_ignored_for_range_validation(self) -> None:
        policy = EgressPolicy(allow_loopback=True)
        decision = _gate(["::1%1"], policy=policy).evaluate("https://example.test/")
        assert decision.pinned_ip == "::1%1"

    def test_system_resolver_uses_stream_addresses_and_strips_scope(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            lambda *_args, **_kwargs: [
                (socket.AF_INET6, socket.SOCK_STREAM, 0, "", ("::1%1", 443, 0, 0)),
            ],
        )
        assert list(_system_resolver("localhost", 443)) == ["::1"]

    def test_public_policy_defaults_to_web_schemes(self) -> None:
        policy = public_policy()
        assert policy.normalized_schemes == frozenset({"http", "https"})
        assert policy.default_allow is True


class _EgressTestHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
            return
        if self.path == "/blocked-redirect":
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/")
            self.end_headers()
            return
        body = json.dumps({"path": self.path, "host": self.headers.get("Host", "")}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *_args: object) -> None:
        return


@pytest.fixture
def local_http_server() -> Iterator[tuple[ThreadingHTTPServer, int]]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _EgressTestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _local_gate(port: int) -> EgressGate:
    policy = EgressPolicy(
        schemes=("http",),
        default_allow=False,
        rules=(EgressRule(EgressAction.ALLOW, "127.0.0.1", port, "http", allow_non_global=True),),
    )
    return EgressGate(policy, resolver=lambda _host, _port: ["127.0.0.1"])


class TestPinnedTransport:
    def test_open_pins_tcp_connect_and_preserves_host_header(
        self,
        local_http_server: tuple[ThreadingHTTPServer, int],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _server, port = local_http_server
        gate = _local_gate(port)
        original_create_connection = socket.create_connection
        dialed: list[tuple[object, int]] = []

        def spy_create_connection(
            address: tuple[object, int],
            timeout: object = None,
            source_address: object = None,
        ) -> socket.socket:
            dialed.append(address)
            return original_create_connection(address, timeout, source_address)  # type: ignore[arg-type]

        monkeypatch.setattr(socket, "create_connection", spy_create_connection)
        with gate.open(f"http://127.0.0.1:{port}/ok") as response:
            body = json.loads(response.read())
        assert body["path"] == "/ok"
        assert body["host"] == f"127.0.0.1:{port}"
        assert dialed == [("127.0.0.1", port)]

    def test_open_accepts_explicit_timeout(self, local_http_server: tuple[ThreadingHTTPServer, int]) -> None:
        _server, port = local_http_server
        with _local_gate(port).open(f"http://127.0.0.1:{port}/ok", timeout=3) as response:
            assert response.status == 200

    def test_redirects_are_revalidated_and_can_complete(self, local_http_server: tuple[ThreadingHTTPServer, int]) -> None:
        _server, port = local_http_server
        with _local_gate(port).open(f"http://127.0.0.1:{port}/redirect", timeout=3) as response:
            body = json.loads(response.read())
        assert body["path"] == "/ok"

    def test_redirect_to_unapproved_exact_target_is_denied(
        self,
        local_http_server: tuple[ThreadingHTTPServer, int],
    ) -> None:
        _server, port = local_http_server
        with pytest.raises(EgressDeniedError, match="no exact allow"):
            _local_gate(port).open(f"http://127.0.0.1:{port}/blocked-redirect", timeout=3)

    def test_https_handler_builds_a_pinned_tls_connection(self, monkeypatch: pytest.MonkeyPatch) -> None:
        gate = _gate()
        handler = _PinnedHTTPSHandler(gate)
        request = urllib.request.Request("https://example.test/")
        captured: dict[str, object] = {}

        def fake_do_open(factory: object, req: urllib.request.Request) -> str:
            conn = factory(req.host, timeout=1)  # type: ignore[operator]
            captured["type"] = type(conn).__name__
            captured["timeout"] = conn.timeout
            return "opened"

        monkeypatch.setattr(handler, "do_open", fake_do_open)
        assert handler.https_open(request) == "opened"
        assert captured == {"type": "HTTPSConnection", "timeout": 1}

    def test_https_handler_accepts_custom_ssl_context(self, monkeypatch: pytest.MonkeyPatch) -> None:
        context = ssl.create_default_context()
        handler = _PinnedHTTPSHandler(_gate(), context)
        request = urllib.request.Request("https://example.test/")
        captured: dict[str, object] = {}

        def fake_do_open(factory: object, req: urllib.request.Request) -> str:
            conn = factory(req.host, timeout=1)  # type: ignore[operator]
            captured["context"] = conn._context
            return "opened"

        monkeypatch.setattr(handler, "do_open", fake_do_open)
        assert handler.https_open(request) == "opened"
        assert captured["context"] is context


class TestPinConnectionFallback:
    """Multi-candidate pinning: ordered fallback across validated addresses."""

    def _conn(self):
        import http.client

        return http.client.HTTPConnection("example.test", 80)

    def test_first_candidate_wins_without_iteration(self, monkeypatch):
        import socket as _socket

        from runtime.egress_gate import _pin_connection

        calls = []

        def fake_create(addr, timeout=None, source_address=None):
            calls.append(addr)
            return object()

        monkeypatch.setattr(_socket, "create_connection", fake_create)
        conn = self._conn()
        _pin_connection(conn, ("10.0.0.1", "10.0.0.2"))
        conn._create_connection(("example.test", 80), None, None)
        assert calls == [("10.0.0.1", 80)]

    def test_fallback_to_second_candidate(self, monkeypatch):
        import socket as _socket

        from runtime.egress_gate import _pin_connection

        calls = []

        def fake_create(addr, timeout=None, source_address=None):
            calls.append(addr)
            if addr[0] == "10.0.0.1":
                raise OSError("refused")
            return object()

        monkeypatch.setattr(_socket, "create_connection", fake_create)
        conn = self._conn()
        _pin_connection(conn, ("10.0.0.1", "::1"))
        conn._create_connection(("example.test", 80), None, None)
        assert calls == [("10.0.0.1", 80), ("::1", 80)]

    def test_all_candidates_fail_raises_last(self, monkeypatch):
        import socket as _socket

        from runtime.egress_gate import _pin_connection

        def fake_create(addr, timeout=None, source_address=None):
            raise OSError(f"refused {addr[0]}")

        monkeypatch.setattr(_socket, "create_connection", fake_create)
        conn = self._conn()
        _pin_connection(conn, ("10.0.0.1", "10.0.0.2"))
        with pytest.raises(OSError, match="refused 10.0.0.2"):
            conn._create_connection(("example.test", 80), None, None)

    def test_empty_candidate_list_raises(self, monkeypatch):
        from runtime.egress_gate import _pin_connection

        conn = self._conn()
        _pin_connection(conn, ())
        with pytest.raises(OSError, match="pin list is empty"):
            conn._create_connection(("example.test", 80), None, None)

    def test_single_string_still_accepted(self, monkeypatch):
        import socket as _socket

        from runtime.egress_gate import _pin_connection

        calls = []

        def fake_create(addr, timeout=None, source_address=None):
            calls.append(addr)
            return object()

        monkeypatch.setattr(_socket, "create_connection", fake_create)
        conn = self._conn()
        _pin_connection(conn, "10.0.0.9")
        conn._create_connection(("example.test", 80), None, None)
        assert calls == [("10.0.0.9", 80)]
