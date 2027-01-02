"""Unified egress gate with exact targets and pinned connections.

Sensitive outbound HTTP paths share one fail-closed policy object instead of
re-implementing SSRF checks. The gate validates the exact normalized
``host:port`` and scheme, resolves the host immediately before use, requires
every resolved address to be acceptable, and then pins the actual TCP
connection to one of those already-validated addresses. Redirects are new
targets and are evaluated again.

Implicit environment proxies are disabled for pinned transport: a proxy can
re-resolve the target remotely and would silently defeat the pin. Operators
who need a proxy must add an explicit transport instead of weakening this
boundary.
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol, cast

from runtime.schemas import AizeeError, ErrorSeverity

_DEFAULT_PORTS = {"http": 80, "https": 443}
_LOCAL_INFRASTRUCTURE_NETWORKS = tuple(
    ipaddress.ip_network(network)
    for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
)


class EgressDeniedError(AizeeError):
    """Raised when an outbound target fails egress policy."""

    def __init__(self, message: str, context: dict[str, object] | None = None) -> None:
        super().__init__("EGRESS_DENIED", message, ErrorSeverity.HIGH, context)


class EgressAction(str, Enum):
    """Rule verdicts; block rules always evaluate before allow rules."""

    ALLOW = "allow"
    BLOCK = "block"


@dataclass(frozen=True)
class EgressTarget:
    """Normalized URL target used for exact-rule matching."""

    scheme: str
    host: str
    port: int

    @property
    def hostport(self) -> str:
        return f"{self.host}:{self.port}"


def _normalize_host(host: str) -> str:
    candidate = host.strip().strip("[]").rstrip(".").lower()
    if not candidate:
        raise EgressDeniedError("egress target has no host")
    try:
        return ipaddress.ip_address(candidate).compressed.lower()
    except ValueError:
        pass
    try:
        return candidate.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise EgressDeniedError(
            "egress target host is not valid IDNA",
            {"host": candidate},
        ) from exc


def _parse_target(url: str) -> EgressTarget:
    try:
        parsed = urllib.parse.urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise EgressDeniedError("egress URL is malformed", {"url": url}) from exc
    scheme = parsed.scheme.lower()
    if not scheme or not parsed.hostname:
        raise EgressDeniedError("egress URL needs an explicit scheme and host", {"url": url})
    if parsed.username is not None or parsed.password is not None:
        raise EgressDeniedError("egress URL must not contain userinfo", {"url": url})
    host = _normalize_host(parsed.hostname)
    if port is None:
        port = _DEFAULT_PORTS.get(scheme)
    if port is None or not 1 <= port <= 65535:
        raise EgressDeniedError(
            "egress URL needs a valid explicit or well-known port",
            {"url": url, "scheme": scheme},
        )
    return EgressTarget(scheme=scheme, host=host, port=port)


@dataclass(frozen=True)
class EgressRule:
    """One exact ``scheme://host:port`` rule.

    ``allow_non_global`` is the only escape hatch for operator-scoped local
    targets (for example a configured loopback LLM). A normal allow rule never
    weakens private/reserved-IP protection.
    """

    action: EgressAction
    host: str
    port: int
    scheme: str | None = None
    allow_non_global: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "action", EgressAction(self.action))
        object.__setattr__(self, "host", _normalize_host(self.host))
        if self.scheme is not None:
            object.__setattr__(self, "scheme", self.scheme.lower())
        if not 1 <= self.port <= 65535:
            raise EgressDeniedError("egress rule port must be in 1..65535", {"port": self.port})

    def matches(self, target: EgressTarget) -> bool:
        """Exact host/port match; optional scheme constraint."""
        if self.scheme is not None and self.scheme != target.scheme:
            return False
        return self.host == target.host and self.port == target.port


@dataclass(frozen=True)
class EgressPolicy:
    """Policy for one outbound surface.

    ``default_allow`` permits public Internet targets after range checks;
    ``False`` requires an exact allow rule. Private/loopback ranges stay denied
    unless the matching allow rule carries ``allow_non_global`` or the policy
    explicitly enables the corresponding range.
    """

    schemes: tuple[str, ...] = ("https",)
    default_allow: bool = True
    rules: tuple[EgressRule, ...] = ()
    allow_private: bool = False
    allow_loopback: bool = False
    normalized_schemes: frozenset[str] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "normalized_schemes",
            frozenset(scheme.lower() for scheme in self.schemes),
        )


@dataclass(frozen=True)
class EgressDecision:
    """Validated target plus the pinned address selected for connect()."""

    target: EgressTarget
    resolved_ips: tuple[str, ...]
    pinned_ip: str


Resolver = Callable[[str, int], Iterable[str]]


def _system_resolver(host: str, port: int) -> Iterable[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]).split("%", 1)[0] for info in infos]


def rule_for_url(
    action: EgressAction,
    url: str,
    *,
    allow_non_global: bool = False,
) -> EgressRule:
    """Build an exact rule from a configured URL."""
    target = _parse_target(url)
    return EgressRule(
        action=action,
        host=target.host,
        port=target.port,
        scheme=target.scheme,
        allow_non_global=allow_non_global,
    )


def scoped_allow_rule_for_url(url: str, *, allow_non_global: bool = False) -> EgressRule:
    """Exact allow rule for operator-configured infrastructure.

    Loopback, ``localhost``, and non-global IP literals are automatically
    scoped as local infrastructure. Hostnames are not trusted implicitly: an
    operator must set ``allow_non_global`` for names such as compose-network
    service names. This keeps DNS rebinding of ordinary public provider names
    from becoming a credential-forwarding primitive.
    """
    target = _parse_target(url)
    try:
        literal = ipaddress.ip_address(target.host)
        implicit_local = literal.is_loopback or any(
            literal in network for network in _LOCAL_INFRASTRUCTURE_NETWORKS
        )
    except ValueError:
        implicit_local = target.host == "localhost"
    return EgressRule(
        action=EgressAction.ALLOW,
        host=target.host,
        port=target.port,
        scheme=target.scheme,
        allow_non_global=allow_non_global or implicit_local,
    )


class _PinnableConnection(Protocol):
    """Structural type for stdlib HTTPConnection's documented test hook."""

    _create_connection: Callable[..., socket.socket]


