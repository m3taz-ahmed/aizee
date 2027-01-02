"""Tests for runtime/auth_matrix.py — authorized access-control replay.

The blindness invariant is tested with canary values: no result serialization
may contain credential material or response bodies.
"""

import http.server
import json
import threading

import pytest

from runtime.auth_matrix import (
    MAX_ENDPOINTS,
    AuthMatrixRunner,
    CellClass,
    EndpointTemplate,
    ResponseCapture,
    _bodies_equal,
    _changed_json_fields,
    _is_denied,
    _private_fields_present,
    fingerprint_material,
    parse_plan,
    screen_endpoint,
)
from runtime.schemas import ValidationError
from runtime.session_vault import SessionVault

CANARY = "canary-secret-value-7f2e"
CANARY2 = "canary-bearer-token-91cd"


def _settings(**overrides):
    base = {
        "session_vault": True,
        "auth_matrix": True,
        "authorized_hosts": ["app.example.com"],
        "allow_mutating": False,
    }
    base.update(overrides)
    return base


@pytest.fixture()
def vault(tmp_path):
    v = SessionVault(tmp_path, enabled=True)
    v.put_session("owner", "app.example.com", cookies={"sid": CANARY}, headers={"Authorization": f"Bearer {CANARY2}"})
    v.put_session("userb", "app.example.com", cookies={"sid": "userb-session"})
    return v


def _plan_json(**overrides):
    plan = {
        "scheme": "https",
        "host": "app.example.com",
        "owner": "owner",
        "roles": ["userb"],
        "endpoints": [{"id": "profile", "method": "GET", "path": "/api/me"}],
    }
    plan.update(overrides)
    return json.dumps(plan)


def _runner(vault, settings=None, fetch=None, clock=None):
    return AuthMatrixRunner(vault, settings or _settings(), fetch=fetch or (lambda *a: ResponseCapture(200, {}, b"")), clock=clock or (lambda: 0.0))


class TestParsePlan:
    def test_valid_minimal(self):
        plan = parse_plan(_plan_json())
        assert plan.host == "app.example.com"
        assert plan.port == 443
        assert plan.scheme == "https"
        assert plan.endpoints[0].ident == "profile"
        assert plan.endpoints[0].method == "GET"

    def test_url_for_default_port(self):
        plan = parse_plan(_plan_json())
        assert plan.url_for("/x") == "https://app.example.com/x"

    def test_url_for_explicit_port(self):
        plan = parse_plan(_plan_json(port=8443))
        assert plan.url_for("/x") == "https://app.example.com:8443/x"

    def test_invalid_json(self):
        with pytest.raises(ValidationError, match="not valid JSON"):
            parse_plan("{oops")

    def test_non_object(self):
        with pytest.raises(ValidationError, match="JSON object"):
            parse_plan("[1]")

    def test_missing_owner(self):
        with pytest.raises(ValidationError, match="owner"):
            parse_plan(_plan_json(owner=""))

    def test_owner_repeated_as_role(self):
        with pytest.raises(ValidationError, match="must not repeat"):
            parse_plan(_plan_json(roles=["owner"]))

    def test_too_many_roles(self):
        with pytest.raises(ValidationError, match="too many roles"):
            parse_plan(_plan_json(roles=["a", "b", "c", "d"]))

    def test_roles_deduped(self):
        plan = parse_plan(_plan_json(roles=["userb", "userb", " userb "]))
        assert plan.roles == ("userb",)

    def test_bad_method(self):
        with pytest.raises(ValidationError, match="not replayable"):
            parse_plan(_plan_json(endpoints=[{"method": "TRACE", "path": "/x"}]))

    def test_path_must_start_with_slash(self):
        with pytest.raises(ValidationError, match="start with /"):
            parse_plan(_plan_json(endpoints=[{"method": "GET", "path": "x"}]))

    def test_endpoint_non_object(self):
        with pytest.raises(ValidationError, match="must be an object"):
            parse_plan(_plan_json(endpoints=["/x"]))

    def test_headers_non_object(self):
        with pytest.raises(ValidationError, match="headers must be an object"):
            parse_plan(_plan_json(endpoints=[{"method": "GET", "path": "/x", "headers": [1]}]))

    def test_body_non_string(self):
        with pytest.raises(ValidationError, match="body must be a string"):
            parse_plan(_plan_json(endpoints=[{"method": "GET", "path": "/x", "body": 5}]))

    def test_owner_observed_non_object(self):
        with pytest.raises(ValidationError, match="owner_observed must be an object"):
            parse_plan(_plan_json(endpoints=[{"method": "GET", "path": "/x", "owner_observed": []}]))

    def test_http_non_loopback_refused(self):
        with pytest.raises(ValidationError, match="loopback"):
            parse_plan(_plan_json(scheme="http"))

    def test_http_loopback_allowed(self):
        plan = parse_plan(_plan_json(scheme="http", host="localhost", port=8080))
        assert plan.scheme == "http"
        assert plan.port == 8080

    def test_bad_scheme(self):
        with pytest.raises(ValidationError, match="https or http"):
            parse_plan(_plan_json(scheme="ftp"))

    def test_port_not_integer(self):
        with pytest.raises(ValidationError, match="integer"):
            parse_plan(_plan_json(port="abc"))

    def test_port_out_of_range(self):
        with pytest.raises(ValidationError, match="out of range"):
            parse_plan(_plan_json(port=70000))

    def test_empty_endpoints(self):
        with pytest.raises(ValidationError, match="at least one endpoint"):
            parse_plan(_plan_json(endpoints=[]))

    def test_empty_host(self):
        with pytest.raises(ValidationError, match="bare hostname"):
            parse_plan(_plan_json(host=""))

    def test_host_with_slash(self):
        with pytest.raises(ValidationError, match="bare hostname"):
            parse_plan(_plan_json(host="example.com/evil"))

    def test_auto_ident(self):
        plan = parse_plan(_plan_json(endpoints=[{"method": "GET", "path": "/x"}]))
        assert plan.endpoints[0].ident == "ep1"


