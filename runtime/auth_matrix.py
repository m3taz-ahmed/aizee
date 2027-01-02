"""Authorization-matrix replay for authorized access-control testing.

Tests whether endpoints enforce object- and function-level authorization by
replaying operator-authored request templates under several vault-held
identities and comparing each answer against the owner's. Inspired by the
ARTEX AuthMatrix design — implemented clean-room against aiZee's vault,
egress gate, and settings governance.

Design invariants:

- **Leads, never verdicts.** A cell class is a signal for the operator to
  investigate manually; this module never declares a vulnerability.
- **Blind output.** Results carry labels, credential fingerprints
  (``auth:<8 hex>``), statuses, byte sizes, and changed JSON field *names* —
  never a credential value or response body.
- **Fail-closed gates.** Every run requires ``security_testing.auth_matrix``,
  the target host in ``security_testing.authorized_hosts``, safe methods
  unless ``security_testing.allow_mutating``, exact-host egress scoping, and
  an enabled vault — in that order.
- **Hard caps.** Small fixed limits on endpoints, total requests, mutating
  endpoints, wall-clock, and consecutive transport failures. One request at
  a time, redirects never followed, rate-limit answers stop the run.
- **Mutation discipline.** The owner's mutating request is never replayed
  (re-execution could double-apply the action); the operator declares the
  observed owner baseline in the template. A mutating row stops at the first
  identity whose request was or may have been applied.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, NoReturn, cast

from runtime.egress_gate import EgressGate, EgressPolicy, scoped_allow_rule_for_url
from runtime.schemas import ValidationError

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
DENIAL_STATUSES = frozenset({401, 403, 404, 407, 410})

MAX_ENDPOINTS = 24
MAX_REQUESTS = 64
MAX_MUTATING_ENDPOINTS = 4
MAX_ROLES = 3
TIME_CAP_SECONDS = 240.0
MAX_CONSECUTIVE_TRANSPORT_FAILURES = 2
LOGIN_FORM_SCAN_BYTES = 65536
MAX_CHANGED_FIELDS = 20

LEDGER_FILENAME = "authmatrix-runs.jsonl"

LOGIN_PATH_MARKERS = ("login", "signin", "sign-in", "logon")
LOGOUT_SEGMENTS = frozenset({"logout", "signout", "log-out", "sign-out", "logoff"})
CREDENTIAL_KEY_MARKERS = ("password=", "token=", "secret=", "api_key=", "apikey=", "session=", "passwd=")
PRIVATE_FIELD_NAMES = frozenset(
    {
        "email", "phone", "ssn", "token", "secret", "password", "address",
        "dob", "birthdate", "birth_date", "iban", "card", "national_id",
    }
)


def _fail(message: str, **context: Any) -> NoReturn:
    raise ValidationError(f"authmatrix: {message}", context={k: v for k, v in context.items() if v is not None})


class CellClass(str, Enum):
    """One answer's classification — a lead for the operator, never a verdict."""

    ACCESS_GAP = "access_gap"
    DENIED = "denied"
    PUBLIC_IDENTICAL = "public_identical"
    INCONCLUSIVE = "inconclusive"


@dataclass(frozen=True)
class EndpointTemplate:
    """One replayable request shape. ``path`` carries the query string."""

    ident: str
    method: str
    path: str
    headers: dict[str, str] = field(default_factory=dict)
    body: str = ""
    owner_observed: dict[str, Any] = field(default_factory=dict)

    @property
    def mutating(self) -> bool:
        return self.method in MUTATING_METHODS


@dataclass(frozen=True)
class MatrixPlan:
    scheme: str
    host: str
    port: int
    owner: str
    roles: tuple[str, ...]
    endpoints: tuple[EndpointTemplate, ...]

    def url_for(self, path: str) -> str:
        default = 443 if self.scheme == "https" else 80
        authority = self.host if self.port == default else f"{self.host}:{self.port}"
        return f"{self.scheme}://{authority}{path}"


@dataclass
class ResponseCapture:
    """Internal answer record — bodies stay inside the engine."""

    status: int
    headers: dict[str, str]
    body: bytes
    transport_error: str = ""


