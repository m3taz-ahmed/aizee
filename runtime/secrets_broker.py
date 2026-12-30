#!/usr/bin/env python3
"""Secrets broker with per-consumer scoping (microsandbox/gocker adoption).

The pre-adoption model loaded every secret into the aiZee process
environment and passed whole *prefix families* (``OPENAI_*``, ``GITHUB_*``)
to every MCP server child process — a compromised or malicious server
inherited credentials belonging to entirely unrelated services.

The broker inverts the default: secrets live in a private store and each
consumer receives exactly the keys its configuration declares — nothing
more. Values are never logged, never repr'd, and never echoed into errors;
audit trails record key *names* only.

Usage::

    broker = SecretsBroker()
    env_update = broker.resolve(["GITHUB_TOKEN", "OPENAI_API_KEY"])
    # -> {"GITHUB_TOKEN": "..."} plus missing=["OPENAI_API_KEY"] in metadata
"""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path

_logger = logging.getLogger(__name__)


class SecretsBroker:
    """Private secret store with scoped resolution.

    Sources (later overrides earlier): dotenv file, then process environ.
    The store is intentionally not a dict subclass and exposes no items()
    dump — bulk extraction is exactly what scoping exists to prevent.
    """

    def __init__(
        self,
        environ: dict[str, str] | None = None,
        env_file: Path | None = None,
        dotenv_allowlist: frozenset[str] | None = None,
    ) -> None:
        self._store: dict[str, str] = {}
        self._lock = threading.Lock()
        if env_file is not None and env_file.is_file():
            self._store.update(self._read_dotenv(env_file, dotenv_allowlist))
        if environ:
            self._store.update(environ)

    @staticmethod
    def _read_dotenv(path: Path, allowed_keys: frozenset[str] | None) -> dict[str, str]:
        out: dict[str, str] = {}
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if not key:
                continue
            if allowed_keys is not None and key not in allowed_keys:
                continue
            out[key] = value
        return out

    def resolve(self, names: list[str] | tuple[str, ...]) -> dict[str, str]:
        """Resolve exactly the requested keys.

        Missing keys are skipped and logged *by name* — never by value —
        so a typo'd declaration surfaces loudly instead of as a downstream
        auth failure nobody can explain.
        """
        out: dict[str, str] = {}
        with self._lock:
            for name in names:
                if name in self._store:
                    out[name] = self._store[name]
                else:
                    _logger.warning("secrets broker: declared key %r not found in store", name)
        return out

    def has(self, name: str) -> bool:
        """True when the key exists — existence checks never expose values."""
        with self._lock:
            return name in self._store

    def scoped_env(self, names: list[str] | tuple[str, ...], consumer: str) -> dict[str, str]:
        """Resolve keys for a named consumer, auditing the grant by name only."""
        resolved = self.resolve(names)
        _logger.info(
            "secrets broker: granted %d/%d declared keys to %r: %s",
            len(resolved),
            len(names),
            consumer,
            sorted(resolved) or "(none)",
        )
        return resolved

    def __repr__(self) -> str:
        return f"<SecretsBroker keys={len(self._store)} (values hidden)>"

    def __str__(self) -> str:
        return self.__repr__()


_DEFAULT_BROKER: SecretsBroker | None = None
_DEFAULT_LOCK = threading.Lock()


def default_broker(os_root: Path | None = None) -> SecretsBroker:
    """Process-wide broker built from .env (allowlisted) + os.environ.

    The dotenv allowlist mirrors ``runtime.mcp_client._ENV_ALLOWLIST`` when
    available so the broker never ingests keys the loader itself would have
    rejected; the process environ is taken as-is (it is already trusted).
    """
    global _DEFAULT_BROKER
    with _DEFAULT_LOCK:
        if _DEFAULT_BROKER is not None:
            return _DEFAULT_BROKER
        # The dotenv file is untrusted-ish input: apply the same allowlist
        # the mcp_client loader enforces so a hostile .env cannot inject
        # unexpected variable names. The process environ is already trusted.
        from runtime.mcp_client import _ENV_ALLOWLIST

        root = os_root or Path(os.environ.get("AIZEE_ROOT", ""))
        env_file = root / ".env" if str(root) else None
        if env_file is not None and not env_file.is_file():
            env_file = None
        _DEFAULT_BROKER = SecretsBroker(
            environ=dict(os.environ), env_file=env_file, dotenv_allowlist=_ENV_ALLOWLIST
        )
        return _DEFAULT_BROKER


def reset_default_broker() -> None:
    """Drop the cached broker — test isolation hook."""
    global _DEFAULT_BROKER
    with _DEFAULT_LOCK:
        _DEFAULT_BROKER = None


def broker_key_count_for_tests() -> int:  # pragma: no cover - test helper
    with _DEFAULT_LOCK:
        return len(_DEFAULT_BROKER._store) if _DEFAULT_BROKER is not None else 0