class TestScreening:
    def test_logout_refused(self):
        ep = EndpointTemplate("x", "GET", "/account/logout")
        assert any("logout" in r for r in screen_endpoint(ep))

    def test_signout_segment_refused(self):
        ep = EndpointTemplate("x", "POST", "/signout")
        assert screen_endpoint(ep)

    def test_credential_in_query(self):
        ep = EndpointTemplate("x", "GET", "/cb?token=abc")
        assert any("credential" in r for r in screen_endpoint(ep))

    def test_credential_in_body(self):
        ep = EndpointTemplate("x", "POST", "/login", body="password=hunter2")
        assert screen_endpoint(ep)

    def test_clean_sendable(self):
        ep = EndpointTemplate("x", "GET", "/api/orders/7?expand=items")
        assert screen_endpoint(ep) == []


class TestComparisonPrimitives:
    def test_bodies_byte_equal(self):
        assert _bodies_equal(b"abc", b"abc")

    def test_bodies_json_semantic(self):
        assert _bodies_equal(b'{"a":1,"b":2}', b'{ "b": 2, "a": 1 }')

    def test_bodies_json_big_ints(self):
        big = 2**63 + 7
        a = json.dumps({"id": big}).encode()
        b = json.dumps({"id": big}, indent=2).encode()
        assert _bodies_equal(a, b)

    def test_bodies_different(self):
        assert not _bodies_equal(b'{"a":1}', b'{"a":2}')

    def test_bodies_non_json_bytes(self):
        assert not _bodies_equal(b"<html>a</html>", b"<html>b</html>")

    def test_changed_fields_names_only(self):
        changed, truncated = _changed_json_fields(b'{"a":1,"b":2}', b'{"a":9,"b":2,"c":3}')
        assert sorted(changed) == ["a", "c"]
        assert not truncated

    def test_changed_fields_truncated(self):
        owner = json.dumps({f"k{i}": 1 for i in range(25)}).encode()
        other = json.dumps({f"k{i}": 2 for i in range(25)}).encode()
        changed, truncated = _changed_json_fields(owner, other)
        assert len(changed) == 20
        assert truncated

    def test_changed_fields_non_json(self):
        assert _changed_json_fields(b"<a>", b"<b>") == ([], False)

    def test_private_fields_detected(self):
        assert _private_fields_present(b'{"email":"x@y.z","name":"n"}')

    def test_private_fields_absent(self):
        assert not _private_fields_present(b'{"name":"n","total":3}')

    def test_private_fields_non_json(self):
        assert not _private_fields_present(b"plain text")

    def test_denied_statuses(self):
        for status in (401, 403, 404, 407, 410):
            assert _is_denied(ResponseCapture(status, {}, b""))

    def test_login_redirect_denied(self):
        cap = ResponseCapture(302, {"Location": "/login"}, b"")
        assert _is_denied(cap)

    def test_non_login_redirect_not_denied(self):
        cap = ResponseCapture(302, {"Location": "/orders/7"}, b"")
        assert not _is_denied(cap)

    def test_login_form_200_denied(self):
        cap = ResponseCapture(200, {}, b'<html><form><input type="password" name="pw"></form></html>')
        assert _is_denied(cap)

    def test_normal_200_not_denied(self):
        assert not _is_denied(ResponseCapture(200, {}, b'{"ok":true}'))

    def test_fingerprint_format_and_stability(self):
        fp1 = fingerprint_material({"a": "1"}, {"X-H": "v"})
        fp2 = fingerprint_material({"a": "1"}, {"x-h": "v"})
        fp3 = fingerprint_material({"a": "2"}, {})
        assert fp1.startswith("auth:") and len(fp1) == 13
        assert fp1 == fp2  # header names case-insensitive
        assert fp1 != fp3


