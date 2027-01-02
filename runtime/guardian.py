#!/usr/bin/env python3
"""Lightweight guardian policy SDK for aiZee.

Re-implements the core patterns from guardian-angel:
- ActionRequest with tool name and attributes.
- DecisionStatus: allow, deny, require_approval.
- YAML/JSON policies with first-match semantics.
- Predicate rules using key/op/value and all/any combinators.
- invoke/ainvoke decorators and ApprovalRequiredError.
"""

from __future__ import annotations

import functools
import inspect
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, ClassVar

import yaml

from runtime.policy import GuardrailRegistry, default_guardrail_registry
from runtime.safe_regex import safe_search as _bounded_regex_search
from runtime.schemas import AizeeError, ErrorSeverity, PolicyDeniedError
from runtime.strict_json import strict_json_loads

_logger = logging.getLogger(__name__)

# B7: ReDoS protection now lives in runtime.safe_regex: the regex package
# evaluates many catastrophic cases in near-linear time and enforces a hard
# C-level timeout on EVERY platform - the previous signal.alarm approach
# left Windows (aiZee's primary platform) completely unprotected.
_MAX_REGEX_INPUT_LEN = 10000  # Reject excessively long input strings.


def _safe_regex_search(pattern: str, text: str) -> bool:
    """Safely execute a regex search with cross-platform ReDoS protection.

    Kept as a thin wrapper for compatibility; the implementation delegates
    to ``runtime.safe_regex`` (compile cache, length caps, hard timeout).
    """
    return _bounded_regex_search(pattern, text, max_input_len=_MAX_REGEX_INPUT_LEN)


class DecisionStatus(str, Enum):
    """Possible policy decisions."""

    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"


class ApprovalRequiredError(AizeeError):
    """Raised when an action requires explicit approval."""

    def __init__(self, rule_name: str, message: str = "") -> None:
        self.rule_name = rule_name
        self.message = message
        super().__init__(
            "APPROVAL_REQUIRED",
            message or f"Action requires approval by rule {rule_name!r}",
            ErrorSeverity.MEDIUM,
            {"rule_name": rule_name},
        )


class KillSwitchError(AizeeError):
    """Raised when a kill-switch rule fires (from agent-trace).

    Kill-switch rules are hard stops that immediately halt the agent.
    Unlike regular policy rules, they cannot be overridden and always
    result in a DENY decision.
    """

    def __init__(self, rule_type: str, message: str, context: dict[str, Any] | None = None) -> None:
        self.rule_type = rule_type
        super().__init__(
            "KILL_SWITCH",
            f"Kill-switch triggered: {rule_type} - {message}",
            ErrorSeverity.CRITICAL,
            context or {"rule_type": rule_type},
        )


@dataclass
class KillSwitchRule:
    """A kill-switch rule that immediately stops the agent (from agent-trace).

    Supported rule types:
    - cost_ceiling: Stop when total cost exceeds a limit.
    - file_touched: Stop when a protected file pattern is touched.
    - tool_call_count: Stop when total tool calls exceed a limit.
    - time_limit: Stop when elapsed time exceeds a limit (seconds).
    """

    rule_type: str  # "cost_ceiling", "file_touched", "file_touched_count", "tool_call_count", "time_limit"
    limit: float = 0.0
    pattern: str = ""  # For file_touched: glob pattern (e.g., "protected/*")
    description: str = ""

    def evaluate(self, context: dict[str, Any]) -> tuple[bool, str]:
        """Evaluate the kill-switch rule against the context.

        Returns (triggered, reason). If triggered is True, the agent
        must stop immediately. Malformed context values fail open to
        False here (the gates themselves remain fail-closed).
        """
        try:
            if self.rule_type == "cost_ceiling":
                total_cost = float(context.get("total_cost", 0.0))
                if total_cost >= self.limit:
                    return True, f"Cost {total_cost:.2f} exceeded ceiling {self.limit:.2f}"
            elif self.rule_type == "file_touched":
                files_touched = context.get("files_touched", [])
                if isinstance(files_touched, list):
                    for f in files_touched:
                        if isinstance(f, str) and _glob_match(self.pattern, f):
                            return True, f"Protected file {f!r} touched (pattern {self.pattern!r})"
            elif self.rule_type == "file_touched_count":
                files_touched = context.get("files_touched", [])
                if isinstance(files_touched, list) and len(files_touched) >= int(self.limit):
                    return True, f"Files touched count {len(files_touched)} exceeded limit {int(self.limit)}"
            elif self.rule_type == "tool_call_count":
                call_count = int(context.get("tool_call_count", 0))
                if call_count >= int(self.limit):
                    return True, f"Tool call count {call_count} exceeded limit {int(self.limit)}"
            elif self.rule_type == "time_limit":
                elapsed = float(context.get("elapsed_seconds", 0.0))
                if elapsed >= self.limit:
                    return True, f"Elapsed {elapsed:.1f}s exceeded time limit {self.limit:.1f}s"
        except (TypeError, ValueError) as exc:
            _logger.warning("Kill-switch evaluation failed for %r: %s", self.rule_type, exc)
        return False, ""


