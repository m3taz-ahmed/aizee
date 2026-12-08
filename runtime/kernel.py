#!/usr/bin/env python3
"""aiZee runtime kernel - facade delegating to manager submodules."""

from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

import config

from .approval_cache import ApprovalCache
from .audit import AuditLogger
from .budget import BudgetManager
from .enums import Decision
from .governance import GovernanceHooks
from .loop_detector import LoopDetector
from .managers import AgentManager, ChatManager, PolicyManager, WorkflowManager
from .mcp_firewall import McpFirewall
from .metrics import CollectorRegistry, Counter, Gauge
from .middleware import (
    ActionContext,
    Middleware,
    MiddlewarePipeline,
    MiddlewareResult,
)
from .persona import PersonaDetector, inject_persona_context
from .policy import READ_ACTIONS
from .preloop import FeedbackLoop
from .probity import GuardrailViolationError
from .settings import SettingsManager, apply_settings_to_kernel, get_settings_manager
from .skill_resolver import SkillResolver
from .sovereign import AgentCapabilities
from .task_contract import TaskContractManager
from .tech_stack import detect_stack
from .telemetry import TelemetryCollector
from .tracing import ConsoleSpanExporter, TracerProvider, with_span
from .trusted_folders import TrustedFolders

if TYPE_CHECKING:
    from memory.store import MemoryStore

    from .chat import ChatSession
    from .guardian import Guardian
    from .orchestrator import AgentPool
    from .plugin import PluginManager
    from .policy import PolicyEngine
    from .probity import Guardrails
    from .saga import SagaOrchestrator
    from .workflow import WorkflowRunner

_logger = logging.getLogger(__name__)


class ActionSchema(BaseModel):
    """Validated action envelope for Kernel.act().

    The `type`, `tokens`, and `cost` fields are strictly typed. Extra fields
    are intentionally allowed because action parameters are dynamic - e.g.
    `command` for bash, `file_path` for write, `content` for edit. These
    extra fields are forwarded to the policy engine's YAML rule conditions
    via ``**action_data``. Forbidding extras would require a schema per
    action type, which is incompatible with user-defined YAML policies.
    """

    model_config = ConfigDict(extra="allow")

    type: str = Field(..., min_length=1)
    tokens: int = Field(default=0, ge=0)
    cost: float = Field(default=0.0, ge=0.0)


# --- Module-level kernel helpers ---

# Services that are constructed on the kernel and reported by status(), but
# have no production call site (gate, CLI, MCP tool, manager, dashboard).
# Single source of truth for status() and `aizee doctor` wiring checks
# (AUDIT_REPORT H1/H5). Remove a name here when it gains a real caller.
CONSTRUCTED_ONLY_SERVICES: tuple[str, ...] = (
    "cross_tool_taint",
    "budget_advanced", "approval_sla", "agent_sli",
    "circuit_breaker", "durable_executor", "llm_attestor",
    "blast_radius",
    "model_router", "fairness_detector", "laravel_policy_linter",
    "filament_access_auditor", "db_migration_safety",
    "ui_a11y_checker", "blade_template_linter",
)

# Orphan runtime modules: exported and tested, but never invoked from any
# production path (AUDIT_REPORT H2). Reported by `aizee doctor` so the file
# checks below are no longer mistaken for health signals.
# Empty since v6.3: the 22 true orphans were deleted, `budget_escalation`
# and `service_catalog` turned out to have real callers (budget.py,
# agent_discovery.py), and `supply_chain_guard`/`mcp_auditor` gained
# production call sites (security scan / `aizee security mcp` / lint_python).
ORPHAN_MODULES: tuple[str, ...] = ()


def _security_strict() -> bool:
    """Return True when security-stack load failures must be fatal.

    ``AIZEE_SECURITY_STRICT=1`` switches the init guards below from
    fail-open (warn and continue with the control disabled) to fail-closed
    (raise during kernel construction). Governance planes that cannot
    tolerate a silently degraded injection detector should set it.
    """
    import os

    return os.environ.get("AIZEE_SECURITY_STRICT", "0") == "1"