@dataclass
class Cell:
    """One blind matrix cell — the output unit."""

    endpoint: str
    role: str
    fingerprint: str
    classification: CellClass
    status: int = 0
    size: int = 0
    reasons: list[str] = field(default_factory=list)
    changed_fields: list[str] = field(default_factory=list)
    fields_truncated: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "endpoint": self.endpoint,
            "role": self.role,
            "fingerprint": self.fingerprint,
            "class": self.classification.value,
            "status": self.status,
            "size": self.size,
            "reasons": self.reasons,
            "changed_fields": self.changed_fields,
            "fields_truncated": self.fields_truncated,
        }


@dataclass
class MatrixResult:
    """The blind run output — safe to serialize in full."""

    host: str
    cells: list[Cell]
    stopped_early: str = ""
    requests_made: int = 0

    def to_dict(self) -> dict[str, Any]:
        counts: dict[str, int] = {}
        for cell in self.cells:
            counts[cell.classification.value] = counts.get(cell.classification.value, 0) + 1
        return {
            "host": self.host,
            "requests_made": self.requests_made,
            "stopped_early": self.stopped_early,
            "class_counts": counts,
            "cells": [c.to_dict() for c in self.cells],
            "reminder": "classes are leads for manual investigation, never vulnerability verdicts",
        }


# ---------------------------------------------------------------------------
# Plan parsing and validation
# ---------------------------------------------------------------------------


def _validate_host(host: str) -> str:
    host = host.strip().lower()
    if not host or any(c in host for c in " /\\"):
        _fail("host must be a bare hostname", host=host)
    return host


def _is_loopback_host(host: str) -> bool:
    return host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".localhost")


def parse_endpoint(raw: object, index: int) -> EndpointTemplate:
    if not isinstance(raw, dict):
        _fail("endpoint must be an object", index=index)
    ident = str(raw.get("id") or f"ep{index + 1}")
    method = str(raw.get("method", "GET")).upper()
    if method not in SAFE_METHODS and method not in MUTATING_METHODS:
        _fail("endpoint method is not replayable", endpoint=ident, method=method)
    path = str(raw.get("path", ""))
    if not path.startswith("/"):
        _fail("endpoint path must start with /", endpoint=ident)
    headers = raw.get("headers", {})
    if not isinstance(headers, dict):
        _fail("endpoint headers must be an object", endpoint=ident)
    body = raw.get("body", "")
    if not isinstance(body, str):
        _fail("endpoint body must be a string", endpoint=ident)
    owner_observed = raw.get("owner_observed", {})
    if not isinstance(owner_observed, dict):
        _fail("owner_observed must be an object", endpoint=ident)
    return EndpointTemplate(
        ident=ident,
        method=method,
        path=path,
        headers={str(k): str(v) for k, v in headers.items()},
        body=body,
        owner_observed=owner_observed,
    )


def parse_plan(document: str) -> MatrixPlan:
    """Parse and validate a plan JSON document — structural checks only."""
    try:
        raw = json.loads(document)
    except json.JSONDecodeError as exc:
        _fail("plan is not valid JSON", error=str(exc))
    if not isinstance(raw, dict):
        _fail("plan must be a JSON object")
    host = _validate_host(str(raw.get("host", "")))
    scheme = str(raw.get("scheme", "https")).lower()
    if scheme not in {"https", "http"}:
        _fail("scheme must be https or http", scheme=scheme)
    if scheme == "http" and not _is_loopback_host(host):
        _fail("plain http is only allowed for loopback targets", host=host)
    try:
        port = int(raw.get("port", 443 if scheme == "https" else 80))
    except (TypeError, ValueError):
        _fail("port must be an integer")
    if not 1 <= port <= 65535:
        _fail("port out of range", port=port)
    owner = str(raw.get("owner", "")).strip()
    if not owner:
        _fail("plan needs an owner session label")
    roles = raw.get("roles", [])
    if not isinstance(roles, list) or not all(isinstance(r, str) and r.strip() for r in roles):
        _fail("roles must be a list of session labels")
    roles_clean = tuple(dict.fromkeys(r.strip() for r in roles))
    if len(roles_clean) > MAX_ROLES:
        _fail("too many roles", maximum=MAX_ROLES)
    if owner in roles_clean:
        _fail("owner must not repeat as a role")
    endpoints_raw = raw.get("endpoints", [])
    if not isinstance(endpoints_raw, list) or not endpoints_raw:
        _fail("plan needs at least one endpoint")
    endpoints = tuple(parse_endpoint(e, i) for i, e in enumerate(endpoints_raw))
    return MatrixPlan(
        scheme=scheme, host=host, port=port,
        owner=owner, roles=roles_clean, endpoints=endpoints,
    )


