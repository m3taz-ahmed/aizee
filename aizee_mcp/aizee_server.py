#!/usr/bin/env python3
"""aiZee MCP server using FastMCP.

This is a thin entry point that creates the FastMCP instance and delegates
tool registration to the modules in ``aizee_mcp.tools``.
"""

from __future__ import annotations

import functools
import importlib
import json
import logging
import os
import pkgutil
from pathlib import Path
from typing import Any

from aizee_mcp._compat import FastMCP
from aizee_mcp.rbac import check_tool_permission
from aizee_mcp.schema_profile import apply_schema_profile, compact_tool_schema
from aizee_mcp.tools import (
    register_ads_tools,
    register_analytics_tools,
    register_codemode_tools,
    register_context_tools,
    register_cro_tools,
    register_email_tools,
    register_freelance_tools,
    register_intel_tools,
    register_memory_tools,
    register_policy_tools,
    register_seo_tools,
    register_social_tools,
    register_workflow_tools,
)
from aizee_mcp.tools.common import kernel, reset_state  # noqa: F401 - re-exported for tests

logger = logging.getLogger(__name__)

# Typed as Any: the concrete class is resolved at runtime by ``_compat``
# (FastMCP vs MCPServer depending on the installed MCP SDK version), so
# pinning a static type would break across versions.
mcp: Any = FastMCP("aizee")


def _register_plugins() -> None:
    """Load enabled plugins and register their MCP tools/resources."""
    k = kernel()
    from aizee_mcp.tools.common import memory

    k.load_plugins(memory())
    for tool in k.plugins.get_tools():
        mcp.add_tool(tool)
    for resource in k.plugins.get_resources():
        mcp.add_resource(resource)


def _disabled_tool_modules() -> set[str]:
    """Return tool-module names disabled via ``aizee_mcp/config.json``.

    The ``disabledToolModules`` list keeps marketing/social/freelance tool
    modules out of the registered surface without deleting their code —
    remove a name there to re-enable it. Missing/corrupt config disables
    nothing (fail-open to the previous behavior).
    """
    config_path = Path(__file__).resolve().parent / "config.json"
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    disabled = data.get("disabledToolModules", [])
    if not isinstance(disabled, list):
        return set()
    return {str(name) for name in disabled}


def _auto_discover_tools() -> bool:
    """Scan ``aizee_mcp/tools/`` for ``*_tools.py`` modules and register them.

    Each module must expose a ``register`` callable (or a ``register_*_tools``
    function) that accepts the FastMCP instance. Modules listed in
    ``disabledToolModules`` are skipped. Returns True if at least one
    module was registered successfully, False otherwise.
    """
    import aizee_mcp.tools as tools_pkg

    disabled = _disabled_tool_modules()
    registered = 0
    for module_info in pkgutil.iter_modules(tools_pkg.__path__):
        name = module_info.name
        if not name.endswith("_tools") or name in disabled:
            continue
        try:
            mod = importlib.import_module(f"aizee_mcp.tools.{name}")
        except Exception:
            logger.warning("Skipping MCP tool module %s: import failed", name, exc_info=True)
            continue
        # Prefer a no-arg ``register`` alias; fall back to ``register_*_tools``.
        register_fn = getattr(mod, "register", None)
        if register_fn is None:
            # Find a function matching register_*_tools pattern.
            for attr_name in dir(mod):
                if attr_name.startswith("register_") and attr_name.endswith("_tools"):
                    candidate = getattr(mod, attr_name)
                    if callable(candidate):
                        register_fn = candidate
                        break
        if register_fn is not None and callable(register_fn):
            try:
                register_fn(mcp)
                registered += 1
            except Exception:
                logger.warning("Skipping MCP tool module %s: registration failed", name, exc_info=True)
                continue
    if registered == 0:
        logger.warning("MCP auto-discovery registered 0 tool modules; using manual fallback")
    return registered > 0


def _register_tools_fallback() -> None:
    """Manual registration fallback when auto-discovery fails."""
    disabled = _disabled_tool_modules()
    for register_fn in (
        register_memory_tools,
        register_workflow_tools,
        register_policy_tools,
        register_context_tools,
        register_seo_tools,
        register_ads_tools,
        register_analytics_tools,
        register_cro_tools,
        register_email_tools,
        register_freelance_tools,
        register_social_tools,
        register_intel_tools,
        register_codemode_tools,
    ):
        if register_fn is None:
            continue
        module_name = str(getattr(register_fn, "__module__", "")).rsplit(".", 1)[-1]
        if module_name in disabled:
            continue
        try:
            register_fn(mcp)
        except Exception:
            logger.warning("Fallback registration failed for %s", getattr(register_fn, "__name__", "?"), exc_info=True)