def _init_core_services(kernel: Kernel) -> None:
    """Initialize core runtime services (budget, telemetry, audit, etc.)."""
    kernel.budget = BudgetManager(kernel.project_root)
    kernel.telemetry = kernel._build_telemetry_collector()
    kernel.audit_signer = kernel._build_audit_signer()
    kernel.audit = AuditLogger(kernel.project_root, signer=kernel.audit_signer)
    kernel.approval_cache = ApprovalCache()
    kernel.preloop = FeedbackLoop()
    kernel.capabilities = AgentCapabilities()
    kernel.metrics = kernel._build_metrics()
    kernel.tracer = kernel._build_tracer()
    kernel.governance = GovernanceHooks(kernel.audit, kernel.telemetry)
    kernel.mcp_firewall = kernel._build_mcp_firewall()
    kernel.agent_gateway = kernel._build_agent_gateway()
    from runtime.hook_lifecycle import HookRegistry

    kernel.hook_registry = HookRegistry()
    kernel.loop_detector = LoopDetector(window=20, threshold=5)
    # -- Modernization v5.13/v5.14 governance services --
    # These are LAZY: Kernel.__getattr__ builds them via _build_<name>() on
    # first access instead of paying construction cost on every Kernel().
    # Under AIZEE_SECURITY_STRICT they are force-built below (fail-closed
    # boot semantics: a broken service must fail at startup, not mid-gate).
    # User-facing settings (dashboard override layer). Process-wide cached so
    # the dashboard, McpClient, and PluginManager share one source of truth.
    kernel.settings_manager = get_settings_manager(kernel.root)
    # Task contract: decompose/verify/review enforcement for multi-step work.
    # Constructor is filesystem-light (paths only); state lives in .task/.
    kernel.task_contract = TaskContractManager(kernel.project_root)
    # Skill lifecycle: probation/graduation/capacity over managed skills.
    from runtime.skill_lifecycle import SkillLifecycleManager

    kernel.skill_lifecycle = SkillLifecycleManager(kernel.root)
    # Ensure taint guardrail is registered (import triggers auto-registration).
    # A broken import silently disables taint tracking - log a warning so the
    # operator knows defenses are degraded instead of running blind.
    try:
        import runtime.taint as _taint  # noqa: F401
        from runtime.taint import get_default_tracker

        kernel.taint_tracker = get_default_tracker()  # type: ignore[attr-defined]
    except Exception as exc:
        kernel.disabled_defenses.append("taint_tracker")
        _logger.warning("Taint tracker module failed to load - taint tracking disabled: %s", exc)
        if _security_strict():
            raise
    # Ensure the prompt-injection input guardrail is registered (import
    # triggers auto-registration into the default GuardrailRegistry).
    try:
        import runtime.guardrails.prompt_injection  # noqa: F401
    except Exception as exc:
        kernel.disabled_defenses.append("prompt_injection_guardrail")
        _logger.warning(
            "Prompt-injection guardrail module failed to load - input guardrail disabled: %s",
            exc,
        )
        if _security_strict():
            raise

    # Initialize the comprehensive injection defense stack:
    # - InjectionDetector: 13-technique deterministic scanner
    # - DefensiveInjector: active counter-injection (redirect/quarantine)
    # - ToolOutputSanitizer: indirect-injection defense for tool outputs
    # - BaselineRegistry: behavioral anomaly detection for agents
    try:
        from runtime.agent_baseline import BaselineRegistry
        from runtime.defensive_injection import DefensiveInjector
        from runtime.injection_detector import InjectionDetector
        from runtime.tool_output_sanitizer import ToolOutputSanitizer

        kernel.injection_detector = InjectionDetector()  # type: ignore[attr-defined]
        kernel.defensive_injector = DefensiveInjector()  # type: ignore[attr-defined]
        kernel.tool_output_sanitizer = ToolOutputSanitizer(  # type: ignore[attr-defined]
            detector=kernel.injection_detector,
            injector=kernel.defensive_injector,
        )
        kernel.baseline_registry = BaselineRegistry()  # type: ignore[attr-defined]
    except Exception as exc:
        kernel.disabled_defenses.append("injection_stack")
        _logger.warning(
            "Injection defense stack failed to load - injection detection disabled: %s",
            exc,
        )
        if _security_strict():
            raise

    # Initialize the design tooling stack:
    # - DesignSlopVerifier: AI-slop detection for HTML/UI output
    # - DesignLibrary: brand design systems (seeds + imported DESIGN.md files)
    try:

        from runtime.design_db import DesignDB
        from runtime.design_library import DesignLibrary
        from runtime.design_slop_verifier import DesignSlopVerifier

        kernel.design_slop_verifier = DesignSlopVerifier()  # type: ignore[attr-defined]
        kernel.design_library = DesignLibrary(  # type: ignore[attr-defined]
            library_dir=kernel.root / "design-library",
        )
        kernel.design_db = DesignDB(  # type: ignore[attr-defined]
            data_dir=kernel.root / "design-db",
        )
    except Exception as exc:
        kernel.disabled_defenses.append("design_stack")
        _logger.warning("Design tooling stack failed to load - design checks disabled: %s", exc)
        if _security_strict():
            raise

    # Freelance + marketing module attrs (kernel.attribution_model etc.) are
    # lazy too — resolved through __getattr__ on first access.

    if _security_strict():
        # Fail-closed boot: construct every lazy governance service now so a
        # broken service fails at startup, not mid-session.
        for _lazy_name in Kernel._LAZY_SERVICE_NAMES:
            getattr(kernel, _lazy_name)


def _init_managers(kernel: Kernel) -> None:
    """Initialize manager submodules (policy, workflow, agent, chat)."""
    kernel.policy_mgr = PolicyManager(
        kernel.root, kernel.project_root, kernel.audit, kernel.budget,
        kernel.approval_cache, kernel.preloop,
        kernel._actions_total, kernel._guardian_denials_total, kernel._probity_violations_total,
    )
    kernel.workflow_mgr = WorkflowManager(
        kernel.project_root, kernel.root, kernel.persona, kernel._sagas_total,
    )
    kernel.agent_mgr = AgentManager(kernel.root, kernel.persona)
    # LocalResponder reads live kernel state lazily via the bound method.
    from runtime.local_responder import LocalResponder

    kernel.chat_mgr = ChatManager(
        kernel.project_root, responder=LocalResponder(context_provider=kernel.status),
    )


def _init_compat_attributes(kernel: Kernel) -> None:
    """Set backward-compatible direct attributes (settable for tests)."""
    kernel.policy = kernel.policy_mgr.policy
    kernel.guardian = kernel.policy_mgr.guardian
    kernel.probity = kernel.policy_mgr.probity
    kernel.workflows = kernel.workflow_mgr.workflows
    kernel.saga = kernel.workflow_mgr.saga
    kernel.pool = kernel.agent_mgr.pool
    kernel.chat = kernel.chat_mgr.default_session


def _auto_persona(kernel: Kernel, kwargs: dict[str, Any]) -> None:
    """Inject personas and skills into kwargs if missing and text is present."""
    inject_persona_context(
        kernel.persona, kwargs, text_keys=("message", "content", "query", "request"),
    )


def _run_probity_gate(
    kernel: Kernel, action_type: str, action_data: dict[str, Any],
) -> dict[str, Any] | None:
    """Check probity gate; return denial dict on violation, None on pass."""
    try:
        kernel.policy_mgr.check_probity(action_type, action_data, kernel.probity)
    except GuardrailViolationError as exc:
        kernel._probity_violations_total.labels(rule=exc.rule_name).inc()
        kernel.audit.log("probity.deny", {"action": action_type, "rule": exc.rule_name, "detail": str(exc)})
        kernel._actions_total.labels(action=action_type, decision=Decision.DENY.value).inc()
        return {
            "ok": False,
            "decision": Decision.DENY.value,
            "reason": f"probity_violation: {exc.rule_name}",
            "gate": "probity",
            "detail": str(exc),
        }
    return None


def _run_guardian_gate(
    kernel: Kernel, action_type: str, action_data: dict[str, Any],
) -> dict[str, Any] | None:
    """Check guardian gate; return denial dict on guard, None on pass."""
    guard = kernel.policy_mgr.check_guardian(action_type, action_data, kernel.guardian)
    if guard:
        return guard
    return None


_PROMPT_FIELD_KEYS = ("message", "prompt", "query", "request", "task")