# ---------------------------------------------------------------------------
# Never-send screening
# ---------------------------------------------------------------------------


def screen_endpoint(ep: EndpointTemplate) -> list[str]:
    """Reasons an endpoint must never be replayed — empty means sendable."""
    reasons: list[str] = []
    segments = {seg.lower() for seg in urllib.parse.urlsplit(ep.path).path.split("/") if seg}
    if segments & LOGOUT_SEGMENTS:
        reasons.append("logout routes are never replayed")
    if "?" in ep.path or ep.body:
        query = ep.path.split("?", 1)[-1] if "?" in ep.path else ""
        haystack = (query + "\n" + ep.body).lower()
        if any(marker in haystack for marker in CREDENTIAL_KEY_MARKERS):
            reasons.append("credential-looking material in URL query or body")
    return reasons


# ---------------------------------------------------------------------------
# Response analysis — internal only, never serialized
# ---------------------------------------------------------------------------


def _decode_json(body: bytes) -> Any:
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def _bodies_equal(a: bytes, b: bytes) -> bool:
    """Semantic equality: JSON ignores whitespace and key order; else bytes."""
    if a == b:
        return True
    ja, jb = _decode_json(a), _decode_json(b)
    if ja is not None and jb is not None:
        return bool(ja == jb)
    return False


def _changed_json_fields(owner_body: bytes, other_body: bytes) -> tuple[list[str], bool]:
    """Top-level JSON field names whose values differ — names only, max 20."""
    ja, jb = _decode_json(owner_body), _decode_json(other_body)
    if not isinstance(ja, dict) or not isinstance(jb, dict):
        return [], False
    changed = sorted(k for k in set(ja) | set(jb) if ja.get(k, object()) != jb.get(k, object()))
    truncated = len(changed) > MAX_CHANGED_FIELDS
    return changed[:MAX_CHANGED_FIELDS], truncated


def _private_fields_present(body: bytes) -> bool:
    parsed = _decode_json(body)
    if not isinstance(parsed, dict):
        return False
    return bool({str(k).lower() for k in parsed} & PRIVATE_FIELD_NAMES)


def _redirect_location(capture: ResponseCapture) -> str:
    if capture.status not in (301, 302, 303, 307, 308):
        return ""
    for name, value in capture.headers.items():
        if name.lower() == "location":
            return value
    return ""


def _is_denied(capture: ResponseCapture) -> bool:
    """Heuristic denial detection — statuses, login redirects, login forms."""
    if capture.status in DENIAL_STATUSES:
        return True
    location = _redirect_location(capture)
    if location:
        target = urllib.parse.urlsplit(location).path.lower()
        if any(marker in target for marker in LOGIN_PATH_MARKERS):
            return True
    if capture.status == 200:
        probe = capture.body[:LOGIN_FORM_SCAN_BYTES].lower()
        if b'type="password"' in probe or b"type='password'" in probe or b'name="password"' in probe:
            return True
    return False


def fingerprint_material(cookies: dict[str, str], headers: dict[str, str]) -> str:
    """``auth:<8 hex>`` fingerprint — distinguishes credential sets without exposure."""
    canonical = json.dumps(
        {"cookies": sorted(cookies.items()), "headers": sorted((k.lower(), v) for k, v in headers.items())},
        sort_keys=True,
    )
    return "auth:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:8]


# ---------------------------------------------------------------------------
# Transport — pinned, scoped, no redirect following
# ---------------------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Redirects are the signal — never follow them."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


def default_fetch(gate: EgressGate, timeout: float = 30.0) -> Any:
    """Build the production fetch callable over the egress gate's pinned transport."""

    def fetch(method: str, url: str, headers: dict[str, str], body: bytes) -> ResponseCapture:
        # Evaluate first — fail-closed before any socket opens.
        gate.evaluate(url)
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _NoRedirect(),
            # Reuse the gate's pinned handlers so DNS-rebinding stays closed.
            *gate_handlers(gate),
        )
        req = urllib.request.Request(url, data=body or None, headers=headers, method=method)
        try:
            with opener.open(req, timeout=timeout) as resp:
                return ResponseCapture(
                    status=resp.status,
                    headers=dict(resp.headers.items()),
                    body=resp.read(2 * 1024 * 1024),
                )
        except urllib.error.HTTPError as exc:
            # Non-2xx — including unanswered redirects — is a normal answer here.
            try:
                payload = exc.read(2 * 1024 * 1024)
            except OSError:
                payload = b""
            return ResponseCapture(
                status=exc.code,
                headers=dict(exc.headers.items()) if exc.headers else {},
                body=payload,
            )
        except (OSError, urllib.error.URLError) as exc:
            return ResponseCapture(status=0, headers={}, body=b"", transport_error=str(exc)[:200])

    return fetch