# Auto-discover and register all tool modules; fall back to manual registration.
if not _auto_discover_tools():
    _register_tools_fallback()

# MCP Skills extension (SEP-2640 core): skills_list/skills_get tools +
# skill:// resource templates. Fault-isolated like the tool modules — a
# failure here must never take the server down.
try:
    from aizee_mcp.skills_ext import register_skills_extension

    register_skills_extension(mcp)
except Exception:  # pragma: no cover - fault-isolation backstop: fires only if skills_ext itself is broken, which its own test suite catches first
    logger.warning("Skills extension registration failed", exc_info=True)

_register_plugins()

# Backward-compatible aliases for tests that import directly from aizee_server.
# These reference the functions registered on the mcp instance.
# The tool functions are closures inside the register_* functions, so we
# expose them via the tool manager for backward compatibility.
#
# WARNING: ``mcp._tool_manager`` and ``mcp.add_tool`` are private FastMCP
# internals. Monkey-patching them (see ``_register_tools_fallback`` and
# the RBAC wrapper below) creates fragility against SDK updates. When
# FastMCP exposes official permission hooks / tool decorators, migrate
# to those and remove these private-API references.
_tool_manager = mcp._tool_manager


# MCP tool annotations (readOnlyHint & friends) — lets clients auto-detect
# pure readers vs state-mutating tools. Applied post-registration via the
# same private ``_tool_manager`` the RBAC wrapper already relies on.
_READ_ONLY_TOOLS: frozenset[str] = frozenset({
    "check_policy", "analyze_budget", "run_guardian_check", "get_metrics",
    "get_os_status", "list_capabilities", "lint_python",
    "search_memory", "list_memory_banks", "search_memory_vector",
    "query_context", "get_related_memories", "build_schema_graph",
    "get_tech_stack", "search_skills", "get_changelog",
    "get_active_context", "get_agents",
    "query_rules", "list_rules", "get_rule", "list_workflows",
    "get_workflow", "get_rule_resource", "get_workflow_resource",
    "task_classify", "task_status", "task_scope",
})
_IDEMPOTENT_TOOLS: frozenset[str] = frozenset({
    "task_start", "task_complete", "task_block", "task_finish",
    "task_abandon", "invalidate_memory",
})
_DESTRUCTIVE_TOOLS: frozenset[str] = frozenset({"invalidate_memory"})


def _annotate_tools() -> None:
    """Set MCP ToolAnnotations on registered tools (read-only / idempotent / destructive)."""
    try:
        from mcp.types import ToolAnnotations
    except ImportError:  # pragma: no cover - older SDKs lack annotations
        return
    tools = getattr(_tool_manager, "_tools", None)
    if not isinstance(tools, dict):
        return
    for name, tool in tools.items():
        if name in _READ_ONLY_TOOLS:
            tool.annotations = ToolAnnotations(
                read_only_hint=True, open_world_hint=False,
            )
        elif name in _DESTRUCTIVE_TOOLS:
            tool.annotations = ToolAnnotations(
                read_only_hint=False, destructive_hint=True,
                idempotent_hint=True, open_world_hint=False,
            )
        elif name in _IDEMPOTENT_TOOLS:
            tool.annotations = ToolAnnotations(
                read_only_hint=False, idempotent_hint=True,
            )


def _get_tool_fn(name: str) -> Any:
    """Get a registered tool function by name."""
    tool = _tool_manager.get_tool(name)
    return tool.fn if tool else None


_GUARDED_TOOL_NAMES: set[str] = set()


def _gateway_pre_check(tool_name: str, kwargs: dict[str, Any]) -> str | None:
    """Run AgentGateway PRE_LLM guardrails on inbound tool arguments.

    Returns a JSON error string on BLOCK, else None. Gateway failures are
    fail-closed for guardrail execution errors (the gateway itself returns
    BLOCK on internal guardrail errors); a wholesale gateway/kernel failure
    degrades to allow with a warning so an offline control plane cannot
    wedge the whole server.
    """
    try:
        k = kernel()
    except Exception as exc:
        logger.warning("agent gateway unavailable (degraded): %s", exc)
        return None
    try:
        from runtime.agent_gateway import GuardrailContext, Verdict

        ctx = GuardrailContext(
            prompt=json.dumps(kwargs, default=str),
            tool_name=tool_name,
            tool_payload=kwargs,
        )
        verdict, results = k.agent_gateway.check_request(ctx)
    except Exception as exc:
        logger.warning("agent gateway pre-check error (degraded): %s", exc)
        return None
    if verdict is Verdict.BLOCK:
        blocking = next((r for r in results if r.verdict is Verdict.BLOCK), None)
        reason = blocking.reason if blocking else "blocked"
        return json.dumps({"ok": False, "error": f"blocked by agent_gateway: {reason}", "gate": "agent_gateway"})
    return None