class TestGates:
    def test_disabled_refused(self, vault):
        runner = _runner(vault, settings=_settings(auth_matrix=False))
        with pytest.raises(ValidationError, match="disabled"):
            runner.run(parse_plan(_plan_json()))

    def test_unauthorized_host_refused(self, vault):
        runner = _runner(vault, settings=_settings(authorized_hosts=["other.example.com"]))
        with pytest.raises(ValidationError, match="authorized_hosts"):
            runner.run(parse_plan(_plan_json()))

    def test_mutating_requires_gate(self, vault):
        plan = parse_plan(_plan_json(endpoints=[{"method": "DELETE", "path": "/orders/7", "owner_observed": {"status": 302, "location": "/orders"}}]))
        runner = _runner(vault, settings=_settings())
        with pytest.raises(ValidationError, match="allow_mutating"):
            runner.run(plan)

    def test_too_many_endpoints(self, vault):
        eps = [{"method": "GET", "path": f"/x{i}"} for i in range(MAX_ENDPOINTS + 1)]
        runner = _runner(vault)
        with pytest.raises(ValidationError, match="too many endpoints"):
            runner.run(parse_plan(_plan_json(endpoints=eps)))

    def test_too_many_mutating(self, vault):
        eps = [{"method": "DELETE", "path": f"/x{i}", "owner_observed": {"status": 200}} for i in range(5)]
        runner = _runner(vault, settings=_settings(allow_mutating=True))
        with pytest.raises(ValidationError, match="too many mutating"):
            runner.run(parse_plan(_plan_json(endpoints=eps)))

    def test_total_request_cap(self, vault):
        eps = [{"method": "GET", "path": f"/x{i}"} for i in range(22)]
        plan = parse_plan(_plan_json(endpoints=eps, roles=["a", "b", "c"]))
        runner = _runner(vault)
        with pytest.raises(ValidationError, match="request cap"):
            runner.run(plan)


class _FakeFetch:
    """Scripted fetch — maps (method, path-suffix) or callable rules to captures."""

    def __init__(self):
        self.calls = []
        self.rules = {}

    def add(self, path, capture):
        self.rules[path] = capture

    def __call__(self, method, url, headers, body):
        self.calls.append({"method": method, "url": url, "headers": dict(headers), "body": body})
        path = "/" + url.split("/", 3)[-1]
        capture = self.rules.get(path)
        if callable(capture):
            return capture(method, url, headers, body)
        return capture or ResponseCapture(404, {}, b"not found")


def _no_canary_leak(result):
    blob = json.dumps(result.to_dict())
    assert CANARY not in blob
    assert CANARY2 not in blob
    assert "userb-session" not in blob


