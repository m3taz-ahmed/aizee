#!/usr/bin/env python3
"""Token/cost budget governance for aiZee."""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import logging
import os
import tempfile
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Literal

Period = Literal["session", "hourly", "daily", "weekly", "monthly"]
ExceedAction = Literal["warn", "fallback", "block"]

ALLOWED_PERIODS: set[Period] = {"session", "hourly", "daily", "weekly", "monthly"}
ALLOWED_EXCEED: set[ExceedAction] = {"warn", "fallback", "block"}

ALERT_THRESHOLD: float = 0.8  # 80% utilization triggers ALERT
WINDOW_PERIODS: set[str] = {"hourly", "daily", "weekly", "monthly"}

_logger = logging.getLogger(__name__)


class BudgetAction(str, Enum):
    """Action to take when a budget window threshold is crossed."""

    ALERT = "alert"   # Log + webhook + continue
    REJECT = "reject"  # Block + raise BudgetExceededError
    WARN = "warn"     # Log warning + continue


class BudgetTargetScope(str, Enum):
    """Scope at which a budget window applies."""

    SESSION = "session"
    AGENT = "agent"
    GLOBAL = "global"


@dataclass
class BudgetWindow:
    """Time-scoped budget tracking window with cumulative spend."""

    window_id: str
    scope: BudgetTargetScope
    scope_id: str  # session ID, agent ID, or "global"
    period: str  # "hourly", "daily", "weekly", "monthly"
    start_time: float
    end_time: float
    spend: float = 0.0  # cumulative spend in this window
    limit: float = 0.0  # budget limit for this window
    action: BudgetAction = BudgetAction.WARN
    is_active: bool = True

    @property
    def remaining(self) -> float:
        return max(0.0, self.limit - self.spend)

    @property
    def utilization(self) -> float:
        if self.limit <= 0:
            return 0.0
        return self.spend / self.limit

    @property
    def is_exceeded(self) -> bool:
        return self.spend >= self.limit and self.limit > 0


def _period_seconds(period: str) -> float:
    """Return the duration in seconds for a window period.

    Unknown periods (including "session", which has no fixed wall-clock
    length) raise instead of silently returning a daily window - a wrong
    window length silently under/over-enforces budgets.
    """
    if period == "hourly":
        return 3600.0
    if period == "daily":
        return 86400.0
    if period == "weekly":
        return 604800.0
    if period == "monthly":
        return 2592000.0  # 30 days
    raise ValueError(f"Unknown budget period {period!r}: expected hourly/daily/weekly/monthly")


