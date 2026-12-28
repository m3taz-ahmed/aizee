#!/usr/bin/env python3
"""Bounded tool output with workspace spill.

Ported from the bittersecurity/decepticon study
(``middleware/output_bounds.py``): a single oversized tool result can blow
the context window. Outputs past the configured line/byte caps are spilled
to disk and replaced with a reference path plus head/tail preview.

Improvements over the original found during the study:

- the original spill id hashes only the first 4096 bytes, so two distinct
  outputs sharing a prefix overwrite each other — this port hashes the
  full byte content;
- the original byte-truncates the head but not the tail — this port bounds
  both, so the returned preview itself always fits the byte cap.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MAX_LINES = 500
DEFAULT_MAX_BYTES = 30_000
SPILL_DIR = ".tool-output"


@dataclass(frozen=True)
class BoundResult:
    """Outcome of bounding one tool output."""

    text: str
    truncated: bool
    spill_path: Path | None
    original_lines: int
    original_bytes: int


def _byte_cap(text: str, cap: int) -> str:
    """Truncate ``text`` to at most ``cap`` bytes without splitting a codepoint."""
    encoded = text.encode("utf-8", errors="replace")
    if len(encoded) <= cap:
        return text
    return encoded[:cap].decode("utf-8", errors="ignore")


def bound_output(
    text: str,
    spill_dir: Path,
    max_lines: int = DEFAULT_MAX_LINES,
    max_bytes: int = DEFAULT_MAX_BYTES,
    tool_name: str = "",
) -> BoundResult:
    """Bound one tool output, spilling the full content to ``spill_dir`` if needed.

    ``spill_dir`` is created on first use. Within the caps the text passes
    through unchanged with ``truncated=False``.
    """
    text_bytes = text.encode("utf-8", errors="replace")
    lines = text.splitlines()
    if len(text_bytes) <= max_bytes and len(lines) <= max_lines:
        return BoundResult(
            text=text,
            truncated=False,
            spill_path=None,
            original_lines=len(lines),
            original_bytes=len(text_bytes),
        )

    spill_dir.mkdir(parents=True, exist_ok=True)
    spill_id = hashlib.sha256(text_bytes).hexdigest()[:12]
    safe_tool = "".join(c if c.isalnum() or c in "-_" else "-" for c in tool_name) or "output"
    spill_path = spill_dir / f"{safe_tool}-{spill_id}.txt"
    spill_path.write_text(text, encoding="utf-8")

    head_lines = max(1, min(max_lines // 3, 50))
    tail_lines = max(1, min(max_lines // 3, 50))
    head = "\n".join(lines[:head_lines])
    tail = "\n".join(lines[-tail_lines:]) if len(lines) > head_lines + tail_lines else ""
    head = _byte_cap(head, max_bytes // 2)
    tail = _byte_cap(tail, max_bytes // 2) if tail else ""

    omitted = max(0, len(lines) - head_lines - tail_lines)
    size_kb = len(text_bytes) / 1024
    parts = [
        f"[OUTPUT TRUNCATED: {len(lines)} lines, {size_kb:.1f} KB]",
        f"[Full output saved to: {spill_path}]",
        f"[Use: grep/sed/head/tail on {spill_path} to read specific sections]",
        "",
        "=== HEAD ===",
        head,
    ]
    if omitted > 0:
        parts.append(f"\n... [{omitted} lines omitted] ...\n")
    if tail:
        parts.append("=== TAIL ===")
        parts.append(tail)
    return BoundResult(
        text="\n".join(parts),
        truncated=True,
        spill_path=spill_path,
        original_lines=len(lines),
        original_bytes=len(text_bytes),
    )
