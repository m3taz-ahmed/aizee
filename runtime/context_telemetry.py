"""Persistent size-only LLM context telemetry.

Clean-room adoption of ARTEX's ``llm_context`` measurement phase: every
governed LLM call persists one row of **sizes and counts only** — never
prompt, message, or tool content — so operators can answer "what actually
fills the context window" with real distributions (p50/p90/p99), cache
reuse ratios, and pro-rata byte shares instead of guesses.

Storage is SQLite (one lightweight INSERT per call) separate from the
JSONL event telemetry in ``runtime/telemetry.py``: this surface is
high-volume and aggregation-oriented, and its fixed column set is the
size-only guarantee — there is no free-form metadata bag for content to
leak into.

Measurement semantics (``measure_payload_sizes``):
- plain text is measured as UTF-8 byte length;
- structured values (messages, tools arrays, tool_result blocks) are
  measured as their canonical compact serialized size, mirroring ARTEX's
  ``len(json.Marshal(...))`` rule;
- ``tool_result_bytes`` is an informational *subset* of the message
  partition (never added to the partition total twice).

The store never raises: telemetry must not sink the governed path. Set
``AIZEE_CONTEXT_TELEMETRY=0|false|off|no`` to disable collection entirely.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS llm_context (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    tier TEXT NOT NULL,
    path TEXT NOT NULL,
    outcome TEXT NOT NULL,
    status INTEGER NOT NULL,
    system_bytes INTEGER NOT NULL,
    tools_bytes INTEGER NOT NULL,
    tool_count INTEGER NOT NULL,
    message_count INTEGER NOT NULL,
    messages_system_bytes INTEGER NOT NULL,
    messages_user_bytes INTEGER NOT NULL,
    messages_assistant_bytes INTEGER NOT NULL,
    messages_other_bytes INTEGER NOT NULL,
    last_message_bytes INTEGER NOT NULL,
    tool_result_bytes INTEGER NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cache_read_tokens INTEGER NOT NULL,
    cache_write_tokens INTEGER NOT NULL,
    cost_usd REAL NOT NULL DEFAULT 0,
    cost_priced INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_llm_context_ts ON llm_context(ts);
"""

# Columns added after the first schema draft; ensured idempotently because
# CREATE TABLE IF NOT EXISTS never alters an existing database.
_COST_COLUMNS = (
    ("cost_usd", "REAL NOT NULL DEFAULT 0"),
    ("cost_priced", "INTEGER NOT NULL DEFAULT 0"),
)

_DISABLE_VALUES = frozenset({"0", "false", "off", "no"})
_PARTITION_FIELDS = (
    "system_bytes",
    "tools_bytes",
    "messages_system_bytes",
    "messages_user_bytes",
    "messages_assistant_bytes",
    "messages_other_bytes",
)


def telemetry_enabled(environ: dict[str, str] | None = None) -> bool:
    """On by default; ``AIZEE_CONTEXT_TELEMETRY=0|false|off|no`` disables."""
    env = os.environ if environ is None else environ
    return env.get("AIZEE_CONTEXT_TELEMETRY", "").strip().lower() not in _DISABLE_VALUES


