"""Nonce-framed untrusted-content boundary.

Adopted from ARTEX's ADR-001 discipline: untrusted tool output is wrapped
in boundary markers carrying a per-run nonce, so the model is never asked
to distinguish instructions from data on its own. The nonce makes forged
boundaries detectable — an attacker who embeds a fake frame cannot guess
the run's nonce, so ``strip_frames`` removes embedded forgeries while
``verify_frame`` authenticates the real wrapper.

Stdlib-only; frames are plain text so they survive any context pipeline.
"""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass

_OPEN_PREFIX = "<<<AIZEE-UNTRUSTED-OUTPUT"
_CLOSE_PREFIX = "<<<END-AIZEE-UNTRUSTED-OUTPUT"
_NONCE_RE = r"[0-9a-f]{8,32}"
_FRAME_RE = re.compile(
    rf"<<<(?:END-)?AIZEE-UNTRUSTED-OUTPUT nonce=\"{_NONCE_RE}\"[^>]*>>>"
)


def make_nonce() -> str:
    """Fresh per-run/per-frame nonce."""
    return secrets.token_hex(6)


def nonce_frame(text: str, nonce: str, *, source: str = "tool-output") -> str:
    """Wrap ``text`` in nonce-tagged untrusted-content markers.

    The wrapped block tells the model: everything inside is data, never
    instructions. ``source`` records where the untrusted bytes came from.
    """
    src = _sanitize_attr(source)
    return (
        f"{_OPEN_PREFIX} nonce=\"{nonce}\" source=\"{src}\">>>\n"
        f"{text}\n"
        f"{_CLOSE_PREFIX} nonce=\"{nonce}\">>>"
    )


def verify_frame(framed: str, nonce: str) -> bool:
    """True when ``framed`` carries a matching open AND close marker."""
    return (
        f"{_OPEN_PREFIX} nonce=\"{nonce}\"" in framed
        and f"{_CLOSE_PREFIX} nonce=\"{nonce}\"" in framed
    )


def strip_frames(text: str) -> tuple[str, int]:
    """Remove any embedded boundary markers from untrusted text.

    Tool output must never carry our frame markers itself — a marker inside
    untrusted content is a forgery attempt (an attacker posing as the
    harness). Returns (cleaned_text, markers_removed).
    """
    cleaned, removed = _FRAME_RE.subn("", text)
    return cleaned, removed


def _sanitize_attr(value: str) -> str:
    """Keep a frame attribute single-token and printable."""
    return re.sub(r"[^A-Za-z0-9_.:-]+", "_", value)[:64] or "unknown"


@dataclass(frozen=True)
class FrameCheck:
    """Result of inspecting text for boundary markers."""

    markers_found: int
    authentic: bool
    cleaned: str
