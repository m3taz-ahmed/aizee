#!/usr/bin/env python3
"""Bounded tool output with workspace spill.

Ported from the bittersecurity/decepticon study
(``middleware/output_bounds.py``): one oversized tool result can blow the
context window — outputs past the configured caps spill to disk and the
model sees a reference path plus head/tail preview instead.
"""
from __future__ import annotations

from runtime.outbounds.core import (
    DEFAULT_MAX_BYTES,
    DEFAULT_MAX_LINES,
    SPILL_DIR,
    BoundResult,
    bound_output,
)

__all__ = [
    "DEFAULT_MAX_BYTES",
    "DEFAULT_MAX_LINES",
    "SPILL_DIR",
    "BoundResult",
    "bound_output",
]