class BudgetWindowManager:
    """Manages time-scoped budget windows with ALERT/REJECT enforcement.

    Tracks cumulative spend per window and enforces budget limits via
    pre-action checks (``check_budget_limit``) and post-action cost
    recording (``on_complete``). Windows can be backfilled from the audit
    log on restart and policies are lazily refreshed when stale.
    """

    def __init__(self) -> None:
        self._windows: dict[str, BudgetWindow] = {}
        self._alert_callbacks: list[Callable[[BudgetWindow], None]] = []
        self._last_policy_refresh: float = time.time()
        self._lock = threading.RLock()

    def register_window(self, window: BudgetWindow) -> None:
        """Register a budget window for tracking."""
        with self._lock:
            self._windows[window.window_id] = window

    def _matching_windows(
        self, scope: BudgetTargetScope, scope_id: str
    ) -> list[BudgetWindow]:
        """Return active windows matching the given scope and scope_id."""
        now = time.time()
        result: list[BudgetWindow] = []
        for w in self._windows.values():
            if not w.is_active:
                continue
            if w.scope != scope:
                continue
            if w.scope_id != scope_id:
                continue
            # Expire windows whose end_time has passed
            if w.end_time <= now:
                w.is_active = False
                continue
            result.append(w)
        return result

    def check_budget_limit(
        self, scope: BudgetTargetScope, scope_id: str, amount: float
    ) -> BudgetAction:
        """Pre-action check: returns the action to take for a projected spend.

        - Returns ``REJECT`` if any matching window would be exceeded and its
          action is ``REJECT``.
        - Returns ``ALERT`` if any matching window is at/above the alert
          threshold (80% by default) or already exceeded with action ``ALERT``.
        - Returns ``WARN`` otherwise.
        """
        with self._lock:
            windows = self._matching_windows(scope, scope_id)
            if not windows:
                return BudgetAction.WARN

            action = BudgetAction.WARN
            for w in windows:
                projected = w.spend + amount
                projected_util = projected / w.limit if w.limit > 0 else 0.0
                if projected >= w.limit and w.limit > 0:
                    if w.action == BudgetAction.REJECT:
                        return BudgetAction.REJECT
                    if w.action == BudgetAction.ALERT:
                        action = BudgetAction.ALERT
                elif (
                    projected_util >= ALERT_THRESHOLD
                    and w.limit > 0
                    and w.action in (BudgetAction.ALERT, BudgetAction.REJECT)
                ):
                    action = BudgetAction.ALERT
            return action

    def check_escalation(
        self,
        scope: BudgetTargetScope,
        scope_id: str,
        is_root: bool = True,
    ) -> Any | None:
        """Check if budget utilization has crossed an escalation stage.

        Uses :mod:`runtime.budget_escalation` to compute multi-stage
        escalation directives. Returns an ``EscalationDirective`` if a
        band has been crossed, or ``None`` if utilization is below the
        first band.
        """
        from runtime.budget_escalation import compute_escalation

        with self._lock:
            windows = self._matching_windows(scope, scope_id)
            if not windows:
                return None
            # Use the window with the highest utilization
            best_window = max(
                windows,
                key=lambda w: w.utilization if w.limit > 0 else 0.0,
            )
            if best_window.limit <= 0:
                return None
            return compute_escalation(
                spend=best_window.spend,
                limit=best_window.limit,
                is_root=is_root,
            )

    def should_stop_subagent(
        self,
        scope: BudgetTargetScope,
        scope_id: str,
    ) -> bool:
        """Check if a subagent should be force-stopped (reserve reached).

        Uses :mod:`runtime.budget_escalation` to check the subagent
        reserve fraction.
        """
        from runtime.budget_escalation import should_stop_subagent as _check

        with self._lock:
            windows = self._matching_windows(scope, scope_id)
            if not windows:
                return False
            best_window = max(
                windows,
                key=lambda w: w.utilization if w.limit > 0 else 0.0,
            )
            if best_window.limit <= 0:
                return False
            return _check(
                spend=best_window.spend,
                limit=best_window.limit,
            )

    def on_complete(
        self, scope: BudgetTargetScope, scope_id: str, actual_cost: float
    ) -> None:
        """Post-action callback: records actual cost from execution.

        Fires alert callbacks for any window that newly crosses a threshold
        or becomes exceeded after recording the cost.
        """
        with self._lock:
            windows = self._matching_windows(scope, scope_id)
            for w in windows:
                was_exceeded = w.is_exceeded
                prev_util = w.utilization
                w.spend += actual_cost
                now_exceeded = w.is_exceeded
                curr_util = w.utilization
                # Fire alert if newly exceeded or crossed the alert threshold
                crossed_threshold = (
                    prev_util < ALERT_THRESHOLD <= curr_util
                    or (not was_exceeded and now_exceeded)
                )
                if crossed_threshold:
                    self._fire_alerts(w)
            self._last_policy_refresh = time.time()

    def _fire_alerts(self, window: BudgetWindow) -> None:
        """Invoke registered alert callbacks for a window."""
        for cb in self._alert_callbacks:
            try:
                cb(window)
            except Exception:
                _logger.exception("Alert callback failed for window %s", window.window_id)

    def backfill_from_audit(self, audit_entries: list[dict[str, Any]]) -> None:
        """Reconstruct windows from audit log on restart.

        Each audit entry is expected to contain ``scope``, ``scope_id``,
        ``cost``, and ``timestamp`` keys. Windows are matched by scope +
        scope_id + period, and spend is accumulated for entries falling
        within the window's time range.
        """
        with self._lock:
            for entry in audit_entries:
                if not isinstance(entry, dict):
                    continue
                scope_str = entry.get("scope")
                scope_id = entry.get("scope_id", "")
                try:
                    cost = float(entry.get("cost", 0.0))
                    ts = float(entry.get("timestamp", 0.0))
                except (TypeError, ValueError):
                    continue
                if not scope_str:
                    continue
                try:
                    scope = BudgetTargetScope(scope_str)
                except ValueError:
                    continue
                for w in self._windows.values():
                    if w.scope != scope or w.scope_id != scope_id:
                        continue
                    if w.start_time <= ts <= w.end_time:
                        w.spend += cost

    def register_alert_callback(self, cb: Callable[[BudgetWindow], None]) -> None:
        """Register a callback invoked when a window crosses a threshold."""
        with self._lock:
            self._alert_callbacks.append(cb)

    def get_active_windows(self) -> list[BudgetWindow]:
        """Return all currently active windows (not expired)."""
        with self._lock:
            now = time.time()
            active: list[BudgetWindow] = []
            for w in self._windows.values():
                if w.is_active and w.end_time > now:
                    active.append(w)
            return active

    def maybe_refresh_policies(self, stale_threshold: float = 300.0) -> bool:
        """Track whether the policy-refresh interval has elapsed.

        This is currently a *staleness tracker* only - it does NOT reload any
        policies yet (no policy source is wired into ``BudgetWindowManager``).
        It returns ``True`` when the stale threshold has elapsed so callers
        can perform their own reload, and updates the last-refresh timestamp.
        Returns ``False`` when still fresh.

        Future: wire an actual policy reload callback here.
        """
        with self._lock:
            now = time.time()
            if now - self._last_policy_refresh >= stale_threshold:
                self._last_policy_refresh = now
                return True
            return False