def _pathnorm_equal(a: str, b: str) -> bool:
    """Lazy pathnorm.paths_equal wrapper (keeps guardian import cheap)."""
    from runtime.pathnorm import paths_equal

    return paths_equal(a, b)


def _pathnorm_match(pattern: str, path: str) -> bool:
    """Lazy pathnorm.path_match wrapper (keeps guardian import cheap)."""
    from runtime.pathnorm import path_match

    return path_match(pattern, path)


def _glob_match(pattern: str, path: str) -> bool:
    """Glob match with target-filesystem case semantics (P0 pathnorm fix).

    Replaces raw fnmatch: separators are canonicalized cross-platform and
    Windows-shaped paths match case-insensitively everywhere, closing the
    ``SRC\\secret`` bypass of a ``src/secret`` kill-switch pattern on NTFS.
    """
    return _pathnorm_match(pattern, path)


class GuardConfig:
    """Configuration for the guardian.

    NOTE: ``default_decision=ALLOW`` is intentional - the Guardian is one
    layer in a defense-in-depth pipeline (Probity -> Guardian -> Policy ->
    LoopDetector -> Budget -> Audit). The Policy gate (default=``ask``) is
    the primary enforcement layer. For a stricter posture, construct with
    ``default_decision=DecisionStatus.DENY`` in production deployments.
    """

    def __init__(
        self,
        default_decision: DecisionStatus = DecisionStatus.ALLOW,
        on_evaluation_error: DecisionStatus = DecisionStatus.DENY,
    ) -> None:
        self.default_decision = default_decision
        self.on_evaluation_error = on_evaluation_error


@dataclass
class ActionRequest:
    """A request to be authorized by the guardian."""

    tool: str
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass
class Decision:
    """Result of a policy evaluation."""

    status: DecisionStatus
    rule_name: str
    reason: str = ""


class _MissingSentinel:
    """Sentinel for a missing attribute (fail-closed: never equals anything)."""

    def __bool__(self) -> bool:
        return False

    def __repr__(self) -> str:
        return "_MISSING"


_MISSING = _MissingSentinel()


