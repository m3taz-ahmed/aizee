"""Context profiles (affaan-m/ECC context-profiles adoption).

Versioned manifests select a deterministic, read-only *plan* over the
sha256-pinned skill discovery index. Adopted pieces:

- Profile manifests (``manifests/context-profiles/<id>.json``): required
  selections, a select-all flag, and an optional metadata token budget.
- Registry declaration (``manifests/context-packs/skill-registry@1.json``):
  module ownership (exactly one owner per skill) plus per-skill dependency
  and required-resource overrides.
- Deterministic compile -> ``aizee.context-plan.v1`` plan objects that are
  always ``active: false`` / ``disposition: "proposed"`` — a plan is a
  reviewable proposal, never a silent mutation of the live context.
- SHA-256 provenance chain: source bytes -> entry contentDigest ->
  registryDigest -> profileDigest -> compilerDigest -> planDigest.
  Equivalent selections produce identical plans; any skill edit changes
  provenance.
- Metadata budget gate: estimate = ceil(utf8_bytes / 4) over canonical
  discovery lines; ``enforce`` budgets reject oversized proposals, and
  ``report`` budgets flag them.
- ``explain`` — one entry's source, module owner, digest, and triggers.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from runtime.schemas import AizeeError, ErrorSeverity

REGISTRY_SCHEMA = "aizee.context-registry.v1"
PLAN_SCHEMA = "aizee.context-plan.v1"
REGISTRY_PATH = "manifests/context-packs/skill-registry@1.json"
PROFILE_DIR = "manifests/context-profiles"
MANIFEST_SCHEMA_VERSION = 1
ESTIMATE_SURFACE = "skill-discovery-metadata"
ESTIMATE_METHOD = "utf8-bytes-div-4@1"
SELECTION_MODES = ("manual", "suggest", "auto")
BUDGET_MODES = ("enforce", "report")
DEFAULT_MODULE = "core-skills"
_PROFILE_ID_RE = re.compile(r"^[a-z0-9-]+@\d+$")
_MAX_MANIFEST_BYTES = 4 * 1024 * 1024


class ContextProfileError(AizeeError):
    """Raised when a context profile or its compiled plan is invalid."""

    def __init__(
        self,
        message: str,
        context: dict[str, Any] | None = None,
        *,
        error_code: str = "CONTEXT_PROFILE_ERROR",
    ) -> None:
        super().__init__(
            error_code, message, ErrorSeverity.MEDIUM, context, scope="context_profiles"
        )


class BudgetExceededError(ContextProfileError):
    """Raised when a compiled plan exceeds an enforced metadata budget."""

    def __init__(self, message: str, plan: dict[str, Any]) -> None:
        super().__init__(
            message,
            {"plan": plan},
            error_code="CONTEXT_PROFILE_BUDGET_EXCEEDED",
        )
        self.plan = plan


def _canon(obj: Any) -> str:
    """Canonical JSON: sorted keys, tight separators — digest-stable."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(obj: Any) -> str:
    return hashlib.sha256(_canon(obj).encode("utf-8")).hexdigest()


def _est_tokens(text: str) -> int:
    """utf8-bytes-div-4@1: an early-rejection fixture, not a tokenizer."""
    return math.ceil(len(text.encode("utf-8")) / 4)


def _read_manifest(path: Path, label: str) -> dict[str, Any]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ContextProfileError(f"{label} not readable: {path}") from exc
    if len(raw) > _MAX_MANIFEST_BYTES:
        raise ContextProfileError(f"{label} exceeds {_MAX_MANIFEST_BYTES} bytes: {path}")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContextProfileError(f"{label} is not valid JSON: {path}") from exc
    if not isinstance(data, dict):
        raise ContextProfileError(f"{label} must be a JSON object: {path}")
    if data.get("schemaVersion") != MANIFEST_SCHEMA_VERSION:
        raise ContextProfileError(
            f"{label} requires schemaVersion {MANIFEST_SCHEMA_VERSION}: {path}"
        )
    return data


@dataclass(frozen=True)
class ProfileManifest:
    """One versioned context-profile declaration."""

    id: str
    description: str
    required: tuple[str, ...] = ()
    select_all: bool = False
    selection: str = "manual"
    budget_tokens: int | None = None
    budget_mode: str = "report"
    source_digest: str = ""


@dataclass(frozen=True)
class Registry:
    """Skill inventory + module ownership + dependency overrides."""

    modules: dict[str, str]
    ownership: dict[str, str]
    dependencies: dict[str, tuple[str, ...]]
    entries: dict[str, dict[str, Any]] = field(default_factory=dict)
    source_digest: str = ""


def _module_owner(modules: dict[str, dict[str, Any]], name: str) -> str:
    claimed = [mid for mid, spec in modules.items() if name in spec.get("skills", [])]
    if len(claimed) > 1:
        raise ContextProfileError(
            f"skill '{name}' owned by multiple modules: {sorted(claimed)}"
        )
    if claimed:
        return claimed[0]
    wildcard = [mid for mid, spec in modules.items() if "*" in spec.get("skills", [])]
    if len(wildcard) > 1:
        raise ContextProfileError(
            f"multiple wildcard modules claim '{name}': {sorted(wildcard)}"
        )
    return wildcard[0] if wildcard else DEFAULT_MODULE


