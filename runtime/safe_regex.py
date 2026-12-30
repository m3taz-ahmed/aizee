#!/usr/bin/env python3
"""Cross-platform bounded-time regex execution (gemini-cli adoption).

Python's stdlib ``re`` is a backtracking engine: pathological patterns like
``(a+)+$`` catastrophically backtrack, and the only stdlib mitigation
(``signal.alarm``) does not exist on Windows — the platform aiZee primarily
guards. This module compiles with the ``regex`` package instead, which

- evaluates many classic catastrophic cases in near-linear time via
  memoization, and
- enforces a hard C-level ``timeout`` on every platform, no signals needed.

Semantics on timeout: the search reports *no match* and logs a loud warning.
A pattern too expensive to evaluate cannot prove the text is dangerous —
but blocking every action because one operator-written rule is miscompiled
would be a self-DoS, so the failure is visible in logs instead of silent.

Thread-safety matches stdlib ``re``: compiled patterns are immutable and
shareable; the compile cache is a bounded module-level dict guarded by the
import lock semantics of CPython dict operations plus an explicit lock for
eviction.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

import regex as _regex

_logger = logging.getLogger(__name__)

MAX_PATTERN_LEN = 200  # Reject overly complex patterns outright.
DEFAULT_TIMEOUT_SECONDS = 0.5  # Hard ceiling per match, every platform.

_COMPILED_CACHE: dict[tuple[str, int], Any] = {}
_MAX_CACHE_SIZE = 1024  # Evict oldest beyond this (memory-DoS guard).
_cache_lock = threading.Lock()


def compile_pattern(pattern: str, flags: int = 0) -> Any | None:
    """Compile *pattern* with the regex module, or return None on failure.

    Over-long patterns are rejected before compilation so a hostile config
    cannot burn CPU on compile-time blowups either. Results are cached by
    (pattern, flags); the cache is bounded with oldest-first eviction.
    """
    if len(pattern) > MAX_PATTERN_LEN:
        _logger.warning("regex rejected: pattern exceeds %d chars", MAX_PATTERN_LEN)
        return None
    key = (pattern, flags)
    with _cache_lock:
        cached = _COMPILED_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        compiled = _regex.compile(pattern, flags)
    except _regex.error as exc:
        _logger.warning("regex compilation failed: %s (pattern=%r)", exc, pattern)
        return None
    with _cache_lock:
        if len(_COMPILED_CACHE) >= _MAX_CACHE_SIZE:
            _COMPILED_CACHE.pop(next(iter(_COMPILED_CACHE)))
        _COMPILED_CACHE[key] = compiled
    return compiled


def bounded_search(compiled: Any, text: str, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> Any | None:
    """Search *text* with a hard time budget on every platform.

    Returns the match object or None. A timeout also yields None (plus a
    warning) — see module docstring for the semantics rationale.
    """
    try:
        return compiled.search(text, timeout=timeout)
    except TimeoutError:
        _logger.warning(
            "regex match timed out after %.2fs — reported as no-match (pattern=%r)",
            timeout,
            getattr(compiled, "pattern", "?"),
        )
        return None


def safe_search(
    pattern: str,
    text: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_input_len: int | None = None,
) -> bool:
    """One-shot bounded search convenience: compile, cap input, search.

    ``max_input_len`` is optional — the timeout is the real protection; the
    cap exists for callers (like guardian) that historically had one.
    """
    if not isinstance(text, str):
        _logger.warning("regex rejected: non-str input (%s)", type(text).__name__)
        return False
    if max_input_len is not None and len(text) > max_input_len:
        _logger.warning("regex rejected: input exceeds %d chars", max_input_len)
        return False
    compiled = compile_pattern(pattern)
    if compiled is None:
        return False
    return bool(bounded_search(compiled, text, timeout))