def gate_handlers(gate: EgressGate) -> list[Any]:
    """The pinned connection handlers, reused from the egress gate internals."""
    from runtime.egress_gate import _PinnedHTTPHandler, _PinnedHTTPSHandler

    return [_PinnedHTTPHandler(gate), _PinnedHTTPSHandler(gate)]


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


class AuthMatrixRunner:
    """Gate-checked, capped, blind replay runner."""

    def __init__(
        self,
        vault: Any,
        security_settings: dict[str, Any],
        *,
        fetch: Any = None,
        ledger_path: Path | None = None,
        clock: Any = time.monotonic,
    ) -> None:
        self._vault = vault
        self._settings = security_settings
        self._fetch = fetch
        self._ledger_path = ledger_path
        self._clock = clock

    # -- gates ---------------------------------------------------------------

    def _check_gates(self, plan: MatrixPlan) -> None:
        if not self._settings.get("auth_matrix", False):
            _fail(
                "authorization-matrix replay is disabled — enable it in Dashboard → Settings → "
                "Security Testing after reading the authorization notice"
            )
        authorized = {str(h).strip().lower() for h in self._settings.get("authorized_hosts", [])}
        if plan.host not in authorized:
            _fail(
                "target host is not in the authorized_hosts boundary — declare authorization "
                "in Dashboard → Settings → Security Testing first",
                host=plan.host,
            )
        mutating = [ep for ep in plan.endpoints if ep.mutating]
        if mutating and not self._settings.get("allow_mutating", False):
            _fail(
                "plan carries mutating methods — requires the allow_mutating gate "
                "in Dashboard → Settings → Security Testing",
                count=len(mutating),
            )

    def _check_caps(self, plan: MatrixPlan) -> None:
        if len(plan.endpoints) > MAX_ENDPOINTS:
            _fail("too many endpoints", maximum=MAX_ENDPOINTS)
        mutating = sum(1 for ep in plan.endpoints if ep.mutating)
        if mutating > MAX_MUTATING_ENDPOINTS:
            _fail("too many mutating endpoints", maximum=MAX_MUTATING_ENDPOINTS)
        estimated = sum(
            (1 if not ep.mutating else 0) + 1 + len(plan.roles) for ep in plan.endpoints
        )
        if estimated > MAX_REQUESTS:
            _fail("plan exceeds the total request cap", estimated=estimated, maximum=MAX_REQUESTS)

    # -- credentials -----------------------------------------------------------

    def _material(self, label: str, host: str) -> dict[str, dict[str, str]]:
        if label == "anon":
            return {"cookies": {}, "headers": {}}
        return cast("dict[str, dict[str, str]]", self._vault.injection_material(label, host))

    def _build_headers(self, ep: EndpointTemplate, material: dict[str, dict[str, str]]) -> dict[str, str]:
        headers = dict(ep.headers)
        for name, value in material["headers"].items():
            headers[name] = value
        if material["cookies"]:
            cookie_header = "; ".join(f"{k}={v}" for k, v in sorted(material["cookies"].items()))
            existing = next((k for k in headers if k.lower() == "cookie"), None)
            headers[existing or "Cookie"] = (f"{headers[existing]}; " if existing else "") + cookie_header
        return headers

    # -- comparison ------------------------------------------------------------

    def _classify_safe(
        self,
        capture: ResponseCapture,
        owner: ResponseCapture,
        *,
        is_anon: bool,
        anon_was_denied: bool,
    ) -> tuple[CellClass, list[str], list[str], bool]:
        reasons: list[str] = []
        if capture.transport_error:
            return CellClass.INCONCLUSIVE, ["transport failure"], [], False
        if capture.status >= 500:
            return CellClass.INCONCLUSIVE, ["server error"], [], False
        if _is_denied(capture):
            return CellClass.DENIED, reasons, [], False
        changed, truncated = _changed_json_fields(owner.body, capture.body)
        if _bodies_equal(owner.body, capture.body):
            if is_anon:
                if _private_fields_present(owner.body):
                    reasons.append("anonymous answer holds private-looking fields")
                    return CellClass.ACCESS_GAP, reasons, changed, truncated
                return CellClass.PUBLIC_IDENTICAL, reasons, changed, truncated
            if anon_was_denied:
                reasons.append("identity received owner-equivalent content while anonymous was denied")
                return CellClass.ACCESS_GAP, reasons, changed, truncated
            reasons.append("endpoint appears public — no discrimination signal")
            return CellClass.INCONCLUSIVE, reasons, changed, truncated
        reasons.append("answer differs from the owner baseline")
        return CellClass.INCONCLUSIVE, reasons, changed, truncated

    def _mutation_accepted(self, capture: ResponseCapture, observed: dict[str, Any]) -> bool | None:
        """True accepted, False not accepted, None maybe — redirect semantics included."""
        if capture.transport_error or capture.status >= 500:
            return None
        if 200 <= capture.status < 300:
            return True
        location = _redirect_location(capture)
        if location and observed.get("location"):
            want = urllib.parse.urlsplit(str(observed["location"]))
            got = urllib.parse.urlsplit(location)
            if (want.netloc, want.path, want.query) == (got.netloc, got.path, got.query):
                return True
            return None
        return False

    # -- execution ---------------------------------------------------------------

    def run(self, plan: MatrixPlan) -> MatrixResult:
        self._check_gates(plan)
        self._check_caps(plan)
        fetch = self._fetch
        if fetch is None:
            if self._vault is None or not getattr(self._vault, "enabled", False):
                _fail("session vault is disabled — the matrix needs vault-held identities")
            gate = EgressGate(
                EgressPolicy(
                    schemes=(plan.scheme,),
                    default_allow=False,
                    rules=(scoped_allow_rule_for_url(plan.url_for("/"), allow_non_global=True),),
                )
            )
            fetch = default_fetch(gate)

        cells: list[Cell] = []
        requests_made = 0
        stopped_early = ""
        consecutive_failures = 0
        started = self._clock()

        def send(ep: EndpointTemplate, label: str) -> ResponseCapture:
            nonlocal requests_made
            material = self._material(label, plan.host)
            headers = self._build_headers(ep, material)
            capture = cast(ResponseCapture, fetch(ep.method, plan.url_for(ep.path), headers, ep.body.encode("utf-8")))
            requests_made += 1
            return capture

        def fingerprint(label: str) -> str:
            material = self._material(label, plan.host)
            return fingerprint_material(material["cookies"], material["headers"])

        def budget_exhausted() -> str:
            if self._clock() - started > TIME_CAP_SECONDS:
                return "time cap reached"
            if consecutive_failures >= MAX_CONSECUTIVE_TRANSPORT_FAILURES:
                return "consecutive transport failures"
            return ""

        for ep in plan.endpoints:
            if stopped_early:
                break
            screening = screen_endpoint(ep)
            if screening:
                for label in ("owner", "anon", *plan.roles):
                    cells.append(Cell(ep.ident, label, "", CellClass.INCONCLUSIVE, reasons=["not sent — " + "; ".join(screening)]))
                continue

            # -- owner baseline --
            if ep.mutating:
                observed = ep.owner_observed
                if not observed.get("status"):
                    for label in ("owner", "anon", *plan.roles):
                        cells.append(Cell(
                            ep.ident, label, "", CellClass.INCONCLUSIVE,
                            reasons=["mutating endpoint needs owner_observed — the owner mutation is never replayed"],
                        ))
                    continue
                owner_capture = ResponseCapture(
                    status=int(observed["status"]),
                    headers={"location": str(observed.get("location", ""))},
                    body=b"",
                )
            else:
                owner_capture = send(ep, plan.owner)
                if owner_capture.status == 429:
                    stopped_early = "rate limited by the target"
                    cells.append(Cell(ep.ident, "owner", fingerprint(plan.owner), CellClass.INCONCLUSIVE, status=429, reasons=["rate limited — run stopped"]))
                    break
                consecutive_failures = consecutive_failures + 1 if owner_capture.transport_error else 0

            owner_denied = _is_denied(owner_capture) or owner_capture.transport_error != ""
            owner_usable = not ep.mutating and not owner_denied and owner_capture.status < 500
            owner_fp = fingerprint(plan.owner)
            if ep.mutating:
                cells.append(Cell(
                    ep.ident, "owner", owner_fp, CellClass.INCONCLUSIVE,
                    status=owner_capture.status,
                    reasons=["owner baseline declared by operator — never replayed"],
                ))
            elif not owner_usable:
                reason = "owner identity was denied — session may be expired" if owner_denied else "owner baseline server error"
                cells.append(Cell(ep.ident, "owner", owner_fp, CellClass.INCONCLUSIVE, status=owner_capture.status, reasons=[reason]))
                for label in ("anon", *plan.roles):
                    cells.append(Cell(ep.ident, label, fingerprint(label), CellClass.INCONCLUSIVE, reasons=["no usable owner baseline"]))
                if budget_exhausted():
                    stopped_early = budget_exhausted()
                continue
            else:
                cells.append(Cell(
                    ep.ident, "owner", owner_fp, CellClass.INCONCLUSIVE,
                    status=owner_capture.status, size=len(owner_capture.body),
                    reasons=["baseline"],
                ))

            anon_denied = False
            row_halted = False
            for label in ("anon", *plan.roles):
                if row_halted or stopped_early:
                    break
                if budget_exhausted():
                    stopped_early = budget_exhausted()
                    break
                capture = send(ep, label)
                if capture.status == 429:
                    stopped_early = "rate limited by the target"
                    cells.append(Cell(ep.ident, label, fingerprint(label), CellClass.INCONCLUSIVE, status=429, reasons=["rate limited — run stopped"]))
                    break
                consecutive_failures = consecutive_failures + 1 if capture.transport_error else 0
                fp = fingerprint(label)
                is_anon = label == "anon"

                if ep.mutating:
                    accepted = self._mutation_accepted(capture, ep.owner_observed)
                    if accepted is True:
                        cells.append(Cell(ep.ident, label, fp, CellClass.ACCESS_GAP, status=capture.status, reasons=["mutation accepted for a non-owner identity"]))
                        row_halted = True  # compounding state damage stops here
                    elif accepted is None:
                        cells.append(Cell(ep.ident, label, fp, CellClass.INCONCLUSIVE, status=capture.status, reasons=["mutation may have been applied — row stopped"]))
                        row_halted = True
                    elif _is_denied(capture):
                        cells.append(Cell(ep.ident, label, fp, CellClass.DENIED, status=capture.status))
                    else:
                        cells.append(Cell(ep.ident, label, fp, CellClass.INCONCLUSIVE, status=capture.status, reasons=["answer neither accepted nor a clear denial"]))
                    continue

                cls, reasons, changed, truncated = self._classify_safe(
                    capture, owner_capture, is_anon=is_anon, anon_was_denied=anon_denied
                )
                if is_anon and cls is CellClass.DENIED:
                    anon_denied = True
                cells.append(Cell(
                    ep.ident, label, fp, cls,
                    status=capture.status, size=len(capture.body),
                    reasons=reasons, changed_fields=changed, fields_truncated=truncated,
                ))

            if budget_exhausted() and not stopped_early:
                stopped_early = budget_exhausted()

        outcome = MatrixResult(host=plan.host, cells=cells, stopped_early=stopped_early, requests_made=requests_made)
        self._write_ledger(plan, outcome)
        return outcome

    # -- ledger ---------------------------------------------------------------

    def _write_ledger(self, plan: MatrixPlan, result: MatrixResult) -> None:
        if self._ledger_path is None:
            return
        counts: dict[str, int] = {}
        for cell in result.cells:
            counts[cell.classification.value] = counts.get(cell.classification.value, 0) + 1
        entry = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "host": plan.host,
            "endpoints": len(plan.endpoints),
            "roles": len(plan.roles),
            "requests_made": result.requests_made,
            "stopped_early": result.stopped_early,
            "class_counts": counts,
        }
        try:
            self._ledger_path.parent.mkdir(parents=True, exist_ok=True)
            with self._ledger_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")
        except OSError as exc:
            # The ledger is audit convenience — a run must never fail because
            # its bookkeeping could not be written, but the loss is logged.
            logging.getLogger(__name__).warning("authmatrix ledger write failed: %s", exc)