def load_registry(root: Path) -> Registry:
    """Load the registry declaration + live skill inventory.

    Missing registry file falls back to a single default module so a bare
    checkout still compiles plans; a malformed file fails closed.
    """
    root = Path(root)
    path = root / REGISTRY_PATH
    modules: dict[str, dict[str, Any]] = {DEFAULT_MODULE: {"skills": ["*"]}}
    overrides: dict[str, tuple[str, ...]] = {}
    if path.exists():
        data = _read_manifest(path, "skill registry")
        raw_modules = data.get("modules")
        if isinstance(raw_modules, dict):
            modules = {
                str(mid): (spec if isinstance(spec, dict) else {})
                for mid, spec in raw_modules.items()
            }
        raw_overrides = data.get("overrides")
        if raw_overrides is not None and not isinstance(raw_overrides, dict):
            raise ContextProfileError("skill registry: 'overrides' must be a map")
        for oid, spec in (raw_overrides or {}).items():
            if isinstance(spec, dict) and isinstance(spec.get("dependencies"), list):
                overrides[str(oid)] = tuple(str(d) for d in spec["dependencies"])

    from runtime.harness_exporter import build_discovery_index

    index = build_discovery_index(root / "skills")
    ownership: dict[str, str] = {}
    entries: dict[str, dict[str, Any]] = {}
    for name, meta in index.get("skills", {}).items():
        eid = f"skill:{name}"
        ownership[eid] = _module_owner(modules, name)
        entries[eid] = {
            "id": eid,
            "type": "skill",
            "name": name,
            "file": meta.get("file", ""),
            "description": meta.get("description", ""),
            "triggers": list(meta.get("triggers", [])),
            "invoke": meta.get("invoke", "auto"),
            "module": ownership[eid],
            "contentDigest": meta.get("sha256", ""),
        }
    for eid in overrides:
        if eid not in entries:
            raise ContextProfileError(f"override references unknown entry: {eid}")
    for eid, deps in overrides.items():
        for dep in deps:
            if dep not in entries:
                raise ContextProfileError(f"dependency '{dep}' of '{eid}' is unknown")

    digest_src = {
        "modules": {mid: sorted(spec.get("skills", [])) for mid, spec in modules.items()},
        "entries": [
            {"id": e["id"], "contentDigest": e["contentDigest"], "module": e["module"]}
            for e in sorted(entries.values(), key=lambda x: x["id"])
        ],
        "overrides": {k: sorted(v) for k, v in overrides.items()},
    }
    return Registry(
        modules={mid: str(spec.get("description", "")) for mid, spec in modules.items()},
        ownership=ownership,
        dependencies=overrides,
        entries=entries,
        source_digest=_digest(digest_src),
    )


def list_profiles(root: Path) -> list[str]:
    """Versioned profile ids available under manifests/context-profiles/."""
    pdir = Path(root) / PROFILE_DIR
    if not pdir.is_dir():
        return []
    return sorted(p.stem for p in pdir.glob("*.json") if _PROFILE_ID_RE.match(p.stem))


def load_profile(root: Path, profile_id: str) -> ProfileManifest:
    """Load one versioned profile manifest (``lean@1`` style id)."""
    if not _PROFILE_ID_RE.match(profile_id):
        raise ContextProfileError(
            f"invalid profile id '{profile_id}' — expected <name>@<version> (e.g. lean@1)"
        )
    path = Path(root) / PROFILE_DIR / f"{profile_id}.json"
    if not path.exists():
        raise ContextProfileError(
            f"profile '{profile_id}' not found — available: {list_profiles(root)}"
        )
    data = _read_manifest(path, f"profile {profile_id}")
    if data.get("profile") != profile_id:
        raise ContextProfileError(
            f"profile id mismatch: file {path.name} declares {data.get('profile')!r}"
        )
    required = data.get("required") or []
    if not isinstance(required, list) or not all(isinstance(r, str) for r in required):
        raise ContextProfileError(f"profile {profile_id}: 'required' must be a string list")
    selection = str(data.get("selection", "manual"))
    if selection not in SELECTION_MODES:
        raise ContextProfileError(
            f"profile {profile_id}: selection must be one of {SELECTION_MODES}"
        )
    budget = data.get("budget") or {}
    budget_tokens = budget.get("maxTokens")
    if budget_tokens is not None and (
        isinstance(budget_tokens, bool) or not isinstance(budget_tokens, int)
    ):
        raise ContextProfileError(
            f"profile {profile_id}: budget.maxTokens must be an integer"
        )
    budget_mode = str(budget.get("mode", "report"))
    if budget_mode not in BUDGET_MODES:
        raise ContextProfileError(
            f"profile {profile_id}: budget.mode must be one of {BUDGET_MODES}"
        )
    return ProfileManifest(
        id=profile_id,
        description=str(data.get("description", "")),
        required=tuple(required),
        select_all=str(data.get("select", "required")) == "all",
        selection=selection,
        budget_tokens=int(budget_tokens) if isinstance(budget_tokens, int) else None,
        budget_mode=budget_mode,
        source_digest=_digest(data),
    )