class _PredicateEvaluator:
    """Evaluate guardian-style predicate rules."""

    _ops: ClassVar[dict[str, Callable[[Any, Any], bool]]] = {
        "eq": lambda a, b: False if isinstance(a, _MissingSentinel) else a == b,
        "ne": lambda a, b: False if isinstance(a, _MissingSentinel) else a != b,
        "gt": lambda a, b: False if isinstance(a, _MissingSentinel) else a > b,
        "gte": lambda a, b: False if isinstance(a, _MissingSentinel) else a >= b,
        "lt": lambda a, b: False if isinstance(a, _MissingSentinel) else a < b,
        "lte": lambda a, b: False if isinstance(a, _MissingSentinel) else a <= b,
        "in": lambda a, b: False if isinstance(a, _MissingSentinel) else a in b,
        "nin": lambda a, b: False if isinstance(a, _MissingSentinel) else a not in b,
        "contains": lambda a, b: b in a if isinstance(a, (str, list, tuple)) else False,
        "regex": lambda a, b: _safe_regex_search(b, str(a)) if a is not None and not isinstance(a, _MissingSentinel) else False,
        # Path-aware ops (P0): filesystem comparison under target
        # case/separator semantics instead of raw string equality.
        "path_eq": lambda a, b: False if isinstance(a, _MissingSentinel) else _pathnorm_equal(str(a), str(b)),
        "path_glob": lambda a, b: False if isinstance(a, _MissingSentinel) else _pathnorm_match(str(b), str(a)),
    }

    def __init__(self, attributes: dict[str, Any]) -> None:
        self._attributes = attributes

    def _resolve(self, key: str) -> Any:
        parts = key.split(".")
        value: Any = self._attributes
        for part in parts:
            if isinstance(value, dict):
                if part not in value:
                    return _MISSING
                value = value.get(part)
            else:
                return _MISSING
        return value

    def evaluate_predicate(self, predicate: dict[str, Any]) -> bool:
        key = predicate.get("key")
        op = predicate.get("op", "eq")
        expected = predicate.get("value")
        if key is None:
            return False
        actual = self._resolve(str(key))
        fn = self._ops.get(op)
        if fn is None:
            raise ValueError(f"Unsupported operator: {op!r}")
        return fn(actual, expected)

    def evaluate_all(self, predicates: list[dict[str, Any]]) -> bool:
        return all(self.evaluate_predicate(p) for p in predicates)

    def evaluate_any(self, predicates: list[dict[str, Any]]) -> bool:
        return any(self.evaluate_predicate(p) for p in predicates)