def _pin_connection(conn: http.client.HTTPConnection, pinned_ips: tuple[str, ...] | str) -> None:
    """Force ``conn`` to dial already-validated IPs, preserving Host/SNI.

    Every candidate was validated at evaluation time, so trying them in order
    stays rebinding-safe while tolerating address-family mismatch (a host that
    resolves to both families but listens on one) and single-IP outages.
    """
    candidates = (pinned_ips,) if isinstance(pinned_ips, str) else pinned_ips

    def pinned_create_connection(
        address: tuple[str, int],
        timeout: float | None = None,
        source_address: tuple[str, int] | None = None,
    ) -> socket.socket:
        del address
        last_error: OSError | None = None
        for candidate in candidates:
            try:
                return socket.create_connection((candidate, conn.port), timeout, source_address)
            except OSError as exc:
                last_error = exc
        if last_error is not None:
            raise last_error
        raise OSError("egress pin list is empty — no validated address to dial")

    cast(_PinnableConnection, conn)._create_connection = pinned_create_connection


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, gate: EgressGate) -> None:
        super().__init__()
        self._gate = gate

    def http_open(self, req: urllib.request.Request) -> Any:
        decision = self._gate.evaluate(req.full_url)

        def factory(host: str, timeout: float | None = None, **kwargs: Any) -> http.client.HTTPConnection:
            conn = http.client.HTTPConnection(host, timeout=timeout, **kwargs)
            _pin_connection(conn, decision.resolved_ips)
            return conn

        return self.do_open(factory, req)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, gate: EgressGate, context: Any = None) -> None:
        super().__init__(context=context)
        self._gate = gate
        self._ssl_context = context

    def https_open(self, req: urllib.request.Request) -> Any:
        decision = self._gate.evaluate(req.full_url)

        def factory(host: str, timeout: float | None = None, **kwargs: Any) -> http.client.HTTPSConnection:
            conn = http.client.HTTPSConnection(
                host,
                timeout=timeout,
                context=self._ssl_context,
                **kwargs,
            )
            _pin_connection(conn, decision.resolved_ips)
            return conn

        return self.do_open(factory, req)


