#!/usr/bin/env python3
"""Tier-aware model fallback chains with fatal-error admission control.

Ported from the bittersecurity/decepticon study (``middleware/run_controls.py``).
"""
from __future__ import annotations

from runtime.modelfallback.core import (
    MAX_CHAIN_LENGTH,
    FallbackChain,
    FallbackConfigError,
    FallbackEvent,
    FallbackResult,
    default_is_fatal,
    invoke_with_fallback,
)

__all__ = [
    "MAX_CHAIN_LENGTH",
    "FallbackChain",
    "FallbackConfigError",
    "FallbackEvent",
    "FallbackResult",
    "default_is_fatal",
    "invoke_with_fallback",
]