def _run_agent_gateway_gate(
    kernel: Kernel, action_type: str, action_data: dict[str, Any],
) -> dict[str, Any] | None:
    """Run the agent gateway PRE_LLM phase on act() input (UEP).

    Only prompt-carrying fields (message/prompt/query/request/task) are
    scanned - file contents and commands stay with Probity/Guardian, which
    carry the correct deny/ask semantics for local actions. A REDACT
    verdict cannot be applied to structured kwargs, so it is logged and
    treated as a warning (allow) - secrets in prompts still BLOCK.
    """
    from runtime.agent_gateway import GuardrailContext, Verdict

    prompt = "\n".join(
        str(action_data[k]) for k in _PROMPT_FIELD_KEYS if action_data.get(k)
    )
    if not prompt:
        return None
    ctx = GuardrailContext(
        prompt=prompt,
        tool_name=action_type,
        tool_payload=action_data,
    )
    try:
        verdict, results = kernel.agent_gateway.check_request(ctx)
    except Exception as exc:
        # Fail-closed: a broken gateway must not silently allow prompts.
        kernel.audit.log("agent_gateway.error", {"action": action_type, "error": str(exc)})
        return {
            "ok": False,
            "decision": Decision.DENY.value,
            "reason": f"agent_gateway error: {exc}",
            "gate": "agent_gateway",
        }
    if verdict is Verdict.BLOCK:
        blocking = next((r for r in results if r.verdict is Verdict.BLOCK), None)
        rule = blocking.guardrail_name if blocking else "agent_gateway"
        reason = blocking.reason if blocking else "blocked"
        kernel._actions_total.labels(action=action_type, decision=Decision.DENY.value).inc()
        kernel.audit.log(
            "agent_gateway.deny",
            {"action": action_type, "rule": rule, "reason": reason},
        )
        return {
            "ok": False,
            "decision": Decision.DENY.value,
            "reason": f"agent_gateway: {reason}",
            "gate": "agent_gateway",
            "rule": rule,
        }
    if verdict is Verdict.REDACT:
        kernel.audit.log(
            "agent_gateway.redact",
            {"action": action_type, "results": [r.to_dict() for r in results]},
        )
    return None


def _run_policy_gate(
    kernel: Kernel,
    action_type: str,
    action_data: dict[str, Any],
    kwargs: dict[str, Any],
    decision: dict[str, Any],
    dry_run: bool,
) -> dict[str, Any] | None:
    """Check policy gate; return denial/ask dict or None to continue."""
    if decision["decision"] == Decision.DENY.value:
        kernel._actions_total.labels(action=action_type, decision=Decision.DENY.value).inc()
        return kernel.policy_mgr.handle_policy_denied(action_data, kwargs, decision, dry_run, kernel.telemetry)
    if decision["decision"] == Decision.ASK.value and not kernel.policy_mgr.resolve_approval(action_data, dry_run):
        kernel._actions_total.labels(action=action_type, decision=Decision.ASK.value).inc()
        return kernel.policy_mgr.handle_policy_ask(action_data, kwargs, decision, dry_run, kernel.telemetry)
    if decision["decision"] == Decision.MODIFY.value:
        # APL modify verdict: rewrite payload fields via the rule's `set`
        # map, then continue. The rewrite is audited with the key list so
        # a modified action can be reconstructed from the ledger.
        mods = decision.get("modifications") or {}
        action_data.update(mods)
        kwargs.update(mods)
        kernel.audit.log(
            "policy.modify",
            {"action": action_type, "rule": decision.get("rule"), "keys": sorted(mods)},
        )
        kernel._actions_total.labels(action=action_type, decision=Decision.MODIFY.value).inc()
        return None
    if decision["decision"] == Decision.OBSERVE.value:
        # APL observe verdict: log-only monitoring - allow + audit.
        kernel.audit.log(
            "policy.observe",
            {"action": action_type, "rule": decision.get("rule")},
        )
        return None
    return None


def _run_paid_gate(
    kernel: Kernel, action_type: str, action_data: dict[str, Any],
) -> dict[str, Any] | None:
    """MONEY-01: paid action types must carry an approved, unconsumed quote.

    The gate *authorizes* — it never charges. Charging stays with
    ``aizee budget charge`` at the spend moment, so ``aizee check`` can
    validate a paid call without consuming its single-use approval.
    """
    from runtime.policy import _is_paid_action

    if not _is_paid_action(action_type):
        return None
    from runtime.budget import SpendLedger

    key = str(action_data.get("quote_key") or "")
    quote = SpendLedger(kernel.root / "state").get(key) if key else None
    if quote is None or quote.consumed or not quote.approved:
        reason = (
            "missing quote_key — run `aizee budget quote --provider X --estimate Y --key K` first"
            if not key
            else "no spend quote for this key — quote before calling"
            if quote is None
            else "quote already spent — approvals are single-use, quote again"
            if quote.consumed
            else "quote not approved — run `aizee budget approve --key K`"
        )
        kernel.audit.log(
            "paid.denied",
            {"action": action_type, "quote_key": key, "reason": reason},
        )
        kernel._actions_total.labels(action=action_type, decision="deny").inc()
        return {
            "ok": False,
            "error": f"Paid action denied: {reason} (MONEY-01)",
            "decision": {"rule": "money-gate", "reason": reason},
        }
    kernel.audit.log(
        "paid.authorized",
        {
            "action": action_type,
            "quote_key": key,
            "provider": quote.provider,
            "estimate": quote.estimate,
        },
    )
    return None


def _run_loop_detection(
    kernel: Kernel, action_type: str, action_data: dict[str, Any], dry_run: bool,
) -> dict[str, Any] | None:
    """Check loop detection; return denial dict on loop hit, None otherwise."""
    skip_loop = dry_run or kernel.policy_mgr.approval_cache.is_approved(action_data)
    loop_hit = None if skip_loop else kernel.loop_detector.check_and_record(action_type, action_data)
    if loop_hit is not None:
        kernel._actions_total.labels(action=action_type, decision=Decision.DENY.value).inc()
        kernel.audit.log(
            "loop.deny",
            {
                "action": action_type,
                "repeat_count": loop_hit.repeat_count,
                "window": loop_hit.window,
                "detection": loop_hit.detection,
            },
        )
        return {
            "ok": False,
            "decision": Decision.DENY.value,
            "reason": f"loop detected: {loop_hit.tool} repeated {loop_hit.repeat_count}x in window {loop_hit.window}",
            "loop": True,
            "repeat_count": loop_hit.repeat_count,
        }
    return None


def _run_verification(
    kernel: Kernel,
    verify: str | None,
    action_type: str,
    action_data: dict[str, Any],
    dry_run: bool,
) -> dict[str, Any] | None:
    """Optional verification-depth gate (off/final/checkpoints/strict).

    Layers plan-diff and supply-chain checks on top of the mandatory gates;
    never removes them. Returns a denial dict on violation, None otherwise.
    """
    if verify is None:
        return None
    from runtime.verification import resolve_verify, run_verification

    level = resolve_verify(verify)
    if level.value in ("off", "final") or dry_run:
        return None
    violation = run_verification(level, action_type, action_data, kernel.project_root)
    if violation is None:
        return None
    kernel._actions_total.labels(action=action_type, decision=Decision.DENY.value).inc()
    kernel.audit.log(
        "verify.deny",
        {"action": action_type, "verify": level.value, "violation": violation["violation"]},
    )
    return {
        "ok": False,
        "decision": Decision.DENY.value,
        "reason": violation["error"]["message"],
        "verify": level.value,
        "violation": violation["violation"],
        "violations": violation["violations"],
    }