def make_window(
    scope: BudgetTargetScope,
    scope_id: str,
    period: str = "daily",
    limit: float = 0.0,
    action: BudgetAction = BudgetAction.WARN,
    window_id: str | None = None,
) -> BudgetWindow:
    """Helper to construct a ``BudgetWindow`` with computed time bounds."""
    now = time.time()
    duration = _period_seconds(period)
    return BudgetWindow(
        window_id=window_id or str(uuid.uuid4()),
        scope=scope,
        scope_id=scope_id,
        period=period,
        start_time=now,
        end_time=now + duration,
        spend=0.0,
        limit=limit,
        action=action,
        is_active=True,
    )


@dataclass
class Budget:
    max_tokens: int | None = None
    max_cost_usd: float | None = None
    max_calls: int | None = None
    period: Period = "session"
    on_exceed: ExceedAction = "block"
    fallback_model: str | None = None
    rollout_max_tokens: int | None = None
    rollout_reminder_threshold: float | None = None
    token_weight_input: float = 1.0
    token_weight_output: float = 1.0
    finalization_reserve: float = 0.0  # Fraction of budget reserved for final response

    def __post_init__(self) -> None:
        if self.period not in ALLOWED_PERIODS:
            self.period = "session"
        if self.on_exceed not in ALLOWED_EXCEED:
            self.on_exceed = "block"
        if self.finalization_reserve < 0 or self.finalization_reserve > 0.5:
            self.finalization_reserve = 0.0

    @property
    def effective_max_tokens(self) -> int | None:
        """Max tokens minus the finalization reserve."""
        if self.max_tokens is None:
            return None
        return int(self.max_tokens * (1.0 - self.finalization_reserve))

    @property
    def effective_max_cost(self) -> float | None:
        """Max cost minus the finalization reserve."""
        if self.max_cost_usd is None:
            return None
        return self.max_cost_usd * (1.0 - self.finalization_reserve)


