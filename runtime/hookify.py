"""Hookify rules (affaan-m/ECC hookify adoption).

User-authored guardrails as markdown+frontmatter — no code required. A rule
matches a hook event by regex or structured conditions and emits a ``warn``
or ``block`` message for the agent.

Rule files live in:

- ``<project>/.aizee/hookify/*.md`` — project rules
- ``<project>/.claude/hookify.*.local.md`` — ECC-compatible drop-in
- ``~/.aizee/hookify/*.md`` — user rules, every project

Format::

    ---
    name: warn-env-api-keys
    enabled: true
    event: file            # bash|file|prompt|stop|tool|all
    action: warn           # warn|block
    pattern: API_KEY       # optional regex against the event's primary field
    conditions:            # optional; ALL must match
      - field: file_path
        operator: regex_match
        pattern: \\.env$
    ---
    Message shown to the agent when the rule triggers.

``pattern`` checks the event's primary field (bash->command,
file->file_path, prompt->user_prompt, tool->tool_name, stop->message);
``conditions`` address arbitrary payload fields with named operators.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from runtime.schemas import ValidationError as AizeeValidationError

EVENTS = frozenset({"bash", "file", "prompt", "stop", "tool", "all"})
ACTIONS = frozenset({"warn", "block"})
OPERATORS = frozenset(
    {"regex_match", "contains", "equals", "not_contains", "starts_with", "ends_with"}
)
_PRIMARY_FIELD = {
    "bash": "command",
    "file": "file_path",
    "prompt": "user_prompt",
    "tool": "tool_name",
    "stop": "message",
}
_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


@dataclass(frozen=True)
class HookifyRule:
    """One parsed hookify rule file."""

    name: str
    event: str
    action: str
    message: str
    pattern: str = ""
    conditions: tuple[dict[str, str], ...] = ()
    enabled: bool = True
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "event": self.event,
            "action": self.action,
            "message": self.message,
            "pattern": self.pattern,
            "conditions": list(self.conditions),
            "enabled": self.enabled,
            "source": self.source,
        }


@dataclass(frozen=True)
class HookifyVerdict:
    """A triggered rule."""

    rule: str
    action: str
    message: str
    event: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "action": self.action,
            "message": self.message,
            "event": self.event,
        }


def parse_rule(text: str, source: str = "") -> HookifyRule:
    """Parse one markdown-frontmatter hookify rule. Raises ValidationError."""
    text = text.lstrip("﻿")  # tolerate BOM from Windows editors
    match = _FRONTMATTER_RE.match(text)
    if not match:
        raise AizeeValidationError(f"hookify rule has no frontmatter: {source}")
    try:
        data = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as exc:
        raise AizeeValidationError(f"hookify rule YAML error: {source}: {exc}") from exc
    if not isinstance(data, dict):
        raise AizeeValidationError(f"hookify frontmatter must be a map: {source}")

    name = str(data.get("name") or "").strip()
    if not _NAME_RE.match(name):
        raise AizeeValidationError(
            f"hookify rule name must be kebab-case: {name!r} ({source})"
        )
    event = str(data.get("event") or "").strip().lower()
    if event not in EVENTS:
        raise AizeeValidationError(
            f"hookify rule '{name}': event must be one of {sorted(EVENTS)}"
        )
    action = str(data.get("action") or "warn").strip().lower()
    if action not in ACTIONS:
        raise AizeeValidationError(
            f"hookify rule '{name}': action must be one of {sorted(ACTIONS)}"
        )
    pattern = str(data.get("pattern") or "")
    if pattern:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise AizeeValidationError(
                f"hookify rule '{name}': bad pattern regex: {exc}"
            ) from exc
    raw_conditions = data.get("conditions") or []
    if not isinstance(raw_conditions, list):
        raise AizeeValidationError(f"hookify rule '{name}': conditions must be a list")
    conditions: list[dict[str, str]] = []
    for cond in raw_conditions:
        if not isinstance(cond, dict) or "field" not in cond or "pattern" not in cond:
            raise AizeeValidationError(
                f"hookify rule '{name}': each condition needs field + pattern"
            )
        op = str(cond.get("operator") or "regex_match")
        if op not in OPERATORS:
            raise AizeeValidationError(
                f"hookify rule '{name}': operator must be one of {sorted(OPERATORS)}"
            )
        if op == "regex_match":
            try:
                re.compile(str(cond["pattern"]))
            except re.error as exc:
                raise AizeeValidationError(
                    f"hookify rule '{name}': bad condition regex: {exc}"
                ) from exc
        conditions.append(
            {
                "field": str(cond["field"]),
                "operator": op,
                "pattern": str(cond["pattern"]),
            }
        )
    if not pattern and not conditions:
        raise AizeeValidationError(
            f"hookify rule '{name}' needs a pattern or conditions"
        )
    return HookifyRule(
        name=name,
        event=event,
        action=action,
        message=text[match.end() :].strip(),
        pattern=pattern,
        conditions=tuple(conditions),
        enabled=bool(data.get("enabled", True)),
        source=source,
    )


def rule_dirs(root: Path, home: Path | None = None) -> list[Path]:
    """Directories scanned for hookify rules (project first, then user)."""
    base = home or Path.home()
    return [
        Path(root) / ".aizee" / "hookify",
        Path(root) / ".claude",  # ECC drop-in: hookify.*.local.md
        base / ".aizee" / "hookify",
    ]


def load_rules(
    root: Path, home: Path | None = None
) -> tuple[list[HookifyRule], list[str]]:
    """Load all hookify rules. Returns (rules, errors) — bad files never
    silently kill the rest; callers surface the errors."""
    rules: list[HookifyRule] = []
    errors: list[str] = []
    seen: set[str] = set()
    for d in rule_dirs(root, home):
        if not d.is_dir():
            continue
        patterns = ("hookify.*.local.md",) if d.name == ".claude" else ("*.md",)
        for pat in patterns:
            for f in sorted(d.glob(pat)):
                try:
                    rule = parse_rule(f.read_text(encoding="utf-8"), source=str(f))
                except AizeeValidationError as exc:
                    errors.append(exc.message)
                    continue
                if rule.name in seen:
                    errors.append(f"duplicate hookify rule name: {rule.name} ({f})")
                    continue
                seen.add(rule.name)
                rules.append(rule)
    return rules, errors


def _check(op: str, pattern: str, value: str) -> bool:
    if op == "regex_match":
        return bool(re.search(pattern, value))
    if op == "contains":
        return pattern in value
    if op == "equals":
        return pattern == value
    if op == "not_contains":
        return pattern not in value
    if op == "starts_with":
        return value.startswith(pattern)
    return value.endswith(pattern)


def evaluate(
    event: str, payload: dict[str, Any], rules: list[HookifyRule]
) -> list[HookifyVerdict]:
    """Match rules against one hook event payload.

    ``event`` is a hookify event name (``bash``/``file``/``prompt``/``stop``/
    ``tool``); a rule's ``pattern`` checks the event's primary field, and
    every listed condition must also match. ``all``-event rules evaluate
    their pattern against the primary field of the fired event (or every
    string field when the event is unknown).
    """
    verdicts: list[HookifyVerdict] = []
    primary = _PRIMARY_FIELD.get(event, "")
    for rule in rules:
        if not rule.enabled or (rule.event != event and rule.event != "all"):
            continue
        if rule.pattern:
            if primary:
                target = str(payload.get(primary, ""))
                hit = bool(target) and bool(re.search(rule.pattern, target))
            else:
                hit = any(
                    isinstance(v, str) and re.search(rule.pattern, v)
                    for v in payload.values()
                )
            if not hit:
                continue
        if all(
            _check(c["operator"], c["pattern"], str(payload.get(c["field"], "")))
            for c in rule.conditions
        ):
            verdicts.append(
                HookifyVerdict(
                    rule=rule.name,
                    action=rule.action,
                    message=rule.message,
                    event=event,
                )
            )
    return verdicts
