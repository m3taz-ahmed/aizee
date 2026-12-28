#!/usr/bin/env python3
"""Tier-aware model fallback chains with fatal-error admission control.

Ported from the bittersecurity/decepticon study
(``middleware/run_controls.py`` + ``llm/preflight.py``): provider outages,
rate limits and context overflow are facts of long-running agent work, so a
run declares an ordered fallback chain and the runtime walks it per model
call. The study's sharpest insight is what must NOT fall back:

- **fatal configuration errors never walk the chain.** A misconfigured
  route fails identically on every model — walking the chain multiplies
  the cost of a config bug and hides it behind fallback noise.
- **governance errors never walk the chain.** Budget-exceeded, policy and
  authorization failures are the platform saying no; retrying them on
  another model would subvert the guardrail. (aiZee doctrine: budget and
  policy failures are fail-closed, never retry-triggering.)

The extraction is framework-agnostic: the caller supplies the fatal-error
predicate (``is_fatal``) and the invocation handler; the executor walks the
chain, records an event per attempt, and re-raises the last error when the
chain is exhausted — preserving the original traceback with ``raise``.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

MAX_CHAIN_LENGTH = 8


class FallbackConfigError(ValueError):
    """Raised when a fallback chain declaration is malformed."""


@dataclass(frozen=True)
class FallbackChain:
    """An ordered, deduplicated chain of fallback model ids."""

    models: tuple[str, ...]

    def __post_init__(self) -> None:
        if len(self.models) > MAX_CHAIN_LENGTH:
            raise FallbackConfigError(
                f"fallback chain is capped at {MAX_CHAIN_LENGTH} models, got {len(self.models)}"
            )
        if len(set(self.models)) != len(self.models):
            raise FallbackConfigError("fallback model IDs must be unique")
        for model in self.models:
            if not isinstance(model, str) or not model.strip():
                raise FallbackConfigError("fallback model IDs must be non-empty strings")

    @classmethod
    def parse(cls, raw: str) -> FallbackChain | None:
        """Parse a chain declaration: comma-separated ids or a JSON array.

        ``auto`` restores the configured default chain (returns ``None`` —
        the caller substitutes its own configured chain); ``none`` disables
        fallbacks (returns an empty chain). An empty string is ``auto``.
        """
        text = raw.strip()
        if not text or text.lower() == "auto":
            return None
        if text.lower() == "none":
            return cls(models=())
        if text.startswith("["):
            try:
                items = json.loads(text)
            except json.JSONDecodeError as exc:
                raise FallbackConfigError(f"invalid JSON fallback chain: {exc}") from exc
            return cls(models=tuple(str(item) for item in items))
        return cls(models=tuple(part.strip() for part in text.split(",") if part.strip()))


@dataclass(frozen=True)
class FallbackEvent:
    """One step in a chain walk — the audit trail of what was tried."""

    model: str
    attempt: int
    error: str | None = None
    fatal: bool = False


@dataclass
class FallbackResult:
    """Outcome of a chain walk: the winning model plus every attempt."""

    value: Any
    model: str
    attempts: int
    events: list[FallbackEvent] = field(default_factory=list)
    fell_back: bool = False


def default_is_fatal(error: BaseException) -> bool:
    """aiZee-native fatal classifier: local governance errors never walk.

    Fatal means *provider-independent*: aiZee's own governance errors
    (budget caps, policy denials, guardrail violations, validation of the
    request itself) fail identically against every model in the chain, so
    walking wastes money and hides the real problem. Process-control
    exceptions are fatal for the same reason. Provider-side errors —
    outage, rate limit, context overflow, even provider auth — may walk,
    because a chain can cross providers with different credentials.

    Names are matched against the real aiZee exception inventory
    (``runtime/schemas.py``, kernel guardrails), checked through the full
    MRO so governance subclasses stay fatal.
    """
    fatal_names = {
        "BudgetExceededError", "PolicyDeniedError", "GuardrailViolationError",
        "ValidationError", "AizeeValidationError",
        "PermissionError", "KeyboardInterrupt", "SystemExit",
    }
    if type(error).__name__ in fatal_names:
        return True
    return any(klass.__name__ in fatal_names for klass in type(error).__mro__)


def invoke_with_fallback(
    handler: Callable[[str], Any],
    primary_model: str,
    chain: FallbackChain | None,
    *,
    is_fatal: Callable[[BaseException], bool] = default_is_fatal,
) -> FallbackResult:
    """Invoke ``handler(model)``, walking the fallback chain on failure.

    ``handler`` is called with the primary model first. On a non-fatal
    exception the chain is walked in order; each attempt is recorded as a
    :class:`FallbackEvent`. A fatal error re-raises immediately — it never
    consumes fallback attempts. If the chain is exhausted the last error is
    re-raised with its original traceback, and the caller can inspect the
    full attempt history via the attached ``fallback_events`` attribute.
    """
    if not primary_model or not primary_model.strip():
        raise FallbackConfigError("primary model must be a non-empty string")
    events: list[FallbackEvent] = []
    models = [primary_model, *(chain.models if chain else ())]
    # Sentinel: only surfaced if the loop never runs, which the primary-model
    # validation above makes impossible — it exists so the walk always ends in
    # raise/return without a None narrow.
    last_error: BaseException = FallbackConfigError("no fallback attempts were made")
    for attempt, model in enumerate(models, start=1):
        try:
            value = handler(model)
        except BaseException as error:
            if is_fatal(error):
                events.append(
                    FallbackEvent(model=model, attempt=attempt, error=repr(error), fatal=True)
                )
                error.fallback_events = events  # type: ignore[attr-defined]
                raise
            events.append(FallbackEvent(model=model, attempt=attempt, error=repr(error)))
            last_error = error
            continue
        events.append(FallbackEvent(model=model, attempt=attempt))
        return FallbackResult(
            value=value,
            model=model,
            attempts=attempt,
            events=events,
            fell_back=attempt > 1,
        )
    # The caller can inspect the full attempt history even on failure.
    last_error.fallback_events = events  # type: ignore[attr-defined]
    raise last_error
