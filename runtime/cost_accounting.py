"""Cache-aware LLM cost accounting.

Clean-room adoption of ARTEX's cache-aware budget accounting: prompt-cache
reads and writes are priced as separate token classes, not folded into a
single input price. Without this, cache-heavy agent workloads are over-billed
by up to 10x in the budget ledger (cache reads on Anthropic cost 0.1x input)
or under-billed when cache writes carry a premium (1.25x input).

Provider usage semantics differ and are encoded explicitly:

- **anthropic**: usage buckets are disjoint — ``input_tokens`` excludes
  cached tokens; ``cache_read_input_tokens`` and ``cache_creation_input_tokens``
  are separate billing classes.
- **openai**: ``prompt_tokens`` *includes* the cached subset reported in
  ``prompt_tokens_details.cached_tokens`` — fresh input is the difference.
  Cache writes carry no premium.
- **unknown kinds**: conservative fail-safe — cached tokens are billed at
  full input price (never under-charge a budget).

Pricing itself lives in ``budget_advanced.ModelCostOptimizer.PRICING``; this
module is the pure arithmetic layer. Models absent from the pricing table are
the caller's decision: the gateway treats them as unpriced (cost 0, flagged)
rather than inventing numbers — local/free endpoints stay free and no fake
precision enters the ledger.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_DATE_SUFFIX = re.compile(r"-(20\d{6}|20\d{2}-\d{2}-\d{2})$")


def normalize_model_key(model: str) -> str:
    """Canonical comparison key: lowercase, dotted versions dashed, no date suffix.

    ``claude-3-5-sonnet-20241022`` and the table entry ``claude-3.5-sonnet``
    both reduce to ``claude-3-5-sonnet``.
    """
    key = model.strip().lower().replace(".", "-")
    return _DATE_SUFFIX.sub("", key)


def pricing_for(model: str, table: dict[str, tuple[float, float]]) -> tuple[float, float] | None:
    """Resolve per-1M-token (input, output) pricing for a model id.

    Exact table hit first, then normalized comparison (version-date suffixes
    and dot/dash drift). No match means unpriced — callers must not invent
    numbers for unknown models.
    """
    exact = table.get(model)
    if exact is not None:
        return exact
    wanted = normalize_model_key(model)
    if not wanted:
        return None
    for key, value in table.items():
        if normalize_model_key(key) == wanted:
            return value
    return None

# Cache pricing multipliers relative to the model's input price.
_ANTHROPIC_READ = 0.1
_ANTHROPIC_WRITE = 1.25
_OPENAI_READ = 0.5


@dataclass(frozen=True)
class CacheRates:
    """Cache token pricing for one provider shape."""

    read_multiplier: float
    write_multiplier: float
    input_includes_cached: bool


RATES: dict[str, CacheRates] = {
    "anthropic": CacheRates(_ANTHROPIC_READ, _ANTHROPIC_WRITE, input_includes_cached=False),
    "openai": CacheRates(_OPENAI_READ, 1.0, input_includes_cached=True),
}
_CONSERVATIVE = CacheRates(1.0, 1.0, input_includes_cached=False)


def rates_for(kind: str) -> CacheRates:
    """Cache rates for a provider kind; unknown kinds fail safe (full price)."""
    return RATES.get(kind.strip().lower(), _CONSERVATIVE)


@dataclass(frozen=True)
class CostBreakdown:
    """One call's cost decomposition in USD."""

    fresh_input_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    output_tokens: int
    input_cost: float
    cache_read_cost: float
    cache_write_cost: float
    output_cost: float
    total: float

    def to_dict(self) -> dict[str, float | int]:
        return {
            "fresh_input_tokens": self.fresh_input_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cache_write_tokens": self.cache_write_tokens,
            "output_tokens": self.output_tokens,
            "input_cost": round(self.input_cost, 8),
            "cache_read_cost": round(self.cache_read_cost, 8),
            "cache_write_cost": round(self.cache_write_cost, 8),
            "output_cost": round(self.output_cost, 8),
            "total": round(self.total, 8),
        }


def compute_cost(
    input_price: float,
    output_price: float,
    *,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    kind: str = "anthropic",
) -> CostBreakdown:
    """Compute one call's cost from per-1M-token prices and usage.

    ``input_price``/``output_price`` are USD per million tokens. Token counts
    come from the provider's usage object; the cache-aware split follows the
    provider kind's reporting semantics.
    """
    rates = rates_for(kind)
    if rates.input_includes_cached:
        fresh_input = max(0, input_tokens - cache_read_tokens)
    else:
        fresh_input = max(0, input_tokens)
    cache_read = max(0, cache_read_tokens)
    cache_write = max(0, cache_write_tokens)
    output = max(0, output_tokens)

    input_cost = fresh_input / 1_000_000 * input_price
    read_cost = cache_read / 1_000_000 * input_price * rates.read_multiplier
    write_cost = cache_write / 1_000_000 * input_price * rates.write_multiplier
    output_cost = output / 1_000_000 * output_price
    return CostBreakdown(
        fresh_input_tokens=fresh_input,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
        output_tokens=output,
        input_cost=input_cost,
        cache_read_cost=read_cost,
        cache_write_cost=write_cost,
        output_cost=output_cost,
        total=input_cost + read_cost + write_cost + output_cost,
    )