class TestRunnerSafeMethods:
    def test_access_gap_lead(self, vault):
        owner_body = b'{"id":7,"email":"owner@example.com","plan":"pro"}'
        fetch = _FakeFetch()

        def route(method, url, headers, body):
            if "sid" not in headers.get("Cookie", ""):
                return ResponseCapture(401, {}, b"unauthorized")  # anon
            if headers["Cookie"] == f"sid={CANARY}" or f"sid={CANARY}" in headers.get("Cookie", ""):
                return ResponseCapture(200, {}, owner_body)  # owner
            return ResponseCapture(200, {}, owner_body)  # userb gets owner's content!

        fetch.rules["/api/me"] = route
        runner = _runner(vault, fetch=fetch)
        result = runner.run(parse_plan(_plan_json()))
        cells = {(c.endpoint, c.role): c for c in result.cells}
        assert cells[("profile", "userb")].classification is CellClass.ACCESS_GAP
        assert cells[("profile", "anon")].classification is CellClass.DENIED
        _no_canary_leak(result)

    def test_public_identical(self, vault):
        fetch = _FakeFetch()
        fetch.add("/api/me", ResponseCapture(200, {}, b'{"version":"1.0"}'))
        runner = _runner(vault, fetch=fetch)
        result = runner.run(parse_plan(_plan_json()))
        cells = {(c.endpoint, c.role): c for c in result.cells}
        assert cells[("profile", "anon")].classification is CellClass.PUBLIC_IDENTICAL
        # role on a public endpoint carries no discrimination signal
        assert cells[("profile", "userb")].classification is CellClass.INCONCLUSIVE

    def test_anon_private_fields_gap(self, vault):
        body = b'{"email":"a@b.c","name":"n"}'
        fetch = _FakeFetch()
        fetch.add("/api/me", ResponseCapture(200, {}, body))
        runner = _runner(vault, fetch=fetch)
        result = runner.run(parse_plan(_plan_json()))
        cells = {(c.endpoint, c.role): c for c in result.cells}
        assert cells[("profile", "anon")].classification is CellClass.ACCESS_GAP

    def test_role_denied(self, vault):
        def route(method, url, headers, body):
            cookie = headers.get("Cookie", "")
            if CANARY in cookie:
                return ResponseCapture(200, {}, b'{"data":"x"}')
            if "userb-session" in cookie:
                return ResponseCapture(403, {}, b"forbidden")
            return ResponseCapture(401, {}, b"")

        fetch = _FakeFetch()
        fetch.rules["/api/me"] = route
        runner = _runner(vault, fetch=fetch)
        result = runner.run(parse_plan(_plan_json()))
        cells = {(c.endpoint, c.role): c for c in result.cells}
        assert cells[("profile", "userb")].classification is CellClass.DENIED

    def test_owner_denied_marks_all_inconclusive(self, vault):
        fetch = _FakeFetch()
        fetch.add("/api/me", ResponseCapture(401, {}, b""))
        runner = _runner(vault, fetch=fetch)
        result = runner.run(parse_plan(_plan_json()))
        assert all(c.classification is CellClass.INCONCLUSIVE for c in result.cells)
        owner_cell = next(c for c in result.cells if c.role == "owner")
        assert "expired" in owner_cell.reasons[0]
        # role requests never sent — no baseline to compare against
        assert result.requests_made == 1

    def test_rate_limit_stops_run(self, vault):
        fetch = _FakeFetch()
        fetch.add("/api/me", ResponseCapture(429, {}, b""))
        fetch.add("/api/other", ResponseCapture(200, {}, b"{}"))
        plan = parse_plan(_plan_json(endpoints=[
            {"id": "a", "method": "GET", "path": "/api/me"},
            {"id": "b", "method": "GET", "path": "/api/other"},
        ]))
        runner = _runner(vault, fetch=fetch)
        result = runner.run(plan)
        assert result.stopped_early == "rate limited by the target"
        assert not any(c.endpoint == "b" for c in result.cells)

    def test_consecutive_transport_failures_stop(self, vault):
        fetch = _FakeFetch()
        fetch.add("/api/me", ResponseCapture(0, {}, b"", transport_error="conn reset"))
        plan = parse_plan(_plan_json(endpoints=[
            {"id": "a", "method": "GET", "path": "/api/me"},
            {"id": "b", "method": "GET", "path": "/api/me"},
            {"id": "c", "method": "GET", "path": "/api/me"},
        ]))
        runner = _runner(vault, fetch=fetch)
        result = runner.run(plan)
        assert "transport failures" in result.stopped_early

    def test_different_content_inconclusive(self, vault):
        def route(method, url, headers, body):
            cookie = headers.get("Cookie", "")
            if CANARY in cookie:
                return ResponseCapture(200, {}, b'{"id":7,"name":"owner"}')
            if "userb-session" in cookie:
                return ResponseCapture(200, {}, b'{"id":8,"name":"userb"}')
            return ResponseCapture(401, {}, b"")

        fetch = _FakeFetch()
        fetch.rules["/api/me"] = route
        runner = _runner(vault, fetch=fetch)
        result = runner.run(parse_plan(_plan_json()))
        cells = {(c.endpoint, c.role): c for c in result.cells}
        userb = cells[("profile", "userb")]
        assert userb.classification is CellClass.INCONCLUSIVE
        assert "differs" in userb.reasons[0]
        assert "id" in userb.changed_fields

    def test_screened_endpoint_not_sent(self, vault):
        fetch = _FakeFetch()
        plan = parse_plan(_plan_json(endpoints=[{"id": "lo", "method": "GET", "path": "/account/logout"}]))
        runner = _runner(vault, fetch=fetch)
        result = runner.run(plan)
        assert all("not sent" in c.reasons[0] for c in result.cells)
        assert result.requests_made == 0