def wire_bytes(value: Any) -> int:
    """Canonical compact UTF-8 serialized size of a JSON-shaped value."""
    return len(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def _text_bytes(text: Any) -> int:
    return len(text.encode("utf-8")) if isinstance(text, str) and text else 0


@dataclass(frozen=True)
class ContextSizes:
    """Size-only decomposition of one outbound LLM request payload."""

    system_bytes: int = 0
    tools_bytes: int = 0
    tool_count: int = 0
    message_count: int = 0
    messages_system_bytes: int = 0
    messages_user_bytes: int = 0
    messages_assistant_bytes: int = 0
    messages_other_bytes: int = 0
    last_message_bytes: int = 0
    tool_result_bytes: int = 0

    @property
    def total_bytes(self) -> int:
        """Partition total; tool_result subset intentionally excluded."""
        return (
            self.system_bytes
            + self.tools_bytes
            + self.messages_system_bytes
            + self.messages_user_bytes
            + self.messages_assistant_bytes
            + self.messages_other_bytes
        )


def _measure_system(system: Any) -> int:
    """System prompt bytes: text length for strings, per-block for lists."""
    if isinstance(system, str):
        return _text_bytes(system)
    if isinstance(system, list):
        total = 0
        for block in system:
            if isinstance(block, dict):
                total += _text_bytes(block.get("text")) or wire_bytes(block)
        return total
    return 0


def _measure_messages(messages: Any) -> dict[str, int]:
    """Per-role serialized sizes plus last-message and tool-result subset."""
    out = {
        "count": 0, "system": 0, "user": 0, "assistant": 0, "other": 0,
        "last": 0, "tool_result": 0,
    }
    if not isinstance(messages, list) or not messages:
        return out
    bucket = {"system": "system", "user": "user", "assistant": "assistant"}
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        size = wire_bytes(msg)
        out["count"] += 1
        out["last"] = size
        out[bucket.get(str(msg.get("role", "")), "other")] += size
        content = msg.get("content")
        if str(msg.get("role", "")) == "tool":
            out["tool_result"] += size  # OpenAI-shaped tool reply messages
        elif isinstance(content, list):
            out["tool_result"] += sum(
                wire_bytes(block)
                for block in content
                if isinstance(block, dict) and block.get("type") == "tool_result"
            )
    return out


def measure_payload_sizes(payload: dict[str, Any]) -> ContextSizes:
    """Decompose a provider request into byte sizes. Never raises."""
    try:
        return _measure_payload(payload)
    except Exception:  # aizee-scan: ignore A10-SWALLOW — telemetry degrades to zeros, never sinks a call
        logger.warning("context telemetry measurement degraded", exc_info=True)
        return ContextSizes()


def _measure_payload(payload: dict[str, Any]) -> ContextSizes:
    msgs = _measure_messages(payload.get("messages"))
    tools = payload.get("tools")
    prompt = payload.get("prompt")
    return ContextSizes(
        system_bytes=_measure_system(payload.get("system")),
        tools_bytes=wire_bytes(tools) if isinstance(tools, list) and tools else 0,
        tool_count=len(tools) if isinstance(tools, list) else 0,
        message_count=msgs["count"],
        messages_system_bytes=msgs["system"],
        messages_user_bytes=msgs["user"],
        messages_assistant_bytes=msgs["assistant"],
        messages_other_bytes=msgs["other"] + _text_bytes(prompt),
        last_message_bytes=msgs["last"],
        tool_result_bytes=msgs["tool_result"],
    )


@dataclass(frozen=True)
class Usage:
    """Normalized provider usage metadata (zeros when unknown)."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


def _usage_from_dict(data: dict[str, Any]) -> Usage:
    usage = data.get("usage")
    if not isinstance(usage, dict):
        return Usage()
    details = usage.get("prompt_tokens_details")
    cached = details.get("cached_tokens", 0) if isinstance(details, dict) else 0

    def _num(key: str, fallback: int = 0) -> int:
        value = usage.get(key, fallback)
        return int(value) if isinstance(value, (int, float)) else fallback

    return Usage(
        input_tokens=_num("input_tokens", _num("prompt_tokens")),
        output_tokens=_num("output_tokens", _num("completion_tokens")),
        cache_read_tokens=_num("cache_read_input_tokens", int(cached) if isinstance(cached, (int, float)) else 0),
        cache_write_tokens=_num("cache_creation_input_tokens"),
    )


def _merge_sse_usage(acc: list[int], usage: dict[str, Any]) -> None:
    """Merge one SSE usage object: input/cache first-wins, output last-wins."""
    parsed = _usage_from_dict({"usage": usage})
    if parsed.input_tokens and not acc[0]:
        acc[0] = parsed.input_tokens
    if parsed.output_tokens:
        acc[1] = parsed.output_tokens
    if parsed.cache_read_tokens and not acc[2]:
        acc[2] = parsed.cache_read_tokens
    if parsed.cache_write_tokens and not acc[3]:
        acc[3] = parsed.cache_write_tokens


def _parse_json_usage(body: bytes) -> Usage | None:
    """Usage from a complete JSON response body; None when not a JSON object."""
    try:
        parsed = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if isinstance(parsed, dict):
        return _usage_from_dict(parsed)
    return None


def _scan_sse_usage(body: bytes) -> Usage:
    """Merge usage across SSE ``data:`` events (message_start/_delta shapes)."""
    acc = [0, 0, 0, 0]
    for line in body.decode("utf-8", "replace").splitlines():
        if not line.startswith("data:"):
            continue
        try:
            event = json.loads(line[5:].strip())
        except ValueError:
            continue  # [DONE] and keep-alives are not JSON
        if isinstance(event, dict) and isinstance(event.get("usage"), dict):
            _merge_sse_usage(acc, event["usage"])
    return Usage(input_tokens=acc[0], output_tokens=acc[1], cache_read_tokens=acc[2], cache_write_tokens=acc[3])


def extract_usage(body: bytes, path: str) -> Usage:
    """Best-effort usage extraction from a response body.

    Handles plain JSON responses (Anthropic and OpenAI shapes) and SSE
    streams (``data:`` lines carrying usage in message_start/message_delta
    or OpenAI's final usage chunk). Unparseable bodies degrade to zeros —
    the size-only row still records.
    """
    del path  # shape detection is key-based; both supported shapes share keys
    direct = _parse_json_usage(body)
    if direct is not None:
        return direct
    return _scan_sse_usage(body)


def _percentile(sorted_values: list[int], quantile: float) -> float:
    """Linear-interpolation percentile matching SQL PERCENTILE_CONT."""
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    rank = quantile * (len(sorted_values) - 1)
    low = int(rank)
    high = min(low + 1, len(sorted_values) - 1)
    fraction = rank - low
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * fraction


class ContextTelemetryStore:
    """SQLite-backed size-only per-call telemetry store.

    Opens a short-lived connection per operation: safe under the
    ThreadingHTTPServer gateway without shared-connection hazards, and the
    one-row-per-call volume makes the overhead negligible. Never raises.
    """

    def __init__(self, db_path: Path, *, enabled: bool | None = None) -> None:
        self.db_path = Path(db_path)
        self.enabled = telemetry_enabled() if enabled is None else enabled
        self._lock = threading.Lock()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(_SCHEMA)
        existing = {row[1] for row in conn.execute("PRAGMA table_info(llm_context)")}
        for name, definition in _COST_COLUMNS:
            if name not in existing:
                conn.execute(f"ALTER TABLE llm_context ADD COLUMN {name} {definition}")
        return conn

    def record(
        self,
        *,
        provider: str,
        model: str,
        tier: str,
        path: str,
        outcome: str,
        status: int,
        sizes: ContextSizes,
        usage: Usage,
        cost_usd: float = 0.0,
        cost_priced: bool = False,
    ) -> bool:
        """Insert one size-only row. Returns False when disabled or degraded."""
        if not self.enabled:
            return False
        row = (
            datetime.now(timezone.utc).isoformat(),
            provider, model, tier, path, outcome, int(status),
            sizes.system_bytes, sizes.tools_bytes, sizes.tool_count, sizes.message_count,
            sizes.messages_system_bytes, sizes.messages_user_bytes,
            sizes.messages_assistant_bytes, sizes.messages_other_bytes,
            sizes.last_message_bytes, sizes.tool_result_bytes,
            usage.input_tokens, usage.output_tokens, usage.cache_read_tokens, usage.cache_write_tokens,
            float(cost_usd), 1 if cost_priced else 0,
        )
        try:
            with self._lock, self._connect() as conn:
                conn.execute(
                    "INSERT INTO llm_context (ts, provider, model, tier, path, outcome, status,"
                    " system_bytes, tools_bytes, tool_count, message_count,"
                    " messages_system_bytes, messages_user_bytes, messages_assistant_bytes,"
                    " messages_other_bytes, last_message_bytes, tool_result_bytes,"
                    " input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,"
                    " cost_usd, cost_priced)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    row,
                )
            return True
        except (sqlite3.Error, OSError):  # aizee-scan: ignore A10-SWALLOW — telemetry degrades, never sinks the call
            logger.warning("context telemetry write degraded", exc_info=True)
            return False

    def count_rows(self) -> int:
        """Total stored rows (0 when the db is unreadable)."""
        try:
            with self._connect() as conn:
                row = conn.execute("SELECT COUNT(*) FROM llm_context").fetchone()
            return int(row[0]) if row else 0
        except (sqlite3.Error, OSError):
            return 0

    def purge(self, *, older_than_days: int) -> int:
        """Delete rows older than the retention window; returns deleted count."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=older_than_days)).isoformat()
        try:
            with self._lock, self._connect() as conn:
                cursor = conn.execute("DELETE FROM llm_context WHERE ts < ?", (cutoff,))
                return int(cursor.rowcount)
        except (sqlite3.Error, OSError):
            logger.warning("context telemetry purge degraded", exc_info=True)
            return 0

    def rows_since(self, days: int) -> list[sqlite3.Row]:
        """All rows inside the window, oldest first."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        try:
            with self._connect() as conn:
                conn.row_factory = sqlite3.Row
                return list(conn.execute(
                    "SELECT * FROM llm_context WHERE ts >= ? ORDER BY ts", (cutoff,),
                ).fetchall())
        except (sqlite3.Error, OSError):
            return []

    def summary(self, *, days: int = 30, top: int = 20) -> dict[str, Any]:
        """Aggregate distributions, cache reuse, and pro-rata byte shares."""
        groups: dict[tuple[str, str, str], list[sqlite3.Row]] = {}
        for row in self.rows_since(days):
            key = (str(row["provider"]), str(row["model"]), str(row["tier"]))
            groups.setdefault(key, []).append(row)
        entries = [_summarize_group(key, rows) for key, rows in groups.items()]
        entries.sort(key=lambda e: e["input_tokens"], reverse=True)
        return {
            "enabled": self.enabled,
            "days": days,
            "rows": sum(len(rows) for rows in groups.values()),
            "by_provider_model": entries[: max(1, top)],
        }


def _summarize_group(key: tuple[str, str, str], rows: list[sqlite3.Row]) -> dict[str, Any]:
    """One provider/model/tier aggregate: percentiles, ratios, shares."""
    inputs = sorted(int(r["input_tokens"]) for r in rows)
    total_input = sum(inputs)
    cache_read = sum(int(r["cache_read_tokens"]) for r in rows)
    return {
        "provider": key[0],
        "model": key[1],
        "tier": key[2],
        "calls": len(rows),
        "input_tokens": total_input,
        "output_tokens": sum(int(r["output_tokens"]) for r in rows),
        "cost_usd": round(sum(float(r["cost_usd"]) for r in rows), 6),
        "priced_calls": sum(1 for r in rows if int(r["cost_priced"])),
        "cache_read_ratio": round(cache_read / total_input, 4) if total_input else 0.0,
        "input_p50": round(_percentile(inputs, 0.50), 1),
        "input_p90": round(_percentile(inputs, 0.90), 1),
        "input_p99": round(_percentile(inputs, 0.99), 1),
        "input_max": inputs[-1] if inputs else 0,
        "avg_total_bytes": round(sum(_row_total(r) for r in rows) / len(rows), 1),
        "avg_last_message_bytes": round(sum(int(r["last_message_bytes"]) for r in rows) / len(rows), 1),
        "shares": _pro_rata_shares(rows),
    }


def _row_total(row: sqlite3.Row) -> int:
    return sum(int(row[field]) for field in _PARTITION_FIELDS)


_SHARE_KEYS: dict[str, str] = {
    "system_bytes": "system",
    "tools_bytes": "tools",
    "messages_system_bytes": "messages_system",
    "messages_user_bytes": "user",
    "messages_assistant_bytes": "assistant",
    "messages_other_bytes": "other",
}


def _pro_rata_shares(rows: list[sqlite3.Row]) -> dict[str, float]:
    """Input-token-weighted byte shares; the six partitions sum to ~1.0."""
    weighted = dict.fromkeys(_PARTITION_FIELDS, 0.0)
    tool_result = 0.0
    denominator = 0.0
    for row in rows:
        total = _row_total(row)
        input_tokens = int(row["input_tokens"])
        if total <= 0 or input_tokens <= 0:
            continue
        denominator += input_tokens
        for field in _PARTITION_FIELDS:
            weighted[field] += input_tokens * (int(row[field]) / total)
        tool_result += input_tokens * (int(row["tool_result_bytes"]) / total)
    shares = {
        _SHARE_KEYS[field]: round(weighted[field] / denominator, 4) if denominator else 0.0
        for field in _PARTITION_FIELDS
    }
    shares["tool_result_subset"] = round(tool_result / denominator, 4) if denominator else 0.0
    return shares
