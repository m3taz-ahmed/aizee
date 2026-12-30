#!/usr/bin/env python3
"""OpenInference semantic conventions projection (evaluative adoption).

OpenInference standardizes the attribute vocabulary of AI observability so
traces are portable across backends (Phoenix, OTEL collectors, Langfuse).
aiZee does not run an OTEL pipeline today — this module is the
*conventions layer* that makes adding one a pure transport decision:
events are projected into the standard shape at the boundary, and the
vocabulary is pinned in one place instead of leaking ad-hoc keys into
every call site.

Design constraints:

- Projection is PURE: it never mutates the source event, and hygiene
  (redaction, size bounding) is applied upstream in audit/telemetry —
  this module trusts but verifies nothing twice.
- Unknown/unmappable fields are dropped, not invented: a partial standard
  shape beats a creative one.
"""

from __future__ import annotations

from typing import Any

# Attribute keys — the OpenInference semantic conventions vocabulary.
# Pinned as constants so typos are import errors, not silent schema drift.
INPUT_VALUE = "input.value"
OUTPUT_VALUE = "output.value"
SESSION_ID = "session.id"
USER_ID = "user.id"
LLM_MODEL_NAME = "llm.model_name"
LLM_TOKEN_COUNT_PROMPT = "llm.token_count.prompt"
LLM_TOKEN_COUNT_COMPLETION = "llm.token_count.completion"
LLM_TOKEN_COUNT_TOTAL = "llm.token_count.total"
TOOL_NAME = "tool.name"
TOOL_PARAMETERS = "tool.parameters"
METADATA = "metadata"
TAGS = "tag.tags"
SPAN_KIND = "openinference.span.kind"

# Span kinds defined by the specification.
KIND_AGENT = "AGENT"
KIND_LLM = "LLM"
KIND_TOOL = "TOOL"
KIND_CHAIN = "CHAIN"
KIND_RETRIEVER = "RETRIEVER"
KIND_UNKNOWN = "UNKNOWN"

# aiZee action types carrying language-model semantics.
_LLM_ACTIONS = {"llm", "completion", "chat", "embedding", "generate"}
# Action types that are tool invocations (including MCP calls).
_TOOL_ACTIONS = {"mcp", "tool", "exec", "write", "read"}
# Retrieval-shaped actions.
_RETRIEVER_ACTIONS = {"search", "recall", "retrieve", "memory_read"}


def span_kind_for_action(action_type: str) -> str:
    """Map an aiZee action type to an OpenInference span kind.

    Defaults to AGENT for unrecognized types: agent orchestration is the
    honest fallback in an agent runtime — UNKNOWN would discard routing
    information the kind still carries.
    """
    normalized = action_type.strip().lower()
    if normalized in _LLM_ACTIONS:
        return KIND_LLM
    if normalized in _TOOL_ACTIONS:
        return KIND_TOOL
    if normalized in _RETRIEVER_ACTIONS:
        return KIND_RETRIEVER
    return KIND_AGENT


def project_event(event: Any) -> dict[str, Any]:
    """Project a telemetry event into OpenInference-shaped attributes.

    Accepts any object with the TelemetryEvent field layout (duck-typed so
    the projection never imports the telemetry module — no cycles). Only
    fields with a standard home are projected; everything else lands in
    ``metadata`` unchanged if a metadata dict exists.
    """
    attrs: dict[str, Any] = {}

    action = str(getattr(event, "action", "") or "")
    event_type = str(getattr(event, "type", "") or "")
    attrs[SPAN_KIND] = span_kind_for_action(event_type or action)

    tokens = getattr(event, "tokens", 0) or 0
    if tokens:
        # aiZee tracks a single aggregate; total is the honest projection —
        # splitting it across prompt/completion would fabricate data.
        attrs[LLM_TOKEN_COUNT_TOTAL] = int(tokens)

    if action and attrs[SPAN_KIND] == KIND_TOOL:
        attrs[TOOL_NAME] = action

    metadata = getattr(event, "metadata", None)
    if isinstance(metadata, dict) and metadata:
        attrs[METADATA] = dict(metadata)
        # Well-known identity keys graduate to first-class attributes.
        for source_key, target in (("session_id", SESSION_ID), ("user_id", USER_ID)):
            value = metadata.get(source_key)
            if isinstance(value, str) and value:
                attrs[target] = value
        model = metadata.get("model")
        if isinstance(model, str) and model:
            attrs[LLM_MODEL_NAME] = model
        prompt_tokens = metadata.get("prompt_tokens")
        completion_tokens = metadata.get("completion_tokens")
        if isinstance(prompt_tokens, int):
            attrs[LLM_TOKEN_COUNT_PROMPT] = prompt_tokens
        if isinstance(completion_tokens, int):
            attrs[LLM_TOKEN_COUNT_COMPLETION] = completion_tokens

    status = str(getattr(event, "status", "") or "")
    if status:
        attrs[OUTPUT_VALUE] = status
    return attrs