def _gateway_post_check(tool_name: str, result: Any) -> Any:
    """Run AgentGateway POST_EXECUTION guardrails on a tool result.

    Scans the serialized result for injection + secrets. BLOCK converts the
    result to a JSON error; REDACT returns the secret-stripped text.
    """
    if result is None:
        return result
    text = result if isinstance(result, str) else None
    if text is None:
        try:
            text = json.dumps(result, default=str)
        except (TypeError, ValueError):
            return result
    try:
        k = kernel()
        ok, out = k.check_tool_result("aizee", tool_name, text, preserve_json=True)
    except Exception as exc:
        logger.warning("agent gateway post-check error (degraded): %s", exc)
        return result
    if not ok:
        return json.dumps({"ok": False, "error": f"result blocked by agent_gateway: {out}", "gate": "agent_gateway"})
    # Opt-in token compression (RTK/Headroom pattern): collapse repetitive
    # boilerplate in large tool outputs before they reach the model.
    # Enabled via AIZEE_OUTPUT_FILTER=1; off by default.
    if os.environ.get("AIZEE_OUTPUT_FILTER") and isinstance(out, str) and len(out) > 8000:
        try:
            from runtime.output_filter import filter_output

            filtered, stats = filter_output(out)
            if stats.saved_chars > 0:
                k.audit.log("output_filter.compress", {"tool": tool_name, "stats": stats.__dict__})
                if isinstance(result, str):
                    return filtered
                out = filtered
        except Exception as exc:
            logger.warning("output filter error (degraded): %s", exc)
    if out != text:
        if isinstance(result, str):
            return out
        from runtime.untrusted_frame import strip_frames

        stripped, _ = strip_frames(out)
        try:
            return json.loads(stripped.strip())
        except (TypeError, ValueError):
            return json.dumps({"ok": False, "error": "result blocked by agent_gateway: structured payload could not be safely sanitized", "gate": "agent_gateway"})
    return result


def _wrap_tool_with_rbac(tool: Any) -> None:
    """Wrap a registered tool's callable with RBAC + agent-gateway guards.

    The original function's signature/schema (used for argument validation by
    FastMCP) is left untouched; only the callable executed at call time is
    replaced. The permission check is fail-closed (default-deny): if it raises,
    the call is denied so a corrupted RBAC config cannot silently bypass gates.
    The gateway applies PRE_LLM (args) and POST_EXECUTION (result) guardrails -
    the unified enforcement path for inbound MCP traffic (UEP).
    Already-guarded tools are skipped (tracked in ``_GUARDED_TOOL_NAMES``).
    """
    tool_name = str(getattr(tool, "name", "?"))
    if tool_name in _GUARDED_TOOL_NAMES:
        return
    original_fn = tool.fn
    is_async = bool(getattr(tool, "is_async", False))

    def _denied() -> str:
        return json.dumps({"ok": False, "error": "permission denied"})

    if is_async:
        @functools.wraps(original_fn)
        async def _guarded_async(*args: Any, **kwargs: Any) -> Any:
            try:
                if not check_tool_permission(tool_name):
                    return _denied()
            except Exception as exc:
                logger.warning("RBAC check failed for %s (fail-closed): %s", tool_name, exc)
                return _denied()
            gate_err = _gateway_pre_check(tool_name, kwargs)
            if gate_err is not None:
                return gate_err
            return _gateway_post_check(tool_name, await original_fn(*args, **kwargs))
        guarded: Any = _guarded_async
    else:
        @functools.wraps(original_fn)
        def _guarded_sync(*args: Any, **kwargs: Any) -> Any:
            try:
                if not check_tool_permission(tool_name):
                    return _denied()
            except Exception as exc:
                logger.warning("RBAC check failed for %s (fail-closed): %s", tool_name, exc)
                return _denied()
            gate_err = _gateway_pre_check(tool_name, kwargs)
            if gate_err is not None:
                return gate_err
            return _gateway_post_check(tool_name, original_fn(*args, **kwargs))
        guarded = _guarded_sync

    tool.fn = guarded
    _GUARDED_TOOL_NAMES.add(tool_name)


def _apply_rbac_guard() -> None:
    """Apply the RBAC guard to every currently-registered tool."""
    for name in list(_tool_manager._tools.keys()):
        tool = _tool_manager.get_tool(name)
        if tool is not None:
            _wrap_tool_with_rbac(tool)