def _finalize_action(
    kernel: Kernel,
    action_type: str,
    action_data: dict[str, Any],
    kwargs: dict[str, Any],
    decision: dict[str, Any],
    dry_run: bool,
    session_id: str | None,
) -> dict[str, Any]:
    """Run budget check and finalize the action."""
    budget_result = kernel.budget.check(
        "session",
        action_data.get("tokens", 0),
        action_data.get("cost", 0.0),
        dry_run=dry_run,
        **kernel.policy_mgr.build_budget_kwargs(action_data, session_id=session_id),
    )
    result = kernel.policy_mgr.finalize_action(action_data, kwargs, decision, budget_result, dry_run, kernel.telemetry)
    # Count the outcome only after the budget gate has actually been evaluated
    # so a budget block is recorded as DENY, not ALLOW (B5).
    if result.get("ok"):
        kernel._actions_total.labels(action=action_type, decision=Decision.ALLOW.value).inc()
    else:
        kernel._actions_total.labels(action=action_type, decision=Decision.DENY.value).inc()
    kernel.policy_mgr.record_preloop(action_type, result, decision)
    return result


def _act_via_middleware(
    kernel: Kernel,
    action_type: str,
    dry_run: bool,
    kwargs: dict[str, Any],
    session_id: str | None,
    fresh_context: bool = False,
    verify: str | None = None,
) -> dict[str, Any]:
    """Execute action through the flat middleware array (Pattern 4).

    The direct path is wrapped as the terminal handler. Middlewares can
    observe, transform, or short-circuit before reaching the handler.
    """
    context = ActionContext(
        action_type=action_type,
        data=dict(kwargs),
        dry_run=dry_run,
        session_id=session_id,
    )

    def handler(ctx: ActionContext) -> MiddlewareResult[dict[str, Any]]:
        result = kernel._act_direct(
            ctx.action_type, ctx.dry_run, ctx.data, ctx.session_id, fresh_context=fresh_context,
            verify=verify,
        )
        return MiddlewareResult(ok=bool(result.get("ok", False)), data=result, error=result.get("error"))

    mw_result = kernel._middleware_pipeline.execute(context, handler)
    if mw_result.ok:
        return mw_result.data if mw_result.data is not None else {"ok": True}
    # Preserve the full denial payload from _act_direct() (reason, gate, decision, detail).
    if mw_result.data is not None and isinstance(mw_result.data, dict):
        return mw_result.data
    err_msg = str(mw_result.error) if mw_result.error else "middleware error"
    return {"ok": False, "error": err_msg}


def _publish_action_event(kernel: Kernel, action_type: str, result: dict[str, Any], dry_run: bool) -> None:
    """Emit an ActionEvent on the bus; observability must never break act()."""
    try:
        from runtime.event_bus import ActionEvent

        kernel.event_bus.publish(
            ActionEvent(
                action=action_type,
                decision=str(result.get("decision") or ("ok" if result.get("ok", True) else "denied")),
                dry_run=dry_run,
            )
        )
    except Exception as exc:  # fail-soft: event loss must not break the action
        _logger.debug("action event publish failed", exc_info=exc)