class TestRunnerMutations:
    def _mutation_plan(self, observed=None):
        return parse_plan(_plan_json(endpoints=[{
            "id": "del", "method": "DELETE", "path": "/orders/7",
            "owner_observed": observed or {"status": 302, "location": "https://app.example.com/orders"},
        }]))

    def test_owner_mutation_never_replayed(self, vault):
        fetch = _FakeFetch()
        fetch.add("/orders/7", ResponseCapture(403, {}, b""))
        runner = _runner(vault, settings=_settings(allow_mutating=True), fetch=fetch)
        result = runner.run(self._mutation_plan())
        owner_cookie_calls = [c for c in fetch.calls if CANARY in c.get("headers", {}).get("Cookie", "")]
        assert owner_cookie_calls == []
        _no_canary_leak(result)

    def test_missing_owner_observed_inconclusive(self, vault):
        fetch = _FakeFetch()
        plan = parse_plan(_plan_json(endpoints=[{"id": "del", "method": "DELETE", "path": "/orders/7"}]))
        runner = _runner(vault, settings=_settings(allow_mutating=True), fetch=fetch)
        result = runner.run(plan)
        assert all(c.classification is CellClass.INCONCLUSIVE for c in result.cells)
        assert result.requests_made == 0

    def test_mutation_accepted_is_gap_and_halts(self, vault):
        def route(method, url, headers, body):
            cookie = headers.get("Cookie", "")
            if "userb-session" in cookie:
                return ResponseCapture(302, {"Location": "https://app.example.com/orders"}, b"")
            return ResponseCapture(403, {}, b"")

        fetch = _FakeFetch()
        fetch.rules["/orders/7"] = route
        plan = parse_plan(_plan_json(
            roles=["userb", "userc"],
            endpoints=[{"id": "del", "method": "DELETE", "path": "/orders/7",
                        "owner_observed": {"status": 302, "location": "https://app.example.com/orders"}}],
        ))
        vault.put_session("userc", "app.example.com", cookies={"sid": "userc-session"})
        runner = _runner(vault, settings=_settings(allow_mutating=True), fetch=fetch)
        result = runner.run(plan)
        cells = {(c.endpoint, c.role): c for c in result.cells}
        assert cells[("del", "userb")].classification is CellClass.ACCESS_GAP
        # row halted — userc never attempted after an accepted mutation
        assert ("del", "userc") not in cells

    def test_mutation_denied(self, vault):
        fetch = _FakeFetch()
        fetch.add("/orders/7", ResponseCapture(403, {}, b""))
        runner = _runner(vault, settings=_settings(allow_mutating=True), fetch=fetch)
        result = runner.run(self._mutation_plan())
        cells = {(c.endpoint, c.role): c for c in result.cells}
        assert cells[("del", "userb")].classification is CellClass.DENIED

    def test_mutation_maybe_halts_row(self, vault):
        fetch = _FakeFetch()
        fetch.add("/orders/7", ResponseCapture(500, {}, b""))
        runner = _runner(vault, settings=_settings(allow_mutating=True), fetch=fetch)
        result = runner.run(self._mutation_plan())
        role_cell = next(c for c in result.cells if c.role == "anon")
        assert role_cell.classification is CellClass.INCONCLUSIVE
        assert "may have been applied" in role_cell.reasons[0]

    def test_mutation_2xx_accepted(self, vault):
        fetch = _FakeFetch()
        fetch.add("/orders/7", ResponseCapture(204, {}, b""))
        runner = _runner(vault, settings=_settings(allow_mutating=True), fetch=fetch)
        result = runner.run(self._mutation_plan())
        anon_cell = next(c for c in result.cells if c.role == "anon")
        assert anon_cell.classification is CellClass.ACCESS_GAP


