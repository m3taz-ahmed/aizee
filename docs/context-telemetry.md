# LLM Context Size Telemetry

Persistent, size-only per-call telemetry for every governed LLM request that
passes through the gateway proxy (`runtime/gateway_proxy.py`). Adopted
clean-room from ARTEX's measurement-first approach: measure what actually
fills the context window before changing any prompt, compaction, or caching
policy.

**On by default.** Set `AIZEE_CONTEXT_TELEMETRY=0|false|off|no` to disable
collection entirely — no sizing work runs and no rows are written.

## What is stored (and what is never stored)

Each LLM call writes one row to `state/context_telemetry.db` (SQLite, WAL)
containing **only**:

- byte sizes per section: system prompt, tools manifest, messages split by
  role (`system` / `user` / `assistant` / other), last message, and the
  `tool_result` subset (informational, never double-counted);
- counts: messages, tools;
- token usage metadata from the provider response: `input_tokens`,
  `output_tokens`, `cache_read_tokens`, `cache_write_tokens`
  (Anthropic and OpenAI shapes, plus SSE streams best-effort);
- routing metadata: provider name, model, tier, path, outcome, status,
  timestamp.

**Never stored:** prompt text, message content, tool schemas, or any
free-form metadata bag. The fixed column set *is* the privacy guarantee.
This telemetry is independent of any body recording and stays on even when
full request/response logging is disabled.

## Measurement semantics

- Plain text is measured as UTF-8 byte length.
- Structured values (messages, tools arrays, `tool_result` blocks) are
  measured as canonical compact serialized size, mirroring ARTEX's
  `len(json.Marshal(...))` rule.
- Pro-rata token attribution: each section's share of real `input_tokens`
  is computed by byte proportion per call, so the six partition shares sum
  to ~1.0. `cache_read_ratio = SUM(cache_read) / SUM(input_tokens)`.

## Querying

```text
aizee telemetry context [--days 30] [--top 20]
```

Returns `enabled`, row count, and `by_provider_model` entries with calls,
token totals, `cache_read_ratio`, input p50/p90/p99/max, average sizes, and
pro-rata `shares`.

## Retention

One row per completion call (~200 bytes plus indexes). Purge old rows:

```text
aizee telemetry context-purge --days 30
```

## Cache-aware cost accounting

Every served call is also priced with cache-aware arithmetic
(`runtime/cost_accounting.py`) and the metered cost is:

1. recorded on the telemetry row (`cost_usd`, `cost_priced`) — point-in-time
   cost, immune to later pricing-table changes; aggregated per
   provider/model/tier in `aizee telemetry context`;
2. settled into the session budget via `BudgetManager.record_usage` — a pure
   accounting write with no enforcement, so real spend lands even when a
   budget is already exhausted. The pre-call gate still charges estimated
   tokens exactly once; cost settlement is additive and never double-counts.

Provider usage semantics differ and are encoded explicitly:

- **anthropic**: `input_tokens` excludes cached tokens; cache reads bill at
  0.1x input, cache writes at 1.25x input.
- **openai**: `prompt_tokens` includes the cached subset; fresh input is the
  difference, cached tokens bill at 0.5x input.
- **unknown kinds**: conservative fail-safe — cache bills at full input
  price, so a budget is never under-charged.

Models absent from the pricing table (including free local endpoints) are
**unpriced**: cost 0, `cost_priced` false — no invented numbers enter the
ledger. Model ids are matched exactly, then normalized (date suffixes and
dot/dash drift, e.g. `claude-3-5-sonnet-20241022` → `claude-3.5-sonnet`).

## Failure discipline

Telemetry never raises and never blocks a call: measurement degradation
yields zeroed sizes, an unwritable database yields a dropped row, and both
are logged — the governed path is never at risk from an observability
feature.
