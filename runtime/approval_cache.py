#!/usr/bin/env python3
"""Session-scoped cache for explicitly approved actions."""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Iterable
from enum import Enum
from typing import Any


class ApprovalScope(Enum):
    """Widening lattice of approval scopes (gemini-cli monotonic discipline).

    ``EXACT`` covers one fingerprinted action; ``TOOL`` covers every call to
    that tool on that server; ``SERVER`` covers every call to that server.
    The lattice only widens: a broader approval subsumes every narrower one,
    and nothing inside a session ever narrows coverage back - there is no
    unapprove API by construction, so approval state is monotonic.
    """

    EXACT = "exact"
    TOOL = "tool"
    SERVER = "server"


class ApprovalCache:
    """Cache of approved actions keyed by a full-action fingerprint.

    By default the key covers the ENTIRE action dict (minus volatile
    bookkeeping fields below), so approving ``ls`` cannot be replayed as
    ``ls`` with different ``args``/``env``/``flags``. Pass explicit
    ``fields`` only to opt back into legacy subset keying.

    Volatile fields excluded from the fingerprint: ``approved``, ``tokens``,
    ``cost`` (these vary per call and are enforced separately by the
    Policy ASK gate and the Budget gate).

    Monotonic invariant: approvals accumulate for the lifetime of the
    session and are never silently narrowed or revoked. ``clear()`` exists
    exclusively for session teardown - calling it mid-session re-prompts
    for things the user already trusted, which is exactly the regression
    the invariant forbids.
    """

    _DEFAULT_FIELDS: tuple[str, ...] = ("type", "command", "tool", "path")
    _VOLATILE_FIELDS: frozenset[str] = frozenset({"approved", "tokens", "cost"})

    def __init__(self, fields: Iterable[str] | None = None) -> None:
        self.fields = tuple(fields) if fields is not None else None
        self._approved: set[str] = set()
        self._tool_approved: set[tuple[str, str]] = set()
        self._server_approved: set[str] = set()
        self._lock = threading.Lock()

    def _key(self, action: dict[str, Any]) -> str:
        if self.fields is None:
            subset = {k: v for k, v in action.items() if k not in self._VOLATILE_FIELDS}
        else:
            subset = {field: action.get(field) for field in self.fields}
        serialized = json.dumps(
            subset,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            default=str,
        )
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    def is_approved(self, action: dict[str, Any]) -> bool:
        """Return whether this action is covered by any recorded approval.

        Subsumption order: an exact fingerprint match, or a broader approval
        whose scope contains the action (its tool, or its whole server).
        """
        server = str(action.get("server", ""))
        tool = str(action.get("tool", ""))
        with self._lock:
            if self._key(action) in self._approved:
                return True
            if tool and (server, tool) in self._tool_approved:
                return True
            return bool(server) and server in self._server_approved

    def approve(self, action: dict[str, Any], scope: ApprovalScope = ApprovalScope.EXACT) -> None:
        """Record this action as approved for the remainder of the session.

        Broader scopes are explicit opt-ins: ``TOOL`` approves every future
        call to the action's tool on its server, ``SERVER`` every call to
        the server. A scoped approval on an action missing the coordinate
        it needs raises ``ValueError`` - a scope wider than the evidence
        would be an accidental blanket approval.
        """
        server = str(action.get("server", ""))
        tool = str(action.get("tool", ""))
        if scope is ApprovalScope.TOOL and not tool:
            raise ValueError("TOOL-scope approval requires an action with a 'tool' key")
        if scope is ApprovalScope.SERVER and not server:
            raise ValueError("SERVER-scope approval requires an action with a 'server' key")
        with self._lock:
            if scope is ApprovalScope.EXACT:
                self._approved.add(self._key(action))
            elif scope is ApprovalScope.TOOL:
                self._tool_approved.add((server, tool))
            else:
                self._server_approved.add(server)

    def clear(self) -> None:
        """Clear all cached approvals - session teardown only.

        Mid-session use breaks the monotonic invariant: anything the user
        already trusted becomes a fresh prompt, and an attacker who can
        reach this call converts one-click fatigue into an approval. If a
        caller genuinely needs isolated approval state, construct a new
        cache instead of clearing the shared one.
        """
        with self._lock:
            self._approved.clear()
            self._tool_approved.clear()
            self._server_approved.clear()