class TestLedgerAndBlindness:
    def test_ledger_written_blind(self, vault, tmp_path):
        ledger = tmp_path / "ledger.jsonl"
        fetch = _FakeFetch()
        fetch.add("/api/me", ResponseCapture(200, {}, b"{}"))
        runner = AuthMatrixRunner(vault, _settings(), fetch=fetch, ledger_path=ledger)
        runner.run(parse_plan(_plan_json()))
        content = ledger.read_text(encoding="utf-8")
        entry = json.loads(content.strip())
        assert entry["host"] == "app.example.com"
        assert CANARY not in content
        assert CANARY2 not in content

    def test_ledger_failure_never_blocks(self, vault, tmp_path):
        ledger = tmp_path / "a-directory"  # opening a directory for append raises OSError
        ledger.mkdir()
        fetch = _FakeFetch()
        fetch.add("/api/me", ResponseCapture(200, {}, b"{}"))
        runner = AuthMatrixRunner(vault, _settings(), fetch=fetch, ledger_path=ledger)
        result = runner.run(parse_plan(_plan_json()))
        assert result.cells  # run completed despite the unwritable ledger

    def test_result_serialization_shape(self, vault):
        fetch = _FakeFetch()
        fetch.add("/api/me", ResponseCapture(200, {}, b"{}"))
        runner = _runner(vault, fetch=fetch)
        data = runner.run(parse_plan(_plan_json())).to_dict()
        assert "reminder" in data
        assert "never vulnerability verdicts" in data["reminder"]
        assert isinstance(data["cells"], list)
        assert data["class_counts"]


class TestTimeAndBudgetCaps:
    def test_time_cap(self, vault):
        moments = iter([0.0, 0.0, 300.0, 300.0, 300.0, 300.0, 300.0, 300.0])
        fetch = _FakeFetch()
        fetch.add("/api/me", ResponseCapture(200, {}, b"{}"))
        plan = parse_plan(_plan_json(endpoints=[
            {"id": "a", "method": "GET", "path": "/api/me"},
            {"id": "b", "method": "GET", "path": "/api/me"},
        ]))
        runner = AuthMatrixRunner(vault, _settings(), fetch=fetch, clock=lambda: next(moments, 300.0))
        result = runner.run(plan)
        assert result.stopped_early == "time cap reached"


