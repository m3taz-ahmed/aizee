#!/usr/bin/env python3
"""Tests for runtime/modelfallback — fallback chains with fatal-error admission."""
from __future__ import annotations

import pytest

from runtime.modelfallback import (
    FallbackChain,
    FallbackConfigError,
    default_is_fatal,
    invoke_with_fallback,
)

# -- chain parsing/validation -------------------------------------------------


def test_parse_comma_separated():
    chain = FallbackChain.parse("openai/gpt-5, anthropic/claude-sonnet")
    assert chain is not None
    assert chain.models == ("openai/gpt-5", "anthropic/claude-sonnet")


def test_parse_json_array():
    chain = FallbackChain.parse('["a/one", "b/two"]')
    assert chain is not None
    assert chain.models == ("a/one", "b/two")


def test_parse_auto_returns_none():
    assert FallbackChain.parse("auto") is None
    assert FallbackChain.parse("") is None
    assert FallbackChain.parse("  ") is None


def test_parse_none_disables():
    chain = FallbackChain.parse("none")
    assert chain is not None
    assert chain.models == ()


def test_parse_invalid_json_raises():
    with pytest.raises(FallbackConfigError, match="invalid JSON"):
        FallbackChain.parse("[not valid json")


def test_parse_non_array_json_treated_as_model_id():
    # Lenient parsing: only '['-prefixed input goes through JSON; anything
    # else is a comma-separated model list, even when it looks like JSON.
    chain = FallbackChain.parse('{"model": "x"}')
    assert chain is not None and chain.models


def test_empty_primary_rejected():
    with pytest.raises(FallbackConfigError, match="primary model"):
        invoke_with_fallback(lambda m: m, "  ", None)


def test_duplicate_models_rejected():
    with pytest.raises(FallbackConfigError, match="unique"):
        FallbackChain(models=("a/one", "a/one"))


def test_chain_length_capped():
    models = tuple(f"m/{i}" for i in range(9))
    with pytest.raises(FallbackConfigError, match="capped"):
        FallbackChain(models=models)


def test_empty_model_id_rejected():
    with pytest.raises(FallbackConfigError, match="non-empty"):
        FallbackChain(models=("  ",))


def test_max_chain_length_accepted():
    models = tuple(f"m/{i}" for i in range(8))
    chain = FallbackChain(models=models)
    assert len(chain.models) == 8


# -- fatal classification ------------------------------------------------------


class BudgetExceededError(Exception):
    pass


class ProviderOutageError(Exception):
    pass


def test_budget_errors_are_fatal():
    assert default_is_fatal(BudgetExceededError("cap"))


def test_fatal_detected_via_mro():
    class CustomBudgetError(BudgetExceededError):
        pass

    assert default_is_fatal(CustomBudgetError("cap"))


def test_provider_outage_not_fatal():
    assert not default_is_fatal(ProviderOutageError("down"))


def test_permission_error_fatal():
    assert not default_is_fatal(ValueError("x"))


# -- invocation walking ----------------------------------------------------------


def test_primary_success_no_fallback():
    calls = []
    result = invoke_with_fallback(
        lambda m: calls.append(m) or f"ok-{m}", "primary", FallbackChain(models=("fb1",))
    )
    assert result.value == "ok-primary"
    assert result.model == "primary"
    assert result.attempts == 1
    assert not result.fell_back
    assert calls == ["primary"]


def test_fallback_engaged_on_failure():
    def handler(model):
        if model == "primary":
            raise ProviderOutageError("down")
        return f"ok-{model}"

    result = invoke_with_fallback(handler, "primary", FallbackChain(models=("fb1", "fb2")))
    assert result.value == "ok-fb1"
    assert result.fell_back
    assert result.attempts == 2
    assert len(result.events) == 2
    assert result.events[0].error is not None
    assert result.events[1].error is None


def test_second_fallback_when_first_fails():
    def handler(model):
        if model in {"primary", "fb1"}:
            raise ProviderOutageError("down")
        return "ok-fb2"

    result = invoke_with_fallback(handler, "primary", FallbackChain(models=("fb1", "fb2")))
    assert result.value == "ok-fb2"
    assert result.attempts == 3


def test_fatal_error_never_walks():
    calls = []

    def handler(model):
        calls.append(model)
        raise BudgetExceededError("cap hit")

    with pytest.raises(BudgetExceededError):
        invoke_with_fallback(handler, "primary", FallbackChain(models=("fb1", "fb2")))
    assert calls == ["primary"]  # no fallback consumed for a governance error


def test_fatal_mid_chain_stops_walk():
    def handler(model):
        if model == "primary":
            raise ProviderOutageError("down")
        raise BudgetExceededError("cap")

    with pytest.raises(BudgetExceededError) as excinfo:
        invoke_with_fallback(handler, "primary", FallbackChain(models=("fb1", "fb2")))
    events = excinfo.value.fallback_events
    assert events[-1].fatal
    assert len(events) == 2  # primary + fb1 — fb2 never tried


def test_chain_exhausted_raises_last_with_events():
    def handler(model):
        raise ProviderOutageError(f"{model} down")

    with pytest.raises(ProviderOutageError, match="fb1 down") as excinfo:
        invoke_with_fallback(handler, "primary", FallbackChain(models=("fb1",)))
    events = excinfo.value.fallback_events
    assert len(events) == 2
    assert all(e.error for e in events)


def test_none_chain_primary_only():
    def handler(model):
        raise ProviderOutageError("down")

    with pytest.raises(ProviderOutageError):
        invoke_with_fallback(handler, "primary", None)


def test_empty_chain_disables_fallback():
    calls = []

    def handler(model):
        calls.append(model)
        raise ProviderOutageError("down")

    with pytest.raises(ProviderOutageError):
        invoke_with_fallback(handler, "primary", FallbackChain(models=()))
    assert calls == ["primary"]


def test_custom_is_fatal_predicate():
    class Fatal24hError(Exception):
        pass

    def handler(model):
        raise Fatal24hError("retry tomorrow")

    with pytest.raises(Fatal24hError):
        invoke_with_fallback(
            handler, "primary", FallbackChain(models=("fb1",)),
            is_fatal=lambda e: isinstance(e, Fatal24hError),
        )


def test_events_form_audit_trail():
    def handler(model):
        if model != "fb2":
            raise ProviderOutageError(f"{model} down")
        return "ok"

    result = invoke_with_fallback(handler, "primary", FallbackChain(models=("fb1", "fb2")))
    models_tried = [e.model for e in result.events]
    assert models_tried == ["primary", "fb1", "fb2"]
    assert result.events[-1].attempt == 3