def explain(root: Path, entry_id: str, *, harness: str = "generic") -> dict[str, Any]:
    """Look up one exact entry id: source, module owner, digest, triggers."""
    registry = load_registry(Path(root))
    entry = registry.entries.get(entry_id)
    if entry is None:
        raise ContextProfileError(
            f"unknown entry '{entry_id}' — ids look like 'skill:<name>'"
        )
    line = _canon(
        {
            "harness": harness,
            "type": "skill",
            "name": entry["name"],
            "description": entry["description"],
        }
    )
    return {
        **entry,
        "dependencies": list(registry.dependencies.get(entry_id, ())),
        "estimate": {
            "surface": ESTIMATE_SURFACE,
            "method": ESTIMATE_METHOD,
            "tokens": _est_tokens(line),
        },
    }


def _closure(selected: set[str], dependencies: dict[str, tuple[str, ...]]) -> set[str]:
    """Add transitive declared dependencies of the current selection."""
    out = set(selected)
    queue = list(selected)
    while queue:
        for dep in dependencies.get(queue.pop(), ()):
            if dep not in out:
                out.add(dep)
                queue.append(dep)
    return out


def compile_profile(
    root: Path,
    profile_id: str,
    *,
    selection: str | None = None,
    include: tuple[str, ...] | list[str] = (),
    exclude: tuple[str, ...] | list[str] = (),
    harness: str = "generic",
) -> dict[str, Any]:
    """Compile a profile into a deterministic, read-only ``aizee.context-plan.v1``.

    Never mutates state. Raises ContextProfileError on invalid selectors,
    unknown ids, or an enforced-budget overflow (the rejected plan rides in
    ``error.context["plan"]``).
    """
    root = Path(root)
    profile = load_profile(root, profile_id)
    mode = selection or profile.selection
    if mode not in SELECTION_MODES:
        raise ContextProfileError(f"selection must be one of {SELECTION_MODES}")
    include_l, exclude_l = list(include), list(exclude)
    if len(set(include_l)) != len(include_l) or len(set(exclude_l)) != len(exclude_l):
        raise ContextProfileError("duplicate selectors in include/exclude")
    if set(include_l) & set(exclude_l):
        raise ContextProfileError("include and exclude overlap")

    registry = load_registry(root)
    known = set(registry.entries)
    for sid in include_l + exclude_l + list(profile.required):
        if sid not in known:
            raise ContextProfileError(f"unknown selector: {sid}")

    required = set(profile.required)
    selected = set(required) | set(include_l)
    if profile.select_all:
        selected |= known
    selected = _closure(selected, registry.dependencies)
    needed = _closure(required | set(include_l), registry.dependencies)
    blocked = set(exclude_l) & needed
    if blocked:
        raise ContextProfileError(
            f"cannot exclude required/dependency entries: {sorted(blocked)}"
        )
    selected -= set(exclude_l)

    entries: list[dict[str, Any]] = []
    for eid in sorted(selected):
        base = registry.entries[eid]
        line = _canon(
            {
                "harness": harness,
                "type": "skill",
                "name": base["name"],
                "description": base["description"],
            }
        )
        entries.append(
            {
                **base,
                "dependencies": list(registry.dependencies.get(eid, ())),
                "estimate": {
                    "surface": ESTIMATE_SURFACE,
                    "method": ESTIMATE_METHOD,
                    "tokens": _est_tokens(line),
                },
            }
        )

    total_tokens = sum(e["estimate"]["tokens"] for e in entries)
    budget = {
        "surface": ESTIMATE_SURFACE,
        "method": ESTIMATE_METHOD,
        "maxTokens": profile.budget_tokens,
        "mode": profile.budget_mode,
        "usedTokens": total_tokens,
        "exceeded": bool(profile.budget_tokens is not None and total_tokens > profile.budget_tokens),
    }
    module_file = Path(__file__)
    plan: dict[str, Any] = {
        "schema": PLAN_SCHEMA,
        "status": "warning" if budget["exceeded"] else "ok",
        "active": False,
        "disposition": "proposed",
        "profile": profile.id,
        "selection": mode,
        "harness": harness,
        "summary": {
            "selected": len(entries),
            "required": len(required),
            "included": len(include_l),
            "excluded": len(exclude_l),
            "registryEntries": len(registry.entries),
        },
        "entries": entries,
        "estimate": budget,
        "provenance": {
            "registryDigest": registry.source_digest,
            "profileDigest": profile.source_digest,
            "compilerDigest": hashlib.sha256(module_file.read_bytes()).hexdigest(),
        },
    }
    plan["provenance"]["planDigest"] = _digest(plan)
    if budget["exceeded"] and profile.budget_mode == "enforce":
        raise BudgetExceededError(
            f"plan estimate {total_tokens} exceeds {profile.id} budget "
            f"{profile.budget_tokens} ({ESTIMATE_METHOD})",
            plan,
        )
    return plan