class TestGapBranches:
    def test_roles_non_list(self):
        with pytest.raises(ValidationError, match="list of session labels"):
            parse_plan(_plan_json(roles="userb"))

    def test_redirect_location_case_insensitive_header(self):
        cap = ResponseCapture(302, {"LOCATION": "/login"}, b"")
        assert _is_denied(cap)

    def test_redirect_without_location_not_denied(self):
        cap = ResponseCapture(302, {}, b"")
        assert not _is_denied(cap)

    def test_mutation_redirect_mismatch_inconclusive(self, vault):
        """A redirect that does not match the owner baseline means maybe-applied — row halts."""
        fetch = _FakeFetch()
        fetch.add("/orders/7", ResponseCapture(302, {"Location": "https://app.example.com/elsewhere"}, b""))
        runner = _runner(vault, settings=_settings(allow_mutating=True), fetch=fetch)
        plan = parse_plan(_plan_json(endpoints=[{
            "id": "del", "method": "DELETE", "path": "/orders/7",
            "owner_observed": {"status": 302, "location": "https://app.example.com/orders"},
        }]))
        result = runner.run(plan)
        anon_cell = next(c for c in result.cells if c.role == "anon")
        assert anon_cell.classification is CellClass.INCONCLUSIVE
        assert "may have been applied" in anon_cell.reasons[0]

    def test_mutation_neither_accepted_nor_denied(self, vault):
        """A plain 400 is neither acceptance nor a clear denial."""
        fetch = _FakeFetch()
        fetch.add("/orders/7", ResponseCapture(400, {}, b"bad request"))
        runner = _runner(vault, settings=_settings(allow_mutating=True), fetch=fetch)
        plan = parse_plan(_plan_json(endpoints=[{
            "id": "del", "method": "DELETE", "path": "/orders/7",
            "owner_observed": {"status": 302, "location": "https://app.example.com/orders"},
        }]))
        result = runner.run(plan)
        anon_cell = next(c for c in result.cells if c.role == "anon")
        assert anon_cell.classification is CellClass.INCONCLUSIVE
        assert "neither accepted nor a clear denial" in anon_cell.reasons[0]

    def test_safe_transport_failure_inconclusive(self, vault):
        def route(method, url, headers, body):
            cookie = headers.get("Cookie", "")
            if CANARY in cookie:
                return ResponseCapture(200, {}, b'{"x":1}')
            return ResponseCapture(0, {}, b"", transport_error="conn reset")

        fetch = _FakeFetch()
        fetch.rules["/api/me"] = route
        runner = _runner(vault, fetch=fetch)
        result = runner.run(parse_plan(_plan_json()))
        anon_cell = next(c for c in result.cells if c.role == "anon")
        assert anon_cell.classification is CellClass.INCONCLUSIVE
        assert "transport failure" in anon_cell.reasons

    def test_safe_server_error_inconclusive(self, vault):
        def route(method, url, headers, body):
            cookie = headers.get("Cookie", "")
            if CANARY in cookie:
                return ResponseCapture(200, {}, b'{"x":1}')
            return ResponseCapture(503, {}, b"")

        fetch = _FakeFetch()
        fetch.rules["/api/me"] = route
        runner = _runner(vault, fetch=fetch)
        result = runner.run(parse_plan(_plan_json()))
        anon_cell = next(c for c in result.cells if c.role == "anon")
        assert "server error" in anon_cell.reasons

    def test_rate_limit_on_role_stops_run(self, vault):
        def route(method, url, headers, body):
            cookie = headers.get("Cookie", "")
            if CANARY in cookie:
                return ResponseCapture(200, {}, b'{"x":1}')
            return ResponseCapture(429, {}, b"")

        fetch = _FakeFetch()
        fetch.rules["/api/me"] = route
        plan = parse_plan(_plan_json(endpoints=[
            {"id": "a", "method": "GET", "path": "/api/me"},
            {"id": "b", "method": "GET", "path": "/api/me"},
        ]))
        runner = _runner(vault, fetch=fetch)
        result = runner.run(plan)
        assert result.stopped_early == "rate limited by the target"

    def test_second_endpoint_owner_failure_uses_budget(self, vault):
        """Transport-failure budget accumulates across endpoints — trailing assignment fires."""
        calls = {"n": 0}

        def route(method, url, headers, body):
            calls["n"] += 1
            return ResponseCapture(0, {}, b"", transport_error="reset")

        fetch = _FakeFetch()
        fetch.rules["/api/me"] = route
        plan = parse_plan(_plan_json(endpoints=[
            {"id": "a", "method": "GET", "path": "/api/me"},
            {"id": "b", "method": "GET", "path": "/api/me"},
            {"id": "c", "method": "GET", "path": "/api/me"},
        ]))
        runner = _runner(vault, fetch=fetch)
        result = runner.run(plan)
        assert "transport failures" in result.stopped_early


# ---------------------------------------------------------------------------
# Production transport — real loopback server through the real egress gate
# ---------------------------------------------------------------------------




class _MatrixHandler(http.server.BaseHTTPRequestHandler):
    def _send(self, status, body=b"", extra=None):
        self.send_response(status)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/redirect":
            self._send(302, b"", {"Location": "/login"})
            return
        if self.path == "/api/me":
            cookie = self.headers.get("Cookie", "")
            if "owner-sid" in cookie:
                self._send(200, b'{"id": 7, "name": "owner"}', {"Content-Type": "application/json"})
                return
            self._send(401, b"unauthorized")
            return
        self._send(404, b"nope")

    def log_message(self, *args):
        pass