class BudgetManager:
    """Tracks spend and enforces budgets across scopes."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.state_file = root / "state" / "budget.json"
        self.budgets: dict[str, Budget] = {}
        self.usage: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._dirty = False
        self.state_quarantined = False
        self.window_manager: BudgetWindowManager | None = None
        self._load()
        # Wire a default BudgetWindowManager so time-scoped windows are
        # tracked and enforced. Previously this was left as None, making
        # the entire BudgetWindowManager class dead code.
        self.window_manager = BudgetWindowManager()

    def _default_budgets(self) -> dict[str, Budget]:
        return {
            "global": Budget(max_tokens=1_000_000, max_cost_usd=50.0, period="daily"),
            "session": Budget(max_tokens=100_000, max_cost_usd=5.0),
        }

    def _load(self) -> None:
        if not self.state_file.exists():
            self.budgets = self._default_budgets()
            self._dirty = True
            return
        from runtime.crypto import decrypt_file

        try:
            data = json.loads(decrypt_file(self.state_file))
        except (ValueError, json.JSONDecodeError) as exc:
            # Corrupted or undecryptable state (e.g. encryption key rotated).
            # Quarantine the bad file and fall back to defaults so the OS
            # stays usable instead of crashing every CLI command. H4: this
            # resets budget limits to defaults, so it must be loud — error
            # level plus a flag surfaced via kernel.status().
            import logging

            quarantine = self.state_file.with_suffix(".json.corrupt.bak")
            with contextlib.suppress(OSError):
                self.state_file.replace(quarantine)
            self.state_quarantined = True
            logging.getLogger(__name__).error(
                "SECURITY: budget.json unreadable (%s); quarantined to %s and "
                "budget limits reset to defaults. Likely encryption-key drift "
                "- check AIOS_ENCRYPTION_KEY and <root>/state/.encryption_key.",
                exc, quarantine,
            )
            self.budgets = self._default_budgets()
            self._dirty = True
            return
        self.usage = data.get("usage", {})
        for k, v in data.get("budgets", {}).items():
            self.budgets[k] = Budget(**v)

    def save(self) -> None:
        with self._lock:
            if not self._dirty:
                return
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(
                {"budgets": {k: asdict(v) for k, v in self.budgets.items()}, "usage": self.usage},
                indent=2,
            )
            from runtime.crypto import encrypt_bytes

            encrypted = encrypt_bytes(payload.encode("utf-8"))
            tmp_fd, tmp_path = tempfile.mkstemp(dir=self.state_file.parent, suffix=".json.tmp")
            try:
                with os.fdopen(tmp_fd, "wb") as f:
                    f.write(encrypted)
                os.replace(tmp_path, self.state_file)
                self._dirty = False
            except Exception as exc:
                _logger.debug("budget state save failed: %s", exc, exc_info=True)
                with contextlib.suppress(OSError):
                    os.remove(tmp_path)
                raise

    def set_budget(self, scope: str, budget: Budget) -> None:
        with self._lock:
            self.budgets[scope] = budget
            self._dirty = True

    def _period_key(
        self, scope: str, budget: Budget, now: datetime, session_id: str | None = None
    ) -> str:
        if budget.period == "session" and session_id is not None:
            return session_id
        if budget.period == "session":
            return self.usage.get(scope, {}).get("session_id") or uuid.uuid4().hex
        if budget.period == "hourly":
            return now.strftime("%Y-%m-%d-%H")
        if budget.period == "daily":
            return now.strftime("%Y-%m-%d")
        if budget.period == "weekly":
            return now.strftime("%Y-W%W")
        if budget.period == "monthly":
            return now.strftime("%Y-%m")
        return "session"

    def _reset_if_needed(
        self, scope: str, budget: Budget, session_id: str | None = None
    ) -> None:
        now = datetime.now(timezone.utc)
        current_pid = os.getpid()
        u = self.usage.setdefault(scope, {"tokens": 0, "cost": 0, "calls": 0})
        current_key = self._period_key(scope, budget, now, session_id)

        if budget.period == "session":
            stored_pid = u.get("process_id")
            stored_sid = u.get("session_id")
            if stored_pid != current_pid or stored_sid != current_key:
                u.update(
                    {
                        "tokens": 0,
                        "cost": 0,
                        "calls": 0,
                        "session_id": current_key,
                        "process_id": current_pid,
                        "period_key": current_key,
                    }
                )
                self._dirty = True
            else:
                u.setdefault("period_key", current_key)
        else:
            if u.get("period_key") != current_key:
                u.update(
                    {
                        "tokens": 0,
                        "cost": 0,
                        "calls": 0,
                        "period_key": current_key,
                        "session_id": session_id or "",
                        "process_id": current_pid,
                    }
                )
                self._dirty = True

    def _weighted_tokens(
        self,
        budget: Budget,
        tokens: int,
        token_weight: float | None,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> int:
        if input_tokens is not None and output_tokens is not None:
            return int(input_tokens * budget.token_weight_input + output_tokens * budget.token_weight_output)
        if token_weight is not None:
            return int(tokens * token_weight)
        return tokens

    def _rollout_reminder(
        self,
        usage_tokens: int,
        projected_tokens: int,
        max_tokens: int | None,
        threshold: float | None,
    ) -> str | None:
        if max_tokens is None or threshold is None:
            return None
        threshold_tokens = threshold * max_tokens
        if usage_tokens < threshold_tokens <= projected_tokens:
            return f"Rollout token usage at {threshold:.0%} of {max_tokens}"
        return None

    def check_rollout(
        self,
        rollout_id: str,
        tokens: int = 0,
        cost: float = 0.0,
        dry_run: bool = False,
        budget: Budget | None = None,
    ) -> dict[str, Any]:
        """Track usage per rollout and enforce rollout_max_tokens."""
        with self._lock:
            key = f"rollout:{rollout_id}"
            u = self.usage.setdefault(key, {"tokens": 0, "cost": 0, "calls": 0})
            projected_tokens = u["tokens"] + tokens
            projected_cost = u["cost"] + cost
            max_tokens = budget.rollout_max_tokens if budget else None
            threshold = budget.rollout_reminder_threshold if budget else None

            if max_tokens is not None and projected_tokens >= max_tokens:
                return {
                    "ok": False,
                    "reason": "Rollout budget exceeded: tokens",
                    "action": "block",
                    "rollout_id": rollout_id,
                    "reminder": None,
                }

            reminder = self._rollout_reminder(u["tokens"], projected_tokens, max_tokens, threshold)
            if not dry_run:
                u.update({"tokens": projected_tokens, "cost": projected_cost, "calls": u["calls"] + 1})
                self._dirty = True

            return {
                "ok": True,
                "reason": None,
                "action": "allow",
                "rollout_id": rollout_id,
                "reminder": reminder,
            }

    def check(
        self,
        scope: str,
        tokens: int = 0,
        cost: float = 0.0,
        calls: int = 0,
        dry_run: bool = False,
        rollout_id: str | None = None,
        pr_id: str | None = None,
        token_weight: float | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        """Return {'ok': bool, 'reason': str | None, 'action': str}."""
        with self._lock:
            budget = self.budgets.get(scope)
            if not budget:
                return {"ok": True, "reason": None, "action": "allow"}

            self._reset_if_needed(scope, budget, session_id)

            # Refresh window policies if stale (no-op when fresh).
            if self.window_manager is not None:
                self.window_manager.maybe_refresh_policies()

            u = self.usage[scope]
            effective_tokens = self._weighted_tokens(budget, tokens, token_weight, input_tokens, output_tokens)
            projected = {
                "tokens": u["tokens"] + effective_tokens,
                "cost": u["cost"] + cost,
                "calls": u["calls"] + calls,
            }

            exceeded = []
            if budget.effective_max_tokens is not None and projected["tokens"] >= budget.effective_max_tokens:
                exceeded.append("tokens")
            if budget.effective_max_cost is not None and projected["cost"] >= budget.effective_max_cost:
                exceeded.append("cost")
            if budget.max_calls is not None and projected["calls"] >= budget.max_calls:
                exceeded.append("calls")

            # --- BudgetWindow integration (optional, backward-compatible) ---
            window_action: BudgetAction | None = None
            if self.window_manager is not None and self.window_manager.get_active_windows():
                w_scope = BudgetTargetScope.SESSION if scope == "session" else (
                    BudgetTargetScope.GLOBAL if scope == "global" else BudgetTargetScope.AGENT
                )
                w_action = self.window_manager.check_budget_limit(w_scope, scope, cost)
                if w_action == BudgetAction.REJECT:
                    return {
                        "ok": False,
                        "reason": "Budget window exceeded (REJECT)",
                        "action": "block",
                    }
                if w_action == BudgetAction.ALERT:
                    window_action = BudgetAction.ALERT

            if exceeded:
                if budget.on_exceed == "warn":
                    if not dry_run:
                        u.update(projected)
                        self._dirty = True
                    return {"ok": True, "reason": f"Budget exceeded: {exceeded}", "action": "warn"}
                if budget.on_exceed == "fallback" and budget.fallback_model:
                    if not dry_run:
                        u.update(projected)
                        self._dirty = True
                    return {
                        "ok": True,
                        "reason": f"Budget exceeded: {exceeded}",
                        "action": "fallback",
                        "fallback_model": budget.fallback_model,
                    }
                return {"ok": False, "reason": f"Budget exceeded: {exceeded}", "action": "block"}

            pr_result: dict[str, Any] | None = None
            if pr_id:
                pr_result = self.check_pr(pr_id, effective_tokens, cost, calls, dry_run)
                if not pr_result["ok"]:
                    return {
                        "ok": False,
                        "reason": pr_result["reason"],
                        "action": pr_result["action"],
                        "pr": pr_result,
                    }

            rollout_result: dict[str, Any] | None = None
            if rollout_id:
                rollout_result = self.check_rollout(rollout_id, effective_tokens, cost, dry_run, budget)
                if not rollout_result["ok"]:
                    return {
                        "ok": False,
                        "reason": rollout_result["reason"],
                        "action": "block",
                        "rollout": rollout_result,
                        "reminder": None,
                    }

            if not dry_run:
                u.update(projected)
                self._dirty = True
                if self.window_manager is not None and self.window_manager.get_active_windows():
                    w_scope = BudgetTargetScope.SESSION if scope == "session" else (
                        BudgetTargetScope.GLOBAL if scope == "global" else BudgetTargetScope.AGENT
                    )
                    self.window_manager.on_complete(w_scope, scope, cost)

            result: dict[str, Any] = {"ok": True, "reason": None, "action": "allow"}
            if window_action == BudgetAction.ALERT:
                result["action"] = "alert"
                result["reason"] = "Budget window approaching limit"
            if rollout_id and rollout_result is not None:
                result["rollout"] = rollout_result
                result["reminder"] = rollout_result["reminder"]
            if pr_result is not None:
                result["pr"] = pr_result
            return result

    def record_usage(
        self,
        scope: str,
        tokens: int = 0,
        cost: float = 0.0,
        calls: int = 0,
        session_id: str | None = None,
    ) -> None:
        """Pure accounting write: add actual usage with no enforcement.

        Post-hoc settlement path — a completed call's real metered cost must
        land in the ledger even when the budget is already exceeded (where
        ``check()`` would correctly refuse to project further spend). Never
        raises for unknown scopes: an unconfigured scope has no budget to
        account against and records nothing.
        """
        with self._lock:
            budget = self.budgets.get(scope)
            if not budget:
                return
            self._reset_if_needed(scope, budget, session_id)
            u = self.usage[scope]
            u.update({
                "tokens": u["tokens"] + max(0, tokens),
                "cost": u["cost"] + max(0.0, cost),
                "calls": u["calls"] + max(0, calls),
            })
            self._dirty = True

    def check_pr(
        self,
        pr_id: str,
        tokens: int = 0,
        cost: float = 0.0,
        calls: int = 0,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Enforce a cumulative per-PR spend limit (agent-governance rule 25).

        A ``Budget`` stored at scope ``"pr"`` acts as the template; usage is
        accumulated under ``usage["pr:<pr_id>"]`` and keyed by the PR id, so
        spend persists across sessions/processes for the lifetime of the PR.
        """
        with self._lock:
            budget = self.budgets.get("pr")
            if not budget:
                return {"ok": True, "reason": None, "action": "allow", "pr_id": pr_id}
            key = f"pr:{pr_id}"
            u = self.usage.setdefault(
                key,
                {"tokens": 0, "cost": 0, "calls": 0, "period_key": pr_id, "process_id": os.getpid()},
            )
            projected = {"tokens": u["tokens"] + tokens, "cost": u["cost"] + cost, "calls": u["calls"] + calls}
            exceeded = []
            if budget.max_tokens is not None and projected["tokens"] >= budget.max_tokens:
                exceeded.append("tokens")
            if budget.max_cost_usd is not None and projected["cost"] >= budget.max_cost_usd:
                exceeded.append("cost")
            if budget.max_calls is not None and projected["calls"] >= budget.max_calls:
                exceeded.append("calls")
            if exceeded:
                if budget.on_exceed in {"warn", "fallback"}:
                    if not dry_run:
                        u.update(projected)
                        self._dirty = True
                    return {
                        "ok": True,
                        "reason": f"PR budget exceeded: {exceeded}",
                        "action": budget.on_exceed,
                        "pr_id": pr_id,
                        "exceeded": exceeded,
                    }
                return {
                    "ok": False,
                    "reason": f"PR budget exceeded: {exceeded}",
                    "action": "block",
                    "pr_id": pr_id,
                    "exceeded": exceeded,
                }
            if not dry_run:
                u.update(projected)
                self._dirty = True
            return {"ok": True, "reason": None, "action": "allow", "pr_id": pr_id}

    def would_exceed(
        self,
        scope: str,
        estimated_cost: float = 0.0,
        estimated_tokens: int = 0,
        session_id: str | None = None,
    ) -> bool:
        """Check if adding estimated cost/tokens would exceed the budget.

        Accounts for the finalization reserve: the hard limit fires at
        ``effective_max_*`` (i.e., ``max * (1 - reserve)``), leaving the
        reserved fraction free for the agent's final response/summary.

        This enables graceful degradation - agents can check before
        starting a costly operation and return partial results instead
        of being cut off mid-task.
        """
        with self._lock:
            budget = self.budgets.get(scope)
            if not budget:
                return False
            self._reset_if_needed(scope, budget, session_id)
            u = self.usage[scope]
            eff_tokens = budget.effective_max_tokens
            eff_cost = budget.effective_max_cost
            if eff_tokens is not None and (u["tokens"] + estimated_tokens) >= eff_tokens:
                return True
            return bool(eff_cost is not None and (u["cost"] + estimated_cost) >= eff_cost)


