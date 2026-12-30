"""Tests for the OpenInference conventions projection."""

from __future__ import annotations

from types import SimpleNamespace

from runtime.oi_conventions import (
    INPUT_VALUE,  # noqa: F401 - exported constant pinned by import
    KIND_AGENT,
    KIND_LLM,
    KIND_RETRIEVER,
    KIND_TOOL,
    LLM_MODEL_NAME,
    LLM_TOKEN_COUNT_COMPLETION,
    LLM_TOKEN_COUNT_PROMPT,
    LLM_TOKEN_COUNT_TOTAL,
    METADATA,
    OUTPUT_VALUE,
    SESSION_ID,
    SPAN_KIND,
    TOOL_NAME,
    USER_ID,
    project_event,
    span_kind_for_action,
)


def _event(**overrides):
    base = {
        "timestamp": "2026-01-01T00:00:00Z",
        "type": "mcp",
        "action": "write_file",
        "project": "p",
        "status": "ok",
        "tokens": 0,
        "cost": 0.0,
        "metadata": {},
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def test_span_kind_mapping() -> None:
    assert span_kind_for_action("mcp") == KIND_TOOL
    assert span_kind_for_action("llm") == KIND_LLM
    assert span_kind_for_action("search") == KIND_RETRIEVER
    assert span_kind_for_action("custom-thing") == KIND_AGENT
    assert span_kind_for_action("  MCP  ") == KIND_TOOL  # normalization


def test_tool_action_projects_tool_name() -> None:
    attrs = project_event(_event(type="mcp", action="write_file"))
    assert attrs[SPAN_KIND] == KIND_TOOL
    assert attrs[TOOL_NAME] == "write_file"


def test_non_tool_action_has_no_tool_name() -> None:
    attrs = project_event(_event(type="llm", action="chat"))
    assert attrs[SPAN_KIND] == KIND_LLM
    assert TOOL_NAME not in attrs


def test_aggregate_tokens_project_total_only() -> None:
    # aiZee tracks one aggregate; projecting it as prompt+completion would
    # fabricate data — total is the honest home.
    attrs = project_event(_event(tokens=150))
    assert attrs[LLM_TOKEN_COUNT_TOTAL] == 150
    assert LLM_TOKEN_COUNT_PROMPT not in attrs


def test_zero_tokens_no_token_keys() -> None:
    attrs = project_event(_event(tokens=0))
    assert LLM_TOKEN_COUNT_TOTAL not in attrs


def test_identity_keys_graduate_from_metadata() -> None:
    attrs = project_event(_event(metadata={"session_id": "s-1", "user_id": "u-2"}))
    assert attrs[SESSION_ID] == "s-1"
    assert attrs[USER_ID] == "u-2"


def test_model_and_split_tokens_from_metadata() -> None:
    attrs = project_event(_event(metadata={
        "model": "claude-x", "prompt_tokens": 10, "completion_tokens": 5,
    }))
    assert attrs[LLM_MODEL_NAME] == "claude-x"
    assert attrs[LLM_TOKEN_COUNT_PROMPT] == 10
    assert attrs[LLM_TOKEN_COUNT_COMPLETION] == 5


def test_metadata_passthrough_and_copy() -> None:
    meta = {"custom": "value"}
    attrs = project_event(_event(metadata=meta))
    assert attrs[METADATA] == {"custom": "value"}
    assert attrs[METADATA] is not meta  # projection never aliases input


def test_status_projects_output_value() -> None:
    attrs = project_event(_event(status="denied"))
    assert attrs[OUTPUT_VALUE] == "denied"


def test_empty_event_is_minimal_not_broken() -> None:
    attrs = project_event(SimpleNamespace())
    assert attrs[SPAN_KIND] == KIND_AGENT  # honest fallback
    assert len(attrs) == 1


def test_non_dict_metadata_ignored() -> None:
    attrs = project_event(_event(metadata="not-a-dict"))
    assert METADATA not in attrs


def test_source_event_not_mutated() -> None:
    meta = {"session_id": "s"}
    event = _event(metadata=meta, tokens=5)
    project_event(event)
    assert meta == {"session_id": "s"}
    assert event.tokens == 5