_apply_rbac_guard()
_annotate_tools()


def _tool_fingerprint(tool: Any) -> str:
    """Fingerprint a tool definition for the manifest lock.

    Covers description AND input schema (``parameters``): hashing only the
    description leaves a rug-pull hole where a tool's parameters are
    silently redefined without tripping drift detection. Tools without
    parameters keep the legacy description-only fingerprint so existing
    baselines and description-stubbed tests stay stable.
    """
    desc = str(getattr(tool, "description", "") or "")
    params = getattr(tool, "parameters", None)
    if not params:
        return desc
    try:
        return desc + "\x00" + json.dumps(params, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return desc + "\x00" + str(params)


def _verify_manifest_lock() -> None:
    """Verify registered tool definitions against the SHA-256 manifest lock.

    First run writes the lock (``state/mcp_locks/aizee.json``); subsequent
    runs re-verify every tool's fingerprint (description + input schema).
    Drift means a tool's definition changed since the approved baseline -
    the tool-poisoning (rug-pull) vector. ``AIZEE_MCP_LOCK=enforce`` makes
    drift or lock failure fatal; the default warns so intentional tool
    updates only require deleting the stale lock file to re-baseline.
    """
    enforce = os.environ.get("AIZEE_MCP_LOCK") == "enforce"
    try:
        tools = {
            str(name): _tool_fingerprint(tool)
            for name, tool in _tool_manager._tools.items()
        }
        lock_svc = kernel().mcp_manifest_lock
        server = "aizee"
        command = "aizee_mcp.aizee_server"
        args = sorted(_disabled_tool_modules())
        if lock_svc.get_lock(server) is None:
            lock_svc.lock(server, command, args, tools, locked_by="aizee_mcp")
            logger.info("MCP manifest lock created for %d tools", len(tools))
            return
        drift = lock_svc.verify(server, command, args, tools)
    except Exception as exc:
        if enforce:
            raise SystemExit(f"MCP manifest lock check failed: {exc}") from exc
        logger.warning("MCP manifest lock check failed (degraded): %s", exc)
        return
    if not drift:
        return
    message = "MCP manifest drift detected: " + "; ".join(
        str(f.get("message", f)) for f in drift[:5]
    )
    if enforce:
        raise SystemExit(message)
    logger.warning(
        "%s - re-baseline by deleting state/mcp_locks/aizee.json", message
    )


_verify_manifest_lock()


# Input-schema profile (aizee_mcp/schema_profile.py): AIZEE_MCP_INPUT_SCHEMA_
# PROFILE=compact strips advertised schemas to their validation-relevant core.
# Runs AFTER the manifest lock so fingerprints cover the canonical schema.
apply_schema_profile(_tool_manager)


# Guard tools added at runtime (plugins, late registration): patch add_tool
# so anything registered after import is guarded too. Previously late-added
# tools silently missed RBAC entirely.
_original_add_tool = mcp.add_tool


def _guarded_add_tool(tool: Any, *args: Any, **kwargs: Any) -> Any:
    result = _original_add_tool(tool, *args, **kwargs)
    try:
        added = _tool_manager.get_tool(getattr(tool, "name", ""))
        if added is not None:
            _wrap_tool_with_rbac(added)
            compact_tool_schema(added)
    except Exception as exc:
        logger.warning("RBAC guard failed for late-added tool: %s", exc)
    return result


mcp.add_tool = _guarded_add_tool



# Resource functions are also closures; expose them for direct-call tests.
def get_rule_resource(id: str) -> str:
    fn = _get_tool_fn("get_rule_resource")
    if fn:
        return str(fn(id))
    # Fallback: look in resource registry
    from pathlib import Path

    from aizee_mcp.tools.common import is_safe_name, resolve_path, root

    if not is_safe_name(id):
        return ""
    r = root()
    path = resolve_path(r, Path("rules") / f"{id}.md")
    if path is None or not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def get_workflow_resource(id: str) -> str:
    from pathlib import Path

    from aizee_mcp.tools.common import is_safe_name, resolve_path, root

    if not is_safe_name(id):
        return ""
    r = root()
    path = resolve_path(r, Path("workflows") / f"{id}.md")
    if path is None or not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def _graceful_shutdown(signum: int, frame: Any) -> None:
    try:
        from runtime.storage_backend import StorageFactory
        StorageFactory().shutdown_all()
    except Exception:
        logger.debug("Storage shutdown failed during graceful shutdown", exc_info=True)
    raise SystemExit(0)


def main() -> None:
    import signal

    signal.signal(signal.SIGTERM, _graceful_shutdown)
    signal.signal(signal.SIGINT, _graceful_shutdown)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