# ---------------------------------------------------------------------------
# Spend ledger (MONEY-01): quote -> single-use approve -> charge -> report.
# Adopted from open-edit's queue-ledger: an identical request is never bought
# twice; approval authorizes exactly one charge; delivery reports the spend.
# ---------------------------------------------------------------------------


@dataclass
class SpendQuote:
    """A priced call awaiting/remembering single-use approval."""

    key: str          # dedupe key — identical requests share one quote
    provider: str     # who bills it (fal, veed, elevenlabs, ...)
    estimate: float   # quoted cost in `currency`
    currency: str = "USD"
    account: str = ""  # which account/workspace bills it
    approved: bool = False
    consumed: bool = False  # approval spent — never reusable
    actual: float | None = None  # recorded charge once consumed
    created_at: str = ""


_GENESIS_HASH = "0" * 64


def _chain_hash(record: dict[str, Any]) -> str:
    """HMAC-SHA-256 of the canonical record (excludes ``hash``) — keyed like
    the audit log so spend-ledger tampering is detectable (OBS-04 parity)."""
    from runtime.audit import _get_audit_key  # lazy: avoids an import cycle

    canonical = json.dumps(
        {k: v for k, v in record.items() if k != "hash"},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hmac.new(_get_audit_key(), canonical.encode("utf-8"), hashlib.sha256).hexdigest()


class SpendLedger:
    """JSONL ledger enforcing the money gate.

    - ``quote()`` registers an estimate; an identical unconsumed key returns
      the existing quote (identical request is never bought twice).
    - ``approve()`` marks a quote approved exactly once.
    - ``charge()`` consumes the approval once and records actual spend —
      unapproved or already-consumed keys raise ``PolicyDeniedError``.
    - ``report()`` totals charged spend per provider for delivery.
    """

    def __init__(self, root: Path | str) -> None:
        self._path = Path(root) / "spend_ledger.jsonl"
        self._lock = threading.Lock()
        self._corrupt = 0    # torn-tail lines skipped on the last read
        self._repaired = 0   # torn-tail bytes truncated by _append repairs
        self._tail_hash = _GENESIS_HASH  # last record's hash — chain head

    def _records(self) -> list[dict[str, Any]]:
        """Replay the JSONL ledger. A truncated final line is an incomplete
        append (never durable) and is skipped; a malformed non-final line is
        real corruption and fails closed — money records are never masked."""
        from runtime.schemas import StorageError  # lazy: schemas imports budget

        if not self._path.exists():
            return []
        raw = self._path.read_text(encoding="utf-8")
        lines = raw.splitlines()
        records: list[dict[str, Any]] = []
        self._corrupt = 0
        for i, line in enumerate(lines):
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                if i == len(lines) - 1 and not raw.endswith("\n"):
                    self._corrupt += 1
                    _logger.warning(
                        "spend ledger: ignoring torn tail line %d (incomplete append)",
                        i + 1,
                    )
                    continue
                raise StorageError(
                    f"spend ledger corrupt at line {i + 1} — manual repair required",
                    context={"path": str(self._path), "line": i + 1},
                ) from exc
        # HMAC chain: every committed record links to its predecessor.
        # A missing/mismatched hash = tampering — fail closed like corruption.
        prev = _GENESIS_HASH
        for i, rec in enumerate(records):
            rec_hash = rec.get("hash")
            if (
                not isinstance(rec_hash, str)
                or rec.get("prev_hash") != prev
                or _chain_hash(rec) != rec_hash
            ):
                raise StorageError(
                    f"spend ledger hash chain broken at record {i + 1} — "
                    "manual repair required",
                    context={"path": str(self._path), "record": i + 1},
                )
            prev = rec_hash
        self._tail_hash = prev
        return records

    def _append(self, record: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # Repair a torn tail before appending: bytes after the last newline
        # were never a committed record — truncate them so records stay
        # one-per-line instead of merging with the fragment.
        if self._path.exists():
            raw = self._path.read_bytes()
            if raw and not raw.endswith(b"\n"):
                nl = raw.rfind(b"\n")
                self._path.write_bytes(raw[: nl + 1] if nl >= 0 else b"")
                self._repaired += 1
                _logger.warning("spend ledger: truncated torn tail before append")
        record["prev_hash"] = self._tail_hash
        record["hash"] = _chain_hash(record)
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())  # narrow the torn-tail window to the write itself
        self._tail_hash = record["hash"]

    def _latest(self) -> dict[str, SpendQuote]:
        latest: dict[str, SpendQuote] = {}
        for rec in self._records():
            latest[rec["key"]] = SpendQuote(**{k: v for k, v in rec.items() if k in SpendQuote.__dataclass_fields__})
        return latest

    def get(self, key: str) -> SpendQuote | None:
        """Latest quote state for a key, or None when unknown."""
        return self._latest().get(key)

    def quote(
        self,
        provider: str,
        estimate: float,
        key: str = "",
        account: str = "",
        currency: str = "USD",
    ) -> SpendQuote:
        """Register a priced call. Identical open keys dedupe to one quote.

        When no explicit key is given the key defaults to a content hash of
        (provider, estimate, account, currency) — same request re-quoted
        returns the same open quote instead of minting duplicates."""
        if not key:
            digest = hashlib.sha256(
                f"{provider}|{estimate}|{account}|{currency}".encode()
            ).hexdigest()
            key = f"q{digest[:12]}"
        with self._lock:
            existing = self._latest().get(key)
            if existing is not None and not existing.consumed:
                return existing
            q = SpendQuote(
                key=key,
                provider=provider,
                estimate=float(estimate),
                currency=currency,
                account=account,
                created_at=datetime.now(timezone.utc).isoformat(),
            )
            self._append({"event": "quote", **asdict(q)})
            return q

    def approve(self, key: str) -> SpendQuote:
        """Single-use approval of one quote — does not generalize."""
        from runtime.schemas import PolicyDeniedError  # lazy: schemas imports budget

        with self._lock:
            q = self._latest().get(key)
            if q is None:
                raise PolicyDeniedError(
                    f"no spend quote for key {key!r}",
                    context={"code": "SPEND_QUOTE_MISSING", "key": key},
                )
            if q.consumed:
                raise PolicyDeniedError(
                    f"quote {key!r} already consumed",
                    context={"code": "SPEND_CONSUMED", "key": key},
                )
            q.approved = True
            self._append({"event": "approve", **asdict(q)})
            return q

    def charge(self, key: str, actual: float | None = None) -> float:
        """Consume the approval once, record actual spend, return amount."""
        from runtime.schemas import PolicyDeniedError  # lazy: schemas imports budget

        with self._lock:
            q = self._latest().get(key)
            if q is None:
                raise PolicyDeniedError(
                    f"no spend quote for key {key!r}",
                    context={"code": "SPEND_QUOTE_MISSING", "key": key},
                )
            if not q.approved:
                raise PolicyDeniedError(
                    f"quote {key!r} not approved — state quote+get approval first (MONEY-01)",
                    context={"code": "SPEND_UNAPPROVED", "key": key},
                )
            if q.consumed:
                raise PolicyDeniedError(
                    f"approval {key!r} already spent — single-use, quote again",
                    context={"code": "SPEND_CONSUMED", "key": key},
                )
            q.consumed = True
            q.actual = q.estimate if actual is None else float(actual)
            self._append({"event": "charge", **asdict(q)})
            return q.actual

    def report(self) -> dict[str, Any]:
        """Delivery spend report: charged totals per provider/account."""
        by_provider: dict[str, dict[str, Any]] = {}
        total = 0.0
        for q in self._latest().values():
            if not q.consumed or q.actual is None:
                continue
            entry = by_provider.setdefault(
                q.provider, {"charged": 0.0, "calls": 0, "accounts": set()}
            )
            entry["charged"] += q.actual
            entry["calls"] += 1
            if q.account:
                entry["accounts"].add(q.account)
            total += q.actual
        return {
            "total": total,
            # corrupt = unreadable lines skipped on read; repaired = torn
            # tails truncated before an append (bytes were never committed).
            "corrupt_lines": self._corrupt + self._repaired,
            # Reaching report() means _records() verified the HMAC chain.
            "chain_verified": True,
            "providers": {
                p: {**e, "accounts": sorted(e["accounts"])}
                for p, e in sorted(by_provider.items())
            },
        }