class Guardian:
    """Policy engine for agent tool execution.

    Supports permission dependencies (inspired by Monica's BaseService):
    each permission can declare required prerequisite permissions. If a
    rule grants a permission that has dependencies, all dependencies must
    also be granted (or present in the context) for the rule to match.
    """

    # Permission dependencies: permission -> list of required prerequisites.
    # Empty by default - projects declare their own domain-specific
    # dependencies via guardian.yaml or the permission_dependencies param.
    DEFAULT_PERMISSION_DEPENDENCIES: ClassVar[dict[str, list[str]]] = {}

    EVALUATION_ERROR_REASON: ClassVar[str] = "evaluation error"
    NO_MATCHING_RULE_REASON: ClassVar[str] = "no matching rule"
    DEFAULT_RULE_NAME: ClassVar[str] = "default"

    def __init__(
        self,
        rules: list[dict[str, Any]],
        config: GuardConfig | None = None,
        permission_dependencies: dict[str, list[str]] | None = None,
        guardrail_registry: GuardrailRegistry | None = None,
        kill_switch_rules: list[KillSwitchRule] | None = None,
    ) -> None:
        self.rules = rules
        self.config = config or GuardConfig()
        self.permission_dependencies = permission_dependencies or dict(
            self.DEFAULT_PERMISSION_DEPENDENCIES
        )
        # Guardrail tripwire layer (additional to the predicate rule engine).
        # Defaults to the module-level registry populated by @input_guardrail
        # / @output_guardrail decorators. Pass a custom registry for isolation
        # in tests or for per-agent guardrail sets.
        self.guardrail_registry = guardrail_registry or default_guardrail_registry
        # Kill-switch rules (from agent-trace): hard stops that cannot be overridden.
        self.kill_switch_rules = kill_switch_rules or []
        # Settings-sourced kill-switch rules (dashboard override layer).
        # Kept separate from the canonical YAML rules so a settings reset
        # never mutates the canonical set; both are evaluated in authorize().
        self.settings_kill_switch_rules: list[KillSwitchRule] = []
        # Rule names disabled via the settings override layer
        # (``guardian.rules`` section: ``{rule_name: {"enabled": false}}``).
        self.disabled_rule_names: set[str] = set()

    @classmethod
    def from_yaml(cls, path: str | Path, config: GuardConfig | None = None) -> Guardian:
        try:
            data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            raise ValueError(f"Guardian YAML unreadable: {path}: {exc}") from exc
        rules = data.get("rules", [])
        if not isinstance(rules, list):
            raise ValueError(f"Guardian YAML {path}: 'rules' must be a list")
        return cls(rules, config)

    @classmethod
    def from_json(cls, path: str | Path, config: GuardConfig | None = None) -> Guardian:
        try:
            data = strict_json_loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"Guardian JSON unreadable: {path}: {exc}") from exc
        rules = data.get("rules", []) if isinstance(data, dict) else []
        if not isinstance(rules, list):
            raise ValueError(f"Guardian JSON {path}: 'rules' must be a list")
        return cls(rules, config)

    def _match_rule(self, request: ActionRequest) -> Decision | None:
        evaluator = _PredicateEvaluator(request.attributes)
        for rule in self.rules:
            name = rule.get("name", "unnamed")
            if name in self.disabled_rule_names:
                continue
            tool = rule.get("tool")
            if tool is not None:
                # Alias-aware matching (GATE-02 / B1 fix): normalize both the
                # rule's tool and the request's tool so "Bash"/"Shell"/"command"/
                # "run"/"cmd" all match a rule keyed on "Bash". Without this an
                # action labelled "exec"/"command" silently bypassed guardian.
                from runtime.probity import normalize_action_type

                if normalize_action_type(tool) != normalize_action_type(request.tool):
                    continue

            matched = False
            try:
                if "all" in rule:
                    matched = evaluator.evaluate_all(rule["all"])
                elif "any" in rule:
                    matched = evaluator.evaluate_any(rule["any"])
                elif "predicate" in rule:
                    matched = evaluator.evaluate_predicate(rule["predicate"])
                else:
                    matched = True
                if matched:
                    decision = rule.get("decision", self.config.default_decision.value)
                    # DecisionStatus() can raise ValueError on an invalid
                    # string - keep it inside the try so on_evaluation_error
                    # applies instead of propagating out of _match_rule.
                    return Decision(DecisionStatus(decision), name, rule.get("description", ""))
            except Exception as exc:
                _logger.warning("rule evaluation failed for rule %r: %s", name, exc, exc_info=True)
                if self.config.on_evaluation_error == DecisionStatus.DENY:
                    return Decision(DecisionStatus.DENY, name, self.EVALUATION_ERROR_REASON)
                if self.config.on_evaluation_error == DecisionStatus.REQUIRE_APPROVAL:
                    return Decision(DecisionStatus.REQUIRE_APPROVAL, name, self.EVALUATION_ERROR_REASON)
                continue

        return None

    def authorize(self, request: ActionRequest) -> Decision:
        # Kill-switch rules (from agent-trace): evaluated first, always DENY.
        # These are hard stops that cannot be overridden by any other rule.
        # Canonical YAML rules and settings-sourced rules are both enforced.
        for ks_rule in [*self.kill_switch_rules, *self.settings_kill_switch_rules]:
            triggered, reason = ks_rule.evaluate(request.attributes)
            if triggered:
                return Decision(
                    DecisionStatus.DENY,
                    f"kill_switch:{ks_rule.rule_type}",
                    reason,
                )

        # Guardrail tripwire layer (input phase): runs before the predicate
        # rule engine. Any tripwire_triggered=True blocks the action.
        guardrail_context: dict[str, Any] = {"tool": request.tool, **request.attributes}
        gr_result = self.guardrail_registry.run_guardrails("input", guardrail_context)
        if gr_result.tripwire_triggered:
            gr_name = str(gr_result.output_info.get("guardrail", "input_guardrail"))
            reason = str(gr_result.output_info.get("reason", "guardrail tripwire triggered"))
            return Decision(DecisionStatus.DENY, f"guardrail:{gr_name}", reason)

        decision = self._match_rule(request)
        if decision is not None:
            # If ALLOW decision and request carries permissions, validate deps.
            if (
                decision.status == DecisionStatus.ALLOW
                and self.permission_dependencies
                and isinstance(request.attributes.get("permissions"), list)
            ):
                is_valid, missing = self.validate_permission_dependencies(
                    request.attributes["permissions"],
                    request.attributes,
                )
                if not is_valid:
                    return Decision(
                        DecisionStatus.DENY,
                        "permission_dependencies",
                        f"Missing dependencies: {', '.join(missing)}",
                    )
            return decision
        return Decision(self.config.default_decision, self.DEFAULT_RULE_NAME, self.NO_MATCHING_RULE_REASON)

    def validate_permission_dependencies(
        self, permissions: list[str], context: dict[str, Any] | None = None
    ) -> tuple[bool, list[str]]:
        """Check that all permission dependencies are satisfied.

        Inspired by Monica's BaseService::validateRules(): each permission
        may declare prerequisite permissions. All prerequisites must be
        present in the ``permissions`` list (or satisfied by ``context``)
        for the permission to be valid.

        Args:
            permissions: List of permission names to validate.
            context: Optional runtime context for additional checks.

        Returns:
            Tuple of (is_valid, missing_dependencies). ``is_valid`` is True
            if all dependencies are satisfied. ``missing_dependencies``
            contains the names of unsatisfied prerequisites.
        """
        perm_set = set(permissions)
        ctx = context or {}
        missing: list[str] = []

        for perm in permissions:
            deps = self.permission_dependencies.get(perm, [])
            for dep in deps:
                if dep not in perm_set and not ctx.get(dep, False):
                    missing.append(f"{perm} requires {dep}")

        return (len(missing) == 0, missing)

    def check(self, request: ActionRequest) -> None:
        decision = self.authorize(request)
        if decision.status == DecisionStatus.DENY:
            raise PolicyDeniedError(f"Policy denied by rule {decision.rule_name!r}")
        if decision.status == DecisionStatus.REQUIRE_APPROVAL:
            raise ApprovalRequiredError(decision.rule_name, decision.reason)

    def check_output_guardrails(self, context: dict[str, Any]) -> Decision:
        """Run output-phase guardrails after action execution.

        Returns a DENY decision if any output guardrail tripwire triggers,
        otherwise an ALLOW decision. This is the post-execution counterpart
        to the input guardrails run inside ``authorize``.
        """
        gr_result = self.guardrail_registry.run_guardrails("output", context)
        if gr_result.tripwire_triggered:
            gr_name = str(gr_result.output_info.get("guardrail", "output_guardrail"))
            reason = str(gr_result.output_info.get("reason", "guardrail tripwire triggered"))
            return Decision(DecisionStatus.DENY, f"guardrail:{gr_name}", reason)
        return Decision(DecisionStatus.ALLOW, "output_guardrails", "no tripwire")


def invoke(guardian: Guardian, tool: str | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator to enforce guardian policy on a function."""

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        requested_tool = tool or fn.__name__

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            attributes = kwargs.copy()
            if args:
                signature = inspect.signature(fn)
                for i, param in enumerate(signature.parameters):
                    if i < len(args):
                        attributes[param] = args[i]
            request = ActionRequest(tool=requested_tool, attributes=attributes)
            guardian.check(request)
            return fn(*args, **kwargs)

        @functools.wraps(fn)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            attributes = kwargs.copy()
            if args:
                signature = inspect.signature(fn)
                for i, param in enumerate(signature.parameters):
                    if i < len(args):
                        attributes[param] = args[i]
            request = ActionRequest(tool=requested_tool, attributes=attributes)
            guardian.check(request)
            return await fn(*args, **kwargs)

        if inspect.iscoroutinefunction(fn):
            return async_wrapper
        return wrapper

    return decorator


def ainvoke(guardian: Guardian, tool: str | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Async alias for invoke."""
    return invoke(guardian, tool)
