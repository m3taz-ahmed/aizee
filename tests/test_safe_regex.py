"""Tests for cross-platform bounded regex execution (gemini-cli adoption)."""

from __future__ import annotations

import time

from runtime.safe_regex import (
    MAX_PATTERN_LEN,
    bounded_search,
    compile_pattern,
    safe_search,
)

# -- compile_pattern ---------------------------------------------------------------


def test_compile_valid_pattern() -> None:
    compiled = compile_pattern(r"rm\s+-rf")
    assert compiled is not None
    assert compiled.search("rm -rf /tmp/x")


def test_compile_rejects_oversized_pattern() -> None:
    assert compile_pattern("a" * (MAX_PATTERN_LEN + 1)) is None
    assert compile_pattern("a" * MAX_PATTERN_LEN) is not None


def test_compile_invalid_pattern_returns_none() -> None:
    assert compile_pattern("([unclosed") is None


def test_compile_cache_hit() -> None:
    first = compile_pattern(r"cached-\d+")
    second = compile_pattern(r"cached-\d+")
    assert first is second


def test_cache_eviction_bounded() -> None:
    from runtime import safe_regex

    with safe_regex._cache_lock:
        saved = dict(safe_regex._COMPILED_CACHE)
        safe_regex._COMPILED_CACHE.clear()
    try:
        # Fill past capacity; size must stay bounded.
        for i in range(safe_regex._MAX_CACHE_SIZE + 10):
            compile_pattern(f"evict-me-{i}")
        assert len(safe_regex._COMPILED_CACHE) <= safe_regex._MAX_CACHE_SIZE
    finally:
        with safe_regex._cache_lock:
            safe_regex._COMPILED_CACHE.clear()
            safe_regex._COMPILED_CACHE.update(saved)


# -- bounded_search ----------------------------------------------------------------


def test_bounded_search_normal_match() -> None:
    compiled = compile_pattern(r"secret")
    assert bounded_search(compiled, "the secret is here") is not None
    assert bounded_search(compiled, "nothing here") is None


def test_bounded_search_timeout_returns_none() -> None:
    # Classic catastrophic backtracking: (a+)+$ on a long non-matching input.
    # The regex module memoizes some cases, so use input large enough that
    # even fast engines blow the tiny budget - the assertion is just that the
    # call RETURNS quickly instead of hanging forever (the pre-fix Windows bug).
    compiled = compile_pattern(r"(a+)+$")
    evil = "a" * 10000 + "b"
    start = time.monotonic()
    result = bounded_search(compiled, evil, timeout=0.05)
    elapsed = time.monotonic() - start
    assert result is None
    assert elapsed < 5  # unprotected backtracking would hang for aeons


def test_bounded_search_linear_time_cases() -> None:
    # Cases the regex module handles natively in near-linear time must still
    # return correct results - protection must not change correct semantics.
    compiled = compile_pattern(r"(x+x+)+y")
    assert bounded_search(compiled, "x" * 20 + "y") is not None
    assert bounded_search(compiled, "x" * 100) is None


# -- safe_search one-shot ----------------------------------------------------------


def test_safe_search_basic() -> None:
    assert safe_search(r"rm\s+-rf", "rm -rf /") is True
    assert safe_search(r"rm\s+-rf", "ls -la") is False


def test_safe_search_non_str_input() -> None:
    assert safe_search(r"x", None) is False  # type: ignore[arg-type]
    assert safe_search(r"x", 42) is False  # type: ignore[arg-type]


def test_safe_search_input_cap() -> None:
    assert safe_search(r"a+", "a" * 101, max_input_len=100) is False
    assert safe_search(r"a+", "a" * 101) is True  # no cap -> timeout is the guard


def test_safe_search_bad_pattern() -> None:
    assert safe_search("([bad", "anything") is False


# -- integration: guardian & probity ------------------------------------------------


def test_guardian_regex_op_uses_bounded_engine() -> None:
    from runtime.guardian import _safe_regex_search

    assert _safe_regex_search(r"secret", "a secret value") is True
    assert _safe_regex_search(r"secret", "clean") is False
    # Pathological input returns promptly instead of hanging.
    start = time.monotonic()
    result = _safe_regex_search(r"(a+)+$", "a" * 9000 + "b")
    assert time.monotonic() - start < 5
    assert result is False


def test_probity_forbid_command_bounded() -> None:
    from runtime.probity import ForbidCommandPattern

    rule = ForbidCommandPattern("no-rm", r"rm\s+-rf", "no recursive delete")
    violation = rule.check({"type": "exec", "command": "rm -rf /tmp/x"})
    assert violation is not None
    assert rule.check({"type": "exec", "command": "ls"}) is None
    # Pathological input does not hang the gate.
    evil_rule = ForbidCommandPattern("evil", r"(a+)+$", "evil")
    start = time.monotonic()
    assert evil_rule.check({"type": "exec", "command": "a" * 5000 + "b"}) is None
    assert time.monotonic() - start < 5


def test_probity_invalid_pattern_still_raises() -> None:
    # Construction-time feedback is preserved: operator errors surface loudly.
    import pytest

    from runtime.probity import ForbidCommandPattern

    with pytest.raises(Exception):
        ForbidCommandPattern("bad", "([unclosed", "msg")