class _EgressRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, gate: EgressGate) -> None:
        super().__init__()
        self._gate = gate

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        redirected = cast(
            urllib.request.Request,
            super().redirect_request(req, fp, code, msg, headers, newurl),
        )
        self._gate.evaluate(redirected.full_url)
        return redirected


class EgressGate:
    """Shared fail-closed egress evaluator and pinned urllib transport."""

    def __init__(self, policy: EgressPolicy, resolver: Resolver | None = None) -> None:
        self.policy = policy
        self._resolver = resolver or _system_resolver

    def evaluate(self, url: str) -> EgressDecision:
        """Validate *url* and return the pinned-connect decision."""
        target = _parse_target(url)
        if target.scheme not in self.policy.normalized_schemes:
            self._deny("scheme is not allowed", target)
        block = self._matching(target, EgressAction.BLOCK)
        if block is not None:
            self._deny("exact block rule matched", target)
        allow = self._matching(target, EgressAction.ALLOW)
        if not self.policy.default_allow and allow is None:
            self._deny("no exact allow rule matched", target)
        resolved = self._resolve(target)
        if not self._rules_trust_network(allow) and not self._addresses_allowed(resolved):
            self._deny("resolved address is private, loopback, reserved, or otherwise non-global", target)
        return EgressDecision(target=target, resolved_ips=resolved, pinned_ip=resolved[0])

    def open(
        self,
        url: str | urllib.request.Request,
        data: bytes | None = None,
        timeout: float | None = None,
        *,
        context: Any = None,
    ) -> Any:
        """Open a URL through redirect re-evaluation and pinned connections."""
        raw_url = url.full_url if isinstance(url, urllib.request.Request) else str(url)
        self.evaluate(raw_url)
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _EgressRedirectHandler(self),
            _PinnedHTTPHandler(self),
            _PinnedHTTPSHandler(self, context),
        )
        if timeout is None:
            return opener.open(url, data=data)
        return opener.open(url, data=data, timeout=timeout)

    def _matching(self, target: EgressTarget, action: EgressAction) -> EgressRule | None:
        for rule in self.policy.rules:
            if rule.action is action and rule.matches(target):
                return rule
        return None

    def _resolve(self, target: EgressTarget) -> tuple[str, ...]:
        try:
            values = list(self._resolver(target.host, target.port))
        except OSError as exc:
            raise EgressDeniedError(
                "egress target DNS resolution failed",
                {"host": target.host, "port": target.port},
            ) from exc
        unique = tuple(dict.fromkeys(values))
        if not unique:
            raise EgressDeniedError(
                "egress target DNS resolution returned no addresses",
                {"host": target.host, "port": target.port},
            )
        return unique

    @staticmethod
    def _rules_trust_network(rule: EgressRule | None) -> bool:
        return bool(rule is not None and rule.allow_non_global)

    def _addresses_allowed(self, addresses: tuple[str, ...]) -> bool:
        for raw in addresses:
            try:
                address = ipaddress.ip_address(raw.split("%", 1)[0])
            except ValueError:
                return False
            if address.is_loopback:
                if not self.policy.allow_loopback:
                    return False
                continue
            if address.is_link_local or address.is_multicast or address.is_unspecified or address.is_reserved:
                return False
            if not address.is_global and not self.policy.allow_private:
                return False
        return True

    @staticmethod
    def _deny(reason: str, target: EgressTarget) -> None:
        raise EgressDeniedError(
            f"egress denied for {target.scheme}://{target.host}:{target.port}: {reason}",
            {"scheme": target.scheme, "host": target.host, "port": target.port, "reason": reason},
        )


def public_policy(*, schemes: tuple[str, ...] = ("https", "http")) -> EgressPolicy:
    """Default public-Web policy: public IPs only, exact blocks still first."""
    return EgressPolicy(schemes=schemes, default_allow=True)
