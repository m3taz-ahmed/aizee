"""Browser session vault for authorized multi-account security testing.

This vault stores browser session material (cookies, auth headers) for
*authorized* multi-account web security testing — the operator's own
applications, or systems they are explicitly permitted to test.

Threat model, honestly: ARTEX keeps its vault RAM-only because it is a
long-running server. aiZee is CLI-driven — sessions must survive across
process invocations — so this vault persists **encrypted at rest** (Fernet,
machine key, owner-only file). What is kept from ARTEX's design, because it
is the actually hard part: **blind access**. Query APIs never return
credential values — only labels, hostnames, cookie/header *names*, counts,
and timestamps. Values flow in exactly one direction: into outbound requests
inside the replay engine. No code path renders a secret into CLI output, MCP
tool results, or logs.

Fail-closed rules:

- The vault refuses to operate when the ``security_testing.session_vault``
  settings toggle is off (default: off).
- The vault refuses to store anything when encryption is disabled
  (``AIOS_ENCRYPTION_KEY=plaintext``) — credentials are never written in
  plaintext, by design rather than by discipline.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, cast

from runtime import crypto
from runtime.schemas import ValidationError

VAULT_SCHEMA = "aizee.session-vault.v1"
VAULT_FILENAME = "session_vault.enc"
MAX_SESSIONS = 32
MAX_HOSTS_PER_SESSION = 16
MAX_ENTRIES_PER_HOST = 64
MAX_VALUE_BYTES = 8192

_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_HOST = re.compile(
    r"^(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)*[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$"
)
_NAME = re.compile(r"^[!-~]{1,256}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _fail(message: str, **context: Any) -> None:
    raise ValidationError(message, context=context)


def validate_label(label: str) -> str:
    if not _LABEL.match(label):
        _fail("session label must be 1-64 chars of alphanumerics, dot, dash, underscore", label=label)
    return label


def validate_host(host: str) -> str:
    normalized = host.strip().lower()
    if not _HOST.match(normalized):
        _fail("invalid hostname for session vault", host=host)
    return normalized


def _validate_entries(entries: dict[str, str], kind: str) -> dict[str, str]:
    if len(entries) > MAX_ENTRIES_PER_HOST:
        _fail(f"too many {kind} entries per host", count=len(entries), max=MAX_ENTRIES_PER_HOST)
    clean: dict[str, str] = {}
    for name, value in entries.items():
        if not isinstance(name, str) or not _NAME.match(name) or name.strip() != name:
            _fail(f"invalid {kind} name", name=repr(name))
        if not isinstance(value, str) or len(value.encode("utf-8")) > MAX_VALUE_BYTES:
            _fail(f"{kind} value missing or oversized", name=name)
        clean[name] = value
    return clean


class SessionVault:
    """Encrypted-at-rest, blind-access store for browser session material."""

    def __init__(self, root: Path, *, enabled: bool = True) -> None:
        self._root = Path(root)
        self._path = self._root / "state" / VAULT_FILENAME
        self._enabled = enabled

    @property
    def enabled(self) -> bool:
        """Whether the vault is enabled — read-only gate state."""
        return self._enabled

    # -- gates ----------------------------------------------------------------

    def _require_enabled(self) -> None:
        if not self._enabled:
            _fail(
                "session vault is disabled — enable it in Dashboard → Settings → "
                "Security Testing after reading the authorization notice"
            )

    def _require_encryption(self) -> None:
        if crypto._get_fernet() is None:
            _fail(
                "encryption is disabled (AIOS_ENCRYPTION_KEY=plaintext) — the "
                "session vault never stores credentials in plaintext"
            )

    # -- persistence ------------------------------------------------------------

    def _load(self) -> dict[str, Any]:
        if not self._path.is_file():
            return {"schema": VAULT_SCHEMA, "sessions": {}}
        try:
            doc = json.loads(crypto.decrypt_file(self._path))
        except (ValueError, json.JSONDecodeError) as exc:
            _fail("session vault is unreadable or corrupt", error=str(exc))
        if not isinstance(doc, dict) or doc.get("schema") != VAULT_SCHEMA:
            _fail("session vault has an unsupported schema")
        sessions = doc.get("sessions")
        if not isinstance(sessions, dict):
            _fail("session vault sessions are corrupt")
        return cast("dict[str, Any]", doc)

    def _store(self, doc: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(doc, sort_keys=True).encode("utf-8")
        encrypted = crypto.encrypt_bytes(payload)
        if not encrypted.startswith(b"AIOS_ENC:"):
            _fail("vault write refused — encryption did not engage")
        fd, tmp = tempfile.mkstemp(prefix="vault-", suffix=".tmp", dir=self._path.parent)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(encrypted)
            os.replace(tmp, self._path)
            crypto._restrict_permissions_best_effort(self._path)
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise

    # -- write API ----------------------------------------------------------------

    def put_session(
        self,
        label: str,
        host: str,
        *,
        cookies: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        note: str = "",
    ) -> None:
        """Store or merge session material for *label* at *host*."""
        self._require_enabled()
        self._require_encryption()
        validate_label(label)
        host = validate_host(host)
        cookies = _validate_entries(cookies or {}, "cookie")
        headers = _validate_entries(headers or {}, "header")
        if not cookies and not headers:
            _fail("a session entry needs at least one cookie or header")
        doc = self._load()
        sessions = doc["sessions"]
        session = sessions.setdefault(
            label,
            {"note": note.strip(), "created": _now(), "updated": _now(), "hosts": {}},
        )
        if note.strip():
            session["note"] = note.strip()
        hosts = session["hosts"]
        if host not in hosts and len(hosts) >= MAX_HOSTS_PER_SESSION:
            _fail("too many hosts in one session", max=MAX_HOSTS_PER_SESSION)
        entry = hosts.setdefault(host, {"cookies": {}, "headers": {}, "updated": _now()})
        merged_cookies = {**entry.get("cookies", {}), **cookies}
        merged_headers = {**entry.get("headers", {}), **headers}
        entry["cookies"] = _validate_entries(merged_cookies, "cookie")
        entry["headers"] = _validate_entries(merged_headers, "header")
        entry["updated"] = _now()
        session["updated"] = entry["updated"]
        if len(sessions) > MAX_SESSIONS:
            _fail("too many sessions in the vault", max=MAX_SESSIONS)
        self._store(doc)

    def import_cookie_json(self, label: str, document: str, *, note: str = "") -> dict[str, int]:
        """Import a browser cookie-export JSON array for *label*.

        Accepts the standard export shape — a list of objects with ``name``,
        ``value`` and ``domain`` — and groups entries by canonical host.
        Returns per-host cookie counts; values are never part of the result.
        """
        self._require_enabled()
        validate_label(label)
        try:
            rows = json.loads(document)
        except json.JSONDecodeError as exc:
            _fail("cookie import is not valid JSON", error=str(exc))
        if not isinstance(rows, list) or not rows:
            _fail("cookie import must be a non-empty JSON array")
        by_host: dict[str, dict[str, str]] = {}
        for row in rows:
            if not isinstance(row, dict):
                _fail("cookie rows must be objects")
            name, value, domain = row.get("name"), row.get("value"), row.get("domain")
            if not isinstance(name, str) or not isinstance(value, str) or not isinstance(domain, str):
                _fail("cookie rows need string name, value, and domain")
            host = validate_host(domain.lstrip("."))
            by_host.setdefault(host, {})[name] = value
        counts: dict[str, int] = {}
        for host, cookies in sorted(by_host.items()):
            self.put_session(label, host, cookies=cookies, note=note)
            counts[host] = len(cookies)
        return counts

    def delete_session(self, label: str, host: str | None = None) -> bool:
        """Remove a session, or one host within it. Returns whether anything changed."""
        self._require_enabled()
        validate_label(label)
        doc = self._load()
        session = doc["sessions"].get(label)
        if session is None:
            return False
        if host is None:
            del doc["sessions"][label]
        else:
            host = validate_host(host)
            if host not in session["hosts"]:
                return False
            del session["hosts"][host]
            if not session["hosts"]:
                del doc["sessions"][label]
        self._store(doc)
        return True

    # -- blind read API -------------------------------------------------------------

    def list_sessions(self) -> list[dict[str, Any]]:
        """Metadata for every session — never cookie or header values."""
        self._require_enabled()
        out: list[dict[str, Any]] = []
        for label, session in sorted(self._load()["sessions"].items()):
            hosts = []
            cookie_total = 0
            header_names: set[str] = set()
            for host, entry in sorted(session.get("hosts", {}).items()):
                cookies = entry.get("cookies", {})
                headers = entry.get("headers", {})
                cookie_total += len(cookies)
                header_names.update(headers)
                hosts.append(
                    {
                        "host": host,
                        "cookie_names": sorted(cookies),
                        "header_names": sorted(headers),
                        "updated": entry.get("updated", ""),
                    }
                )
            out.append(
                {
                    "label": label,
                    "note": session.get("note", ""),
                    "created": session.get("created", ""),
                    "updated": session.get("updated", ""),
                    "hosts": hosts,
                    "cookie_count": cookie_total,
                    "header_names": sorted(header_names),
                }
            )
        return out

    def hosts(self) -> list[str]:
        """Every host covered by any session — used for authorization scoping."""
        self._require_enabled()
        seen: set[str] = set()
        for session in self._load()["sessions"].values():
            seen.update(session.get("hosts", {}))
        return sorted(seen)

    # -- internal injection material -------------------------------------------------

    def injection_material(self, label: str, host: str) -> dict[str, dict[str, str]]:
        """Credential values for one label+host — **internal use only**.

        This is the single vault egress point for secrets. It exists for the
        replay engine, which injects the material directly into outbound
        requests. It must never be called to render output — no CLI, MCP,
        logging, or serialization caller. Tests enforce the blindness
        invariant structurally.
        """
        self._require_enabled()
        validate_label(label)
        host = validate_host(host)
        session = self._load()["sessions"].get(label)
        if session is None:
            _fail("unknown session label", label=label)
        entry = session.get("hosts", {}).get(host)
        if entry is None:
            _fail("session has no material for host", label=label, host=host)
        return {
            "cookies": dict(entry.get("cookies", {})),
            "headers": dict(entry.get("headers", {})),
        }