class Kernel:
    """Central runtime for aiZee.

    Acts as a facade delegating to PolicyManager, WorkflowManager,
    AgentManager, and ChatManager. Each manager owns a single
    responsibility cluster.
    """

    budget: BudgetManager
    telemetry: TelemetryCollector
    audit: AuditLogger
    approval_cache: ApprovalCache
    preloop: FeedbackLoop
    capabilities: AgentCapabilities
    metrics: CollectorRegistry
    tracer: TracerProvider
    governance: GovernanceHooks
    mcp_firewall: McpFirewall
    agent_gateway: Any
    hook_registry: Any
    loop_detector: LoopDetector
    settings_manager: SettingsManager
    # Modernization v5.13: advanced governance services
    mcp_auditor: Any
    mcp_manifest_lock: Any
    cross_tool_taint: Any
    budget_advanced: Any
    approval_sla: Any
    audit_signer: Any
    agent_sli: Any
    circuit_breaker: Any
    durable_executor: Any
    llm_attestor: Any
    blast_radius: Any
    hallucination_detector: Any
    stale_api_detector: Any
    policy_linter: Any
    supply_chain_guard: Any
    model_router: Any
    fairness_detector: Any
    # v5.14 Laravel/Filament/UI governance
    laravel_policy_linter: Any
    filament_access_auditor: Any
    db_migration_safety: Any
    ui_a11y_checker: Any
    blade_template_linter: Any
    task_contract: TaskContractManager
    skill_lifecycle: Any
    # Lazily constructed governance services: built by _build_<name>() on
    # first attribute access (Kernel.__getattr__), not during __init__.
    # AIZEE_SECURITY_STRICT force-builds them in _init_core_services so
    # strict mode keeps its fail-closed boot semantics.
    _LAZY_SERVICE_NAMES: ClassVar[frozenset[str]] = frozenset({
        "mcp_auditor", "mcp_manifest_lock", "cross_tool_taint",
        "budget_advanced", "approval_sla", "agent_sli", "circuit_breaker",
        "durable_executor", "llm_attestor", "blast_radius",
        "hallucination_detector", "stale_api_detector", "policy_linter",
        "supply_chain_guard",
        "model_router", "fairness_detector", "laravel_policy_linter",
        "filament_access_auditor", "db_migration_safety",
        "ui_a11y_checker", "blade_template_linter",
        "project_config", "event_bus",
    })
    # Freelance/marketing helper modules exposed as kernel.<module> attrs —
    # imported on first access, not eagerly at init.
    _LAZY_MODULE_ATTRS: ClassVar[frozenset[str]] = frozenset({
        "attribution_model", "billing_ledger", "crm_manager", "drip_engine",
        "experiment_tracker", "feature_flags", "funnel_tracker",
        "lead_scorer", "marketing_compliance", "pipeline_analytics",
        "post_queue", "pricing_calculator",
    })
    attribution_model: Any
    billing_ledger: Any
    crm_manager: Any
    drip_engine: Any
    experiment_tracker: Any
    feature_flags: Any
    funnel_tracker: Any
    lead_scorer: Any
    marketing_compliance: Any
    pipeline_analytics: Any
    post_queue: Any
    pricing_calculator: Any
    policy_mgr: PolicyManager
    workflow_mgr: WorkflowManager
    agent_mgr: AgentManager
    chat_mgr: ChatManager
    policy: PolicyEngine
    guardian: Guardian
    probity: Guardrails
    workflows: WorkflowRunner
    saga: SagaOrchestrator
    pool: AgentPool
    chat: ChatSession
    disabled_defenses: list[str]

    def __init__(
        self,
        root: Path | None = None,
        project_root: Path | None = None,
        persona_detector: PersonaDetector | None = None,
        skill_resolver: SkillResolver | None = None,
    ) -> None:
        self.root = root or config.discover_root()
        self.project_root = project_root or root or config.discover_project_root()
        # Names of defense stacks that fail to load during init (H3):
        # surfaced by status() and `aizee doctor` so degraded mode is
        # visible, not just log noise.
        self.disabled_defenses = []
        # Trust-folder gating (FreeHand): project-level .ai/skills only load
        # when enforcement is on AND the project root is trusted. Permissive
        # by default (enforce:false) — no behavior change until opted in.
        self.trusted_folders = TrustedFolders(
            self.root / "state" / "trusted-folders.json", os_root=self.root
        )
        self.skill_resolver = skill_resolver or SkillResolver(
            self.root, self.project_root, trust_store=self.trusted_folders
        )
        self.persona = persona_detector or PersonaDetector(skill_resolver=self.skill_resolver)
        _init_core_services(self)
        _init_managers(self)
        _init_compat_attributes(self)
        # Apply dashboard settings as overrides on top of canonical config
        # (budget.json, guardian.yaml, etc.). Must run after managers +
        # compat attributes so kernel.guardian/policy/etc. are set.
        apply_settings_to_kernel(self)
        # Plugin manager - lazily initialized to avoid loading plugins on kernel creation
        self._plugins: PluginManager | None = None
        # Optional memory store wired via KernelBuilder.with_memory() - not created by default.
        # Annotation is safe under `from __future__ import annotations` + TYPE_CHECKING import.
        self._memory: MemoryStore | None = None
        # Pattern 4: Flat middleware array (tRPC-style callRecursive)
        self._middleware_pipeline = MiddlewarePipeline()

    @property
    def plugins(self) -> PluginManager:
        """Lazily initialize the PluginManager on first access."""
        if self._plugins is None:
            from .plugin import PluginManager

            self._plugins = PluginManager(self, self.root)
        return self._plugins

    def __getattr__(self, name: str) -> Any:
        """Build lazy services / import lazy module attrs on first access.

        Fires only for attributes absent from ``__dict__``; resolved values
        are cached there so subsequent access is direct. Unknown names get
        the standard AttributeError (hasattr()/getattr() semantics kept).
        NOTE: __getattr__ returning Any means mypy cannot flag misspelled
        undeclared attributes — declared attrs above stay fully checked.
        """
        if name in Kernel._LAZY_SERVICE_NAMES:
            builder = getattr(self, f"_build_{name}", None)
            if builder is None:
                raise AttributeError(f"no builder for lazy service {name!r}")
            value = builder()
        elif name in Kernel._LAZY_MODULE_ATTRS:
            import importlib

            try:
                value = importlib.import_module(f"runtime.{name}")
            except Exception:
                if name not in self.disabled_defenses:
                    self.disabled_defenses.append(name)
                raise
        else:
            raise AttributeError(
                f"{type(self).__name__!r} object has no attribute {name!r}"
            ) from None
        self.__dict__[name] = value
        return value

    # --- Builders ---
    def _build_telemetry_collector(self) -> TelemetryCollector:
        return TelemetryCollector(self.project_root)

    def _build_metrics(self) -> CollectorRegistry:
        registry = CollectorRegistry()
        self._actions_total: Counter = Counter("aizee_actions_total", "Total actions evaluated", ("action", "decision"))
        self._workflows_total: Counter = Counter("aizee_workflows_total", "Total workflows executed", ("status",))
        self._sagas_total: Counter = Counter("aizee_sagas_total", "Total sagas executed", ("status",))
        self._guardian_denials_total: Counter = Counter("aizee_guardian_denials", "Total guardian denials", ("rule",))
        self._probity_violations_total: Counter = Counter("aizee_probity_violations", "Total probity violations", ("rule",))
        self._budget_gauge: Gauge = Gauge("aizee_budget_remaining", "Remaining budget for active scopes", ("scope",))
        registry.register(self._actions_total)
        registry.register(self._workflows_total)
        registry.register(self._sagas_total)
        registry.register(self._guardian_denials_total)
        registry.register(self._probity_violations_total)
        registry.register(self._budget_gauge)
        return registry

    def _build_tracer(self) -> TracerProvider:
        provider = TracerProvider()
        provider.add_span_processor(ConsoleSpanExporter(self.project_root / "state" / "spans.jsonl"))
        return provider

    def _build_mcp_firewall(self) -> McpFirewall:
        """Load MCP firewall rules from OS + project policy files."""
        from runtime.mcp_firewall import McpFirewall

        os_rules = self.root / "runtime" / "policies" / "mcp_firewall.yaml"
        fw = McpFirewall.from_yaml(os_rules)
        project_rules = self.project_root / ".aizee" / "mcp_firewall.yaml"
        if project_rules.exists():
            for rule in McpFirewall.from_yaml(project_rules).rules:
                fw.add_rule(rule)
        return fw

    def _build_agent_gateway(self) -> Any:
        """Build the agent gateway (pre-LLM + post-execution guardrails).

        The gateway is wired into the unified enforcement path
        (``runtime.enforcement``) and the act() pre-LLM gate.
        """
        from runtime.agent_gateway import (
            AgentGateway,
            GuardrailPhase,
            secret_leak_guardrail,
        )

        gw = AgentGateway()
        # The built-in secret guardrail is PRE_LLM-only (blocks secrets in
        # prompts). Register a POST_EXECUTION copy so tool results get the
        # REDACT treatment through check_response() as well (UEP).
        gw.register(
            "secret_leak_responses", GuardrailPhase.POST_EXECUTION, secret_leak_guardrail
        )
        # Injection guardrail normally runs POST_EXECUTION (tool results).
        # Register a PRE_LLM copy so user/agent prompts are scanned too.
        from runtime.agent_gateway import prompt_injection_guardrail

        gw.register(
            "prompt_injection_requests",
            GuardrailPhase.PRE_LLM,
            prompt_injection_guardrail,
        )
        return gw

    # -- Modernization v5.13: builder methods for new governance services --

    def _build_mcp_auditor(self) -> Any:
        """Build the MCP security auditor (14 deterministic detectors)."""
        from runtime.mcp_auditor import McpAuditor

        return McpAuditor(lock_dir=self.root / "state" / "mcp_locks")

    def _build_mcp_manifest_lock(self) -> Any:
        """Build the MCP manifest lock (SHA-256 fingerprinting)."""
        from runtime.mcp_manifest_lock import ManifestLock

        return ManifestLock(lock_dir=self.root / "state" / "mcp_locks")

    def _build_cross_tool_taint(self) -> Any:
        """Build the cross-tool taint tracker (toxic flow detection)."""
        from runtime.cross_tool_taint import CrossToolTaintTracker

        return CrossToolTaintTracker()

    def _build_budget_advanced(self) -> Any:
        """Build advanced budget services (throttle, reserve, forecast)."""
        from runtime.budget_advanced import (
            BurnForecaster,
            ModelCostOptimizer,
            ReserveSettleProtocol,
            ShadowModeTracker,
            SpendAnomalyDetector,
        )

        class _BudgetAdvanced:
            """Aggregator for advanced budget services."""

            def __init__(self) -> None:
                self.reserve_settle = ReserveSettleProtocol()
                self.burn_forecaster = BurnForecaster()
                self.anomaly_detector = SpendAnomalyDetector()
                self.model_optimizer = ModelCostOptimizer()
                self.shadow_tracker = ShadowModeTracker()

        return _BudgetAdvanced()

    def _build_approval_sla(self) -> Any:
        """Build the approval SLA manager."""
        from runtime.approval_sla import ApprovalSlaManager, SlaPolicy

        return ApprovalSlaManager(default_policy=SlaPolicy(timeout_seconds=3600.0))

    def _build_audit_signer(self) -> Any:
        """Build the audit signer (Ed25519 with HMAC fallback)."""
        from runtime.audit_signing import AuditSigner

        return AuditSigner(key_path=self.root / "state" / "audit_signing.key")

    def _build_agent_sli(self) -> Any:
        """Build the agent SLI collector."""
        from runtime.agent_sli import AgentSliCollector

        return AgentSliCollector()

    def _build_circuit_breaker(self) -> Any:
        """Build the semantic circuit breaker."""
        from runtime.agent_circuit_breaker import SemanticCircuitBreaker

        return SemanticCircuitBreaker()

    def _build_durable_executor(self) -> Any:
        """Build the durable execution engine."""
        from runtime.durable import DurableExecutor

        return DurableExecutor(state_dir=self.root / "state" / "durable")

    def _build_llm_attestor(self) -> Any:
        """Build the LLM artifact attestor."""
        from runtime.llm_attestation import LlmAttestor

        return LlmAttestor(state_dir=self.root / "state" / "attestations")

    def _build_blast_radius(self) -> Any:
        """Build the blast radius graph."""
        from runtime.blast_radius import BlastRadiusGraph

        return BlastRadiusGraph()

    def _build_hallucination_detector(self) -> Any:
        """Build the hallucinated import detector."""
        from runtime.hallucination_detector import HallucinationDetector

        return HallucinationDetector()

    def _build_stale_api_detector(self) -> Any:
        """Build the stale API detector."""
        from runtime.stale_api_detector import StaleApiDetector

        return StaleApiDetector()

    def _build_supply_chain_guard(self) -> Any:
        """Build the undeclared-import supply-chain guard."""
        from runtime.supply_chain_guard import SupplyChainGuard

        return SupplyChainGuard(self.project_root)

    def _build_policy_linter(self) -> Any:
        """Build the policy linter."""
        from runtime.policy_lint import PolicyLinter

        return PolicyLinter()

    def _build_model_router(self) -> Any:
        """Build the cost-aware model router."""
        from runtime.model_router import ModelRouter

        return ModelRouter()

    def _build_fairness_detector(self) -> Any:
        """Build the fairness detector."""
        from runtime.fairness_detector import FairnessDetector

        return FairnessDetector()

    def _build_laravel_policy_linter(self) -> Any:
        """Build the Laravel policy linter (v5.14)."""
        from runtime.laravel_policy_linter import LaravelPolicyLinter

        return LaravelPolicyLinter()

    def _build_filament_access_auditor(self) -> Any:
        """Build the Filament access auditor (v5.14)."""
        from runtime.filament_access_auditor import FilamentAccessAuditor

        return FilamentAccessAuditor()

    def _build_db_migration_safety(self) -> Any:
        """Build the database migration safety checker (v5.14)."""
        from runtime.db_migration_safety import MigrationSafetyChecker

        return MigrationSafetyChecker()

    def _build_ui_a11y_checker(self) -> Any:
        """Build the UI accessibility checker (v5.14)."""
        from runtime.ui_a11y_checker import A11yChecker

        return A11yChecker()

    def _build_blade_template_linter(self) -> Any:
        """Build the Blade template linter (v5.14)."""
        from runtime.blade_template_linter import BladeTemplateLinter

        return BladeTemplateLinter()

    def _build_project_config(self) -> Any:
        """Build the per-project config reader (aizee.yaml + aizee.local.yaml)."""
        from runtime.project_config import load_project_config

        return load_project_config(self.project_root)

    def _build_event_bus(self) -> Any:
        """Build the typed in-process event bus (FreeMoCap pubsub adoption).

        Persisted to ``state/events.jsonl`` so `aizee events tail` can see
        events across processes; dashboard SSE drains the live buffer.
        """
        from runtime.event_bus import EventBus

        return EventBus(persist=self.root / "state" / "events.jsonl")

    def detect_persona(self, text: str) -> dict[str, Any]:
        """Detect the best persona for a user prompt."""
        return self.persona.detect(text)

    # --- Action evaluation (delegates to PolicyManager) ---
    def act(self, action_type: str, dry_run: bool = False, **kwargs: Any) -> dict[str, Any]:
        """Evaluate action through policy + budget + governance gates.

        Dispatches to middleware pipeline (if registered) or direct gated path.
        """
        fresh_context = kwargs.pop("fresh_context", False)
        session_id = kwargs.pop("session_id", None)
        verify = kwargs.pop("verify", None)
        if verify is None:
            # aizee.yaml/aizee.local.yaml floor — caller may still raise it.
            verify = self.project_config.verify_default
        sensitive_data = kwargs.pop("sensitive_data", None)
        if sensitive_data:
            # browser-use pattern: secrets are injected at call time and
            # masked before gates/audit — placeholders {NAME} and real
            # values both render as [SENSITIVE:NAME] downstream.
            from runtime.sensitive import SensitiveVault

            kwargs = SensitiveVault.from_mapping(sensitive_data).mask_dict(kwargs)
        with with_span(self.tracer.get_tracer("kernel"), f"act.{action_type}"):
            _auto_persona(self, kwargs)
            if fresh_context and session_id is None:
                session_id = uuid.uuid4().hex
            if self._middleware_pipeline.has_middlewares():
                result = _act_via_middleware(self, action_type, dry_run, kwargs, session_id, fresh_context, verify)
            else:
                result = self._act_direct(action_type, dry_run, kwargs, session_id, fresh_context, verify)
            _publish_action_event(self, action_type, result, dry_run)
            return result

    def _act_direct(
        self,
        action_type: str,
        dry_run: bool,
        kwargs: dict[str, Any],
        session_id: str | None,
        fresh_context: bool,
        verify: str | None = None,
    ) -> dict[str, Any]:
        """Existing direct action evaluation path (guardian -> policy -> budget)."""
        try:
            action_data = ActionSchema(type=action_type, **kwargs).model_dump()
        except ValidationError as e:
            self.audit.log("action.invalid_arguments", {"action": action_type, "error": str(e)})
            return {"ok": False, "error": f"Invalid action arguments: {e!s}"}
        probity_result = _run_probity_gate(self, action_type, action_data)
        if probity_result is not None:
            return probity_result
        gateway_result = _run_agent_gateway_gate(self, action_type, action_data)
        if gateway_result is not None:
            return gateway_result
        if fresh_context:
            self.loop_detector.reset()
        guardian_result = _run_guardian_gate(self, action_type, action_data)
        if guardian_result is not None:
            return guardian_result
        # Read-only / user-text actions (e.g. ChatMessage) skip the guardian
        # gate above, so they would never run the input-phase guardrails that
        # live inside Guardian.authorize. Run them here explicitly for those
        # actions so untrusted text (prompt injection) is still inspected,
        # without changing the guardian's existing logic for other actions.
        if action_type in READ_ACTIONS or action_type == "ChatMessage":
            gr_result = self.guardian.guardrail_registry.run_guardrails(
                "input",
                {"tool": action_type, "action": action_data, "args": action_data},
            )
            if gr_result.tripwire_triggered:
                gr_name = str(gr_result.output_info.get("guardrail", "input_guardrail"))
                reason = str(gr_result.output_info.get("reason", "guardrail tripwire triggered"))
                self._guardian_denials_total.labels(rule=gr_name).inc()
                self.audit.log("guardrail.deny", {"action": action_type, "rule": gr_name, "reason": reason})
                return {
                    "ok": False,
                    "error": f"Guardrail blocked by {gr_name}",
                    "decision": {"rule": gr_name, "reason": reason},
                }
        decision = self.policy.can(action_data["type"], **action_data)
        policy_result = _run_policy_gate(self, action_type, action_data, kwargs, decision, dry_run)
        if policy_result is not None:
            return policy_result
        paid_result = _run_paid_gate(self, action_type, action_data)
        if paid_result is not None:
            return paid_result
        loop_result = _run_loop_detection(self, action_type, action_data, dry_run)
        if loop_result is not None:
            return loop_result
        verify_result = _run_verification(self, verify, action_type, action_data, dry_run)
        if verify_result is not None:
            return verify_result
        return _finalize_action(self, action_type, action_data, kwargs, decision, dry_run, session_id)

    # --- Middleware & Pipeline Registration ---

    def use_middleware(self, mw: Middleware) -> None:
        """Register a global middleware (Pattern 4 - tRPC-style).

        Once at least one middleware is registered, ``act()`` dispatches
        through the flat middleware array instead of the direct path.
        """
        self._middleware_pipeline.use(mw)

    # --- Workflow (delegates to WorkflowManager) ---
    def run_workflow(
        self, workflow_id: str, context: dict[str, Any], fresh_context: bool = False
    ) -> dict[str, Any]:
        return self.workflow_mgr.run_workflow(
            workflow_id, context, self.act, fresh_context, self.persona, self.telemetry
        )

    # --- Chat (delegates to ChatManager) ---
    def chat_message(
        self, message: str, session_id: str | None = None, fresh_context: bool = False
    ) -> dict[str, Any]:
        result = self.chat_mgr.chat_message(message, session_id, fresh_context, self.act)
        # output.pre_send hooks (UEP): can veto or annotate the outgoing
        # response before it reaches the caller. A stopped context denies.
        from runtime.hook_lifecycle import HookContext, HookPhase

        ctx = HookContext(action="chat_message", attributes={"response": result})
        self.hook_registry.run_phase(HookPhase.OUTPUT_PRE_SEND, ctx)
        if ctx.stopped:
            self.audit.log("output.pre_send.veto", {"action": "chat_message"})
            return {
                "ok": False,
                "decision": Decision.DENY.value,
                "reason": "output vetoed by output.pre_send hook",
                "gate": "hook",
            }
        return result

    # --- Saga (delegates to WorkflowManager) ---
    def run_saga(
        self,
        saga_id: str,
        steps: list[dict[str, Any]],
        context: dict[str, Any],
        fresh_context: bool = False,
    ) -> dict[str, Any]:
        return self.workflow_mgr.run_saga(saga_id, steps, context, self.act, fresh_context, self.telemetry)

    # --- Agent (delegates to AgentManager) ---
    def spawn_agent(
        self,
        agent_id: str,
        persona: str,
        scope: list[str],
        project_root: Path | None = None,
        lords: list[str] | None = None,
    ) -> dict[str, Any]:
        return self.agent_mgr.spawn_agent(agent_id, persona, scope, project_root, lords)

    def delegate(self, agent_id: str, action_type: str, **kwargs: Any) -> dict[str, Any]:
        result = self.agent_mgr.delegate(agent_id, action_type, **kwargs)
        # Record a heartbeat after agent activity so the health monitor
        # tracks liveness without requiring a background thread.
        self.agent_mgr.health.heartbeat(agent_id)
        return result

    # --- Misc ---
    def list_workflows(self) -> list[str]:
        return self.workflow_mgr.list_workflows()

    def load_plugins(self, memory: MemoryStore | None = None) -> None:
        """Load all enabled plugins and wire memory if available."""
        self.plugins.load_all(memory)

    def save(self) -> None:
        self.budget.save()

    def detect_tech_stack(self) -> dict[str, dict[str, object]]:
        """Detect tech stack, cached per kernel instance."""
        if not hasattr(self, "_tech_stack_cache"):
            self._tech_stack_cache: dict[str, dict[str, object]] = detect_stack(self.project_root, self.root)
        return self._tech_stack_cache

    def check_mcp_tool(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Evaluate an MCP tool call through the firewall.

        Returns a decision dict (``decision``/``rule``/``reason``/``tool``)
        compatible with the policy pipeline. Callers should block on
        ``decision == "deny"`` and request approval on ``"ask"``.
        """
        return self.mcp_firewall.check(tool_name, args)

    def check_tool_call(
        self,
        server: str,
        tool_name: str,
        args: dict[str, Any],
        **ids: Any,
    ) -> dict[str, Any] | None:
        """Unified pre-call gate for MCP tool calls (UEP).

        Runs the MCP firewall (allow/ask/deny) then the AgentGateway
        PRE_LLM guardrails. Returns ``None`` when the call may proceed,
        else a decision dict (``decision`` deny or ask +
        ``requires_approval``).
        """
        from runtime.enforcement import enforce_tool_call

        return enforce_tool_call(self, server, tool_name, args, **ids)

    def check_tool_result(
        self,
        server: str,
        tool_name: str,
        result_text: str,
        **ids: Any,
    ) -> tuple[bool, str]:
        """Unified post-call gate for MCP tool results (UEP).

        Runs the AgentGateway POST_EXECUTION guardrails. Returns
        ``(ok, text)`` - on REDACT the text has secrets stripped, on
        BLOCK ``ok`` is False and text is the reason.
        """
        from runtime.enforcement import enforce_tool_result

        return enforce_tool_result(self, server, tool_name, result_text, **ids)

    def status(self) -> dict[str, Any]:
        return {
            "version": config.VERSION,
            "root": str(self.root),
            "project_root": str(self.project_root),
            "personas": self.persona.list_personas(),
            "workflows": self.list_workflows(),
            "budgets": list(self.budget.budgets.keys()),
            "rules": [r.name for r in self.policy.rules],
            "skills": self.skill_resolver.list_skills(),
            "plugins": self.plugins.list_plugins(),
            "tech_stack": self.detect_tech_stack(),
            "agents": self.agent_mgr.list_agents(),
            "metrics": self.metrics.names(),
            "guardian_rules": [r.get("name", "unnamed") for r in self.guardian.rules],
            "capabilities": self.capabilities.list(),
            "mcp_firewall_rules": len(self.mcp_firewall.rules),
            "agent_gateway_guardrails": len(self.agent_gateway.list_guardrails()),
            "loop_detector": self.loop_detector.stats(),
            # Modernization v5.13 — labels report wiring truth (H1/P0.3):
            # "lazy" = built on first access but no production call site
            # invokes it (gate, CLI, MCP, manager); "cli-wired"/"mcp-wired"
            # = reachable through a real call path.
            "mcp_auditor": "lazy",
            "mcp_manifest_lock": "mcp-wired",
            "mcp_manifest_locks": self.mcp_manifest_lock.list_locks(),
            "cross_tool_taint": self.cross_tool_taint.stats(),
            "circuit_breaker": self.circuit_breaker.stats(),
            "agent_sli": self.agent_sli.summary(),
            "blast_radius": self.blast_radius.stats(),
            "model_router": "lazy",
            "fairness_detector": "lazy",
            "policy_linter": "cli-wired",
            "hallucination_detector": "mcp-wired",
            "stale_api_detector": "mcp-wired",
            "durable_workflows": self.durable_executor.list_workflows(),
            "llm_attestations": len(self.llm_attestor.list_attestations()),
            # v5.14 Laravel/Filament/UI governance
            "laravel_policy_linter": "lazy",
            "filament_access_auditor": "lazy",
            "db_migration_safety": "lazy",
            "ui_a11y_checker": "lazy",
            "blade_template_linter": "lazy",
            # Machine-readable list of services without production callers
            # (wire-or-delete candidates, see docs/AUDIT_REPORT.md H1/H2).
            "constructed_only_services": sorted(CONSTRUCTED_ONLY_SERVICES),
            # Loud signal when budget state was quarantined (H4).
            "budget_state_quarantined": bool(getattr(self.budget, "state_quarantined", False)),
            # Defense stacks that failed to load (H3). Empty = all green;
            # non-empty means the kernel is running degraded.
            "disabled_defenses": list(getattr(self, "disabled_defenses", [])),
        }


class KernelBuilder:
    """Builder for Kernel with custom dependency injection.

    Usage:
        kernel = (KernelBuilder()
            .with_root(Path("/custom/root"))
            .with_budget_manager(BudgetManager(...))
            .build())
    """

    def __init__(self) -> None:
        self._root: Path | None = None
        self._project_root: Path | None = None
        self._persona_detector: PersonaDetector | None = None
        self._skill_resolver: SkillResolver | None = None
        self._budget_manager: BudgetManager | None = None
        self._audit_logger: AuditLogger | None = None
        self._policy_engine: PolicyEngine | None = None
        self._guardian: Guardian | None = None
        self._probity: Guardrails | None = None
        self._memory: MemoryStore | None = None

    def with_root(self, root: Path) -> KernelBuilder:
        self._root = root
        return self

    def with_project_root(self, root: Path) -> KernelBuilder:
        self._project_root = root
        return self

    def with_persona_detector(self, pd: PersonaDetector) -> KernelBuilder:
        self._persona_detector = pd
        return self

    def with_skill_resolver(self, sr: SkillResolver) -> KernelBuilder:
        self._skill_resolver = sr
        return self

    def with_budget_manager(self, bm: BudgetManager) -> KernelBuilder:
        self._budget_manager = bm
        return self

    def with_audit_logger(self, al: AuditLogger) -> KernelBuilder:
        self._audit_logger = al
        return self

    def with_policy_engine(self, pe: PolicyEngine) -> KernelBuilder:
        self._policy_engine = pe
        return self

    def with_guardian(self, g: Guardian) -> KernelBuilder:
        self._guardian = g
        return self

    def with_probity(self, p: Guardrails) -> KernelBuilder:
        self._probity = p
        return self

    def with_memory(self, m: MemoryStore) -> KernelBuilder:
        self._memory = m
        return self

    def build(self) -> Kernel:
        kwargs: dict[str, Any] = {}
        if self._root is not None:
            kwargs["root"] = self._root
        if self._project_root is not None:
            kwargs["project_root"] = self._project_root
        if self._persona_detector is not None:
            kwargs["persona_detector"] = self._persona_detector
        if self._skill_resolver is not None:
            kwargs["skill_resolver"] = self._skill_resolver
        kernel = Kernel(**kwargs)
        if self._budget_manager is not None:
            kernel.budget = self._budget_manager
            # L1: sync the manager's budget reference so PolicyManager
            # never holds a stale default BudgetManager.
            kernel.policy_mgr.budget = self._budget_manager
        if self._audit_logger is not None:
            kernel.audit = self._audit_logger
            # L1: sync the manager's audit reference so PolicyManager
            # never holds a stale default AuditLogger.
            kernel.policy_mgr.audit = self._audit_logger
        if self._policy_engine is not None:
            kernel.policy = self._policy_engine
            # L1: keep the manager's reference in sync with the facade so the
            # two never disagree on which PolicyEngine is authoritative.
            kernel.policy_mgr.policy = self._policy_engine
        if self._guardian is not None:
            kernel.guardian = self._guardian
            # L1: same sync for the Guardian instance.
            kernel.policy_mgr.guardian = self._guardian
        if self._probity is not None:
            kernel.probity = self._probity
            # L1: same sync for the Probity/Guardrails instance.
            kernel.policy_mgr.probity = self._probity
        if self._memory is not None:
            # Wire memory to kernel and plugins (used by load_plugins).
            kernel._memory = self._memory
            # If plugins already instantiated, update their memory reference.
            if kernel._plugins is not None:
                for _plugin in kernel._plugins._plugins.values():
                    _plugin.memory = self._memory
        return kernel


if __name__ == "__main__":
    k = Kernel()
    print(json.dumps(k.status(), indent=2))
