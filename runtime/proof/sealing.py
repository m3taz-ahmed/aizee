#!/usr/bin/env python3
"""HMAC-SHA256 sealing for proof files — hand-edits void the proof.

Ported from 100x ``lib/seal.mjs``: a proof file that was changed by hand
(or comes from another machine) proves nothing, so every state mutation
re-seals and every read verifies. Symmetric HMAC is the right tier here —
the threat model is accidental or lazy editing, not an adversary who
already owns the machine's key.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
from pathlib import Path

_logger = logging.getLogger(__name__)

KEY_NAME = "proof-seal.key"


def _restrict(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        _logger.debug("cannot restrict permissions on %s", path)


def load_key(state_dir: Path) -> bytes:
    """The machine's seal key, created atomically on first use."""
    state_dir.mkdir(parents=True, exist_ok=True)
    key_path = state_dir / KEY_NAME
    try:
        return key_path.read_bytes()
    except OSError:
        pass
    key = secrets.token_bytes(32)
    tmp = state_dir / f"{KEY_NAME}.{os.getpid()}.tmp"
    try:
        tmp.write_bytes(key)
        _restrict(tmp)
        os.replace(tmp, key_path)
    except OSError:
        tmp.unlink(missing_ok=True)
        return key
    return key


def seal(payload: bytes, key: bytes) -> str:
    """Hex HMAC-SHA256 of the canonical payload."""
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def verify(payload: bytes, seal_hex: str, key: bytes) -> bool:
    """Constant-time check of a seal; a missing seal never verifies."""
    if not seal_hex:
        return False
    return hmac.compare_digest(seal(payload, key), seal_hex)