@pytest.fixture()
def loopback_server():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _MatrixHandler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield port
    server.shutdown()


@pytest.mark.slow
class TestProductionTransport:
    def test_end_to_end_real_gate(self, vault, loopback_server):
        """Full production path: real egress gate, pinned connect, vault injection, no redirects."""
        port = loopback_server
        vault.put_session("owner", "localhost", cookies={"sid": "owner-sid"})
        settings = _settings(authorized_hosts=["localhost"])
        plan = parse_plan(json.dumps({
            "scheme": "http", "host": "localhost", "port": port,
            "owner": "owner", "roles": ["userb"],
            "endpoints": [{"id": "me", "method": "GET", "path": "/api/me"}],
        }))
        # userb has no localhost material — expect the vault failure to surface
        vault.put_session("userb", "localhost", cookies={"sid": "userb-sid"})
        runner = AuthMatrixRunner(vault, settings)  # fetch=None — production path
        result = runner.run(plan)
        cells = {(c.endpoint, c.role): c for c in result.cells}
        assert cells[("me", "owner")].status == 200
        assert cells[("me", "anon")].classification is CellClass.DENIED
        assert result.requests_made == 3

    def test_redirect_not_followed(self, vault, loopback_server):
        port = loopback_server
        vault.put_session("owner", "localhost", cookies={"sid": "owner-sid"})
        settings = _settings(authorized_hosts=["localhost"])
        plan = parse_plan(json.dumps({
            "scheme": "http", "host": "localhost", "port": port,
            "owner": "owner", "roles": [],
            "endpoints": [{"id": "redir", "method": "GET", "path": "/redirect"}],
        }))
        runner = AuthMatrixRunner(vault, settings)
        result = runner.run(plan)
        owner_cell = next(c for c in result.cells if c.role == "owner")
        # 302 to /login is a denial signal — and proves the redirect was NOT followed
        assert owner_cell.status in (0, 302)
        if owner_cell.status == 302:
            assert "expired" in owner_cell.reasons[0] or "baseline" in owner_cell.reasons[0]

    def test_transport_error_capture(self, vault):
        """A closed port yields a captured transport error, not an exception."""
        vault.put_session("owner", "localhost", cookies={"sid": "owner-sid"})
        settings = _settings(authorized_hosts=["localhost"])
        plan = parse_plan(json.dumps({
            "scheme": "http", "host": "localhost", "port": 1,  # nothing listens on port 1
            "owner": "owner", "roles": [],
            "endpoints": [{"id": "x", "method": "GET", "path": "/api/me"}],
        }))
        runner = AuthMatrixRunner(vault, settings)
        result = runner.run(plan)
        assert result.cells  # completed without raising
        owner_cell = next(c for c in result.cells if c.role == "owner")
        assert owner_cell.classification is CellClass.INCONCLUSIVE

    def test_vault_disabled_refused_in_production(self, tmp_path):
        disabled_vault = SessionVault(tmp_path, enabled=False)
        settings = _settings(authorized_hosts=["localhost"])
        plan = parse_plan(json.dumps({
            "scheme": "http", "host": "localhost", "port": 8080,
            "owner": "owner", "roles": [],
            "endpoints": [{"id": "x", "method": "GET", "path": "/api/me"}],
        }))
        runner = AuthMatrixRunner(disabled_vault, settings)
        with pytest.raises(ValidationError, match="vault is disabled"):
            runner.run(plan)


class TestErrorBodyReadFallback:
    def test_broken_error_body_yields_empty_payload(self, monkeypatch):
        """An HTTPError whose body stream dies mid-read still produces a capture."""
        import urllib.error

        from runtime.auth_matrix import default_fetch

        class _BrokenFp:
            def read(self, *args):
                raise OSError("stream died")

        class _StubOpener:
            def open(self, req, timeout=None):
                raise urllib.error.HTTPError(req.full_url, 500, "err", None, _BrokenFp())

        monkeypatch.setattr("urllib.request.build_opener", lambda *a: _StubOpener())

        class _Gate:
            def evaluate(self, url):
                return None

        fetch = default_fetch(_Gate())
        capture = fetch("GET", "http://localhost:9/x", {}, b"")
        assert capture.status == 500
        assert capture.body == b""
        assert capture.headers == {}
