"""Skill authoring toolchain (anthropic-cybersecurity-skills adoption).

Three checks that keep a large skill library routable:

- ``lint_description`` — every skill description must carry what-it-does +
  trigger phrases ("Use when ..." equivalents) + keywords, matching the
  agentskills.io authoring contract.
- ``detect_collisions`` — finds skill pairs that compete for the same
  trigger tokens; the fix is a negative trigger in the weaker description
  ("Do not use for X — use ``other-skill``").
- ``generate_index`` — writes ``skills/index.json`` (generated manifest,
  never hand-edited) so discovery tools read one file instead of parsing
  140 frontmatters.
"""

from __future__ import annotations

import json
import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

MIN_DESCRIPTION_LEN = 30
_COLLISION_TOKEN_OVERLAP = 0.6
# Category rubric minimums: a `category:` frontmatter field opts a skill into
# structural expectations beyond description lint (CCGS studio-tests idea —
# skills are tested, not just described). `lord` skills must carry real rules.
KNOWN_CATEGORIES = frozenset({"lord", "domain", "reference", "checklist", "tool"})
MIN_LORD_RULES = 3
_RULE_LINE_RE = re.compile(r"^\s*\d+\.\s*\[(?:REQ|PROHIBIT|CMD)\]", re.MULTILINE)
# CONTRACT.md (dir-skills only): adapted from CCGS handoff contracts — these
# sections make a skill's handoffs explicit and lintable.
CONTRACT_REQUIRED_SECTIONS = (
    "Inputs Required",
    "Outputs Produced",
    "Immutability Rules",
    "Hard Constraints",
)
_WORD_RE = re.compile(r"[a-z0-9]+")
_USE_WHEN_RE = re.compile(r"(?i)\b(use when|use for|triggers?|عند|عندما)\b")
_NEGATIVE_RE = re.compile(r"(?i)\b(do not use|don't use|not for|avoid when)\b")
# Family suffixes/markers that recur across a skill family — sharing one is
# not competition (ai-ml-lord vs ai-redteam-lord target different domains).
_FAMILY_TOKENS = frozenset(
    {
        "ai", "lord", "skill", "agent", "agents", "expert", "master",
        "patterns", "templates", "development", "design", "pro", "driven",
        "the", "and", "for",
        # Domain family prefixes: game-* skills share the domain marker but
        # target distinct subdomains (architect vs designer vs producer).
        # Same for production-* (readiness vs game producer). Broader tokens
        # like "qa"/"automation"/"marketing" stay OUT — stripping them shrinks
        # token sets and unmasks latent collisions across the library.
        "game", "production",
        # role nouns — same reasoning: api-architect vs flutter-architect
        # do not compete, they are different domains sharing a job title.
        "architect", "engineer", "developer", "auditor", "manager",
        "designer", "analyst", "specialist", "writer", "coach",
        "consultant", "strategist", "reviewer", "producer", "advisor",
    }
)
_NON_SKILL_FILES = {"README.md", "index.json", "CONTRIBUTING.md", "CHANGELOG.md"}
# Canonical agentskills.io conventions (vercel-labs/agent-skills adoption):
# dir-skills use kebab-case names, the definition file is literally
# `SKILL.md`, and stays under 500 lines — detailed material lives in
# references/ and gets read on demand (progressive disclosure).
SKILL_MAX_LINES = 500
_KEBAB_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_KEBAB_EXEMPT = {"README", "CONTRIBUTING"}
# Support dirs that are not dir-skills (reference material, examples, libs).
_STRUCT_EXEMPT = frozenset({"examples", "references", "templates", "lib", "libs", "scripts"})
# Single-word triggers too generic to signal competition — "engineer" or
# "design" shared by two skills does not make them ambiguous; a shared
# multi-word phrase does.
_GENERIC_TOKENS = frozenset(
    {
        "architect", "engineer", "engineering", "auditor", "expert",
        "developer", "design", "designer", "specialist", "master",
        "manager", "senior", "principal", "elite", "authority", "mastery",
        "deep", "level", "code", "guard", "quality", "web", "data",
        "api", "backend", "frontend", "development", "automation",
        "documentation", "accessibility", "security", "review", "audit",
        "debt", "gain", "help", "solution", "forces", "skill", "lord",
        "agent", "agents", "ai", "pro", "writer", "analyst", "coach",
        "consultant", "strategist", "reviewer", "producer", "advisor",
    }
)


@dataclass(frozen=True)
class SkillMeta:
    """Frontmatter of one skill file."""

    name: str
    path: str
    description: str
    triggers: tuple[str, ...] = ()
    personas: tuple[str, ...] = ()
    category: str = ""
    rule_count: int = 0
    contract_issues: tuple[str, ...] = ()
    issues: tuple[str, ...] = field(default=())


def _as_tuple(value: object) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    if isinstance(value, (list, tuple)):
        return tuple(str(v) for v in value)
    return ()


def parse_frontmatter(text: str) -> dict[str, Any]:
    """Parse YAML frontmatter (never regex — the batch-2 lesson)."""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    data = yaml.safe_load(text[3:end])
    return data if isinstance(data, dict) else {}


def lint_contract_text(text: str) -> tuple[str, ...]:
    """Check a CONTRACT.md body for the required handoff sections."""
    issues: list[str] = []
    for section in CONTRACT_REQUIRED_SECTIONS:
        if not re.search(rf"^##\s+{re.escape(section)}\b", text, re.MULTILINE | re.IGNORECASE):
            issues.append(f"contract missing '## {section}' section")
    return tuple(issues)


def load_skill(path: Path, root: Path) -> SkillMeta:
    text = path.read_text(encoding="utf-8")
    meta = parse_frontmatter(text)
    contract_issues: tuple[str, ...] = ()
    if path.name == "SKILL.md":
        contract_path = path.parent / "CONTRACT.md"
        if contract_path.exists():
            contract_issues = lint_contract_text(
                contract_path.read_text(encoding="utf-8")
            )
    return SkillMeta(
        name=str(meta.get("name") or path.stem),
        path=str(path.relative_to(root)).replace("\\", "/"),
        description=str(meta.get("description") or ""),
        triggers=_as_tuple(meta.get("triggers")),
        personas=_as_tuple(meta.get("personas")),
        category=str(meta.get("category") or "").strip().lower(),
        rule_count=len(_RULE_LINE_RE.findall(text)),
        contract_issues=contract_issues,
    )


def load_skills(root: Path) -> list[SkillMeta]:
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return []
    paths = sorted(skills_dir.glob("*.md")) + sorted(
        skills_dir.glob("*/SKILL.md")
    )
    paths = [p for p in paths if p.name not in _NON_SKILL_FILES]
    metas: list[SkillMeta] = []
    for path in paths:
        try:
            metas.append(load_skill(path, root))
        except (OSError, yaml.YAMLError) as exc:
            warnings.warn(f"Skipping unreadable skill {path}: {exc}", stacklevel=2)
    return metas


def lint_description(meta: SkillMeta) -> list[str]:
    """agentskills-style description lint for one skill."""
    issues: list[str] = []
    desc = meta.description.strip()
    if not meta.name.strip():
        issues.append("missing name")
    if len(desc) < MIN_DESCRIPTION_LEN:
        issues.append(f"description too short ({len(desc)} < {MIN_DESCRIPTION_LEN})")
    if not meta.triggers:
        issues.append("no triggers — skill is unreachable by routing")
    if desc and not (_USE_WHEN_RE.search(desc) or meta.triggers):
        issues.append("description lacks trigger phrasing ('Use when …')")
    return issues


def lint_rubric(meta: SkillMeta) -> list[str]:
    """Category rubric + contract checks (CCGS studio-tests adoption)."""
    issues: list[str] = []
    if meta.category:
        if meta.category not in KNOWN_CATEGORIES:
            issues.append(
                f"unknown category '{meta.category}' "
                f"(known: {sorted(KNOWN_CATEGORIES)})"
            )
        elif meta.category == "lord" and meta.rule_count < MIN_LORD_RULES:
            issues.append(
                f"lord skill has {meta.rule_count} rule lines "
                f"(min {MIN_LORD_RULES})"
            )
    issues.extend(meta.contract_issues)
    return issues


def lint_structure(root: Path) -> dict[str, list[str]]:
    """Canonical SKILL.md conventions (agent-skills spec).

    - dir-skill names are kebab-case
    - the skill file is the exact uppercase ``SKILL.md``
    - SKILL.md stays under 500 lines (progressive disclosure: detail goes
      in references/, not the always-loaded file)
    """
    issues: dict[str, list[str]] = {}
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return issues
    for d in sorted(skills_dir.iterdir()):
        if not d.is_dir() or d.name.startswith((".", "_")) or d.name in _STRUCT_EXEMPT:
            continue
        skill_files = [p for p in d.iterdir() if p.name.lower() == "skill.md"]
        exact = d / "SKILL.md"
        problems: list[str] = []
        if not _KEBAB_RE.match(d.name):
            problems.append(f"dir name '{d.name}' is not kebab-case")
        if skill_files and not any(p.name == "SKILL.md" for p in skill_files):
            problems.append("skill file must be named exactly 'SKILL.md' (uppercase)")
        if not skill_files and any(p.suffix == ".md" for p in d.iterdir()):
            problems.append("dir-skill missing SKILL.md")
        if exact.exists():
            try:
                n_lines = len(exact.read_text(encoding="utf-8").splitlines())
            except OSError:
                n_lines = 0
            if n_lines > SKILL_MAX_LINES:
                problems.append(
                    f"SKILL.md is {n_lines} lines (> {SKILL_MAX_LINES}) — "
                    "move detail into references/ (progressive disclosure)"
                )
        if problems:
            issues[d.name] = problems
    return issues


def _tokens(text: str) -> set[str]:
    return set(_WORD_RE.findall(text.lower()))


def detect_collisions(metas: list[SkillMeta]) -> list[dict[str, str]]:
    """Find skill pairs competing for the same trigger space.

    A collision = shared explicit trigger, or name-token overlap >= 0.6.
    Skills already carrying a negative trigger naming the rival are exempt.
    """
    namespaces = _namespace_prefixes(metas)
    collisions: list[dict[str, str]] = []
    for i, a in enumerate(metas):
        for b in metas[i + 1 :]:
            reason = _collision_reason(a, b, namespaces)
            if reason:
                collisions.append(
                    {"a": a.name, "b": b.name, "reason": reason}
                )
    return collisions


_NAMESPACE_MIN_MEMBERS = 4


def _namespace_prefixes(metas: list[SkillMeta]) -> set[str]:
    """Leading name tokens serving as ecosystem namespaces (bmad-*, oneirloom-*).

    A leading token shared by enough skills is an organizational prefix, not a
    functional descriptor: routing inside the family is disambiguated by the
    remaining tokens, so overlap on the prefix alone is not a collision.
    """
    counts: dict[str, int] = {}
    for meta in metas:
        if "-" in meta.name:
            first = meta.name.split("-", 1)[0]
            counts[first] = counts.get(first, 0) + 1
    return {t for t, n in counts.items() if n >= _NAMESPACE_MIN_MEMBERS}


def _collision_reason(
    a: SkillMeta, b: SkillMeta, namespaces: set[str] | None = None
) -> str:
    if _has_negative_trigger(a, b.name) or _has_negative_trigger(b, a.name):
        return ""
    name_tokens = _tokens(a.name) | _tokens(b.name)
    shared = {
        t
        for t in set(a.triggers) & set(b.triggers)
        if not _trivial_trigger(t, name_tokens)
    }
    if shared:
        return f"shared trigger: {sorted(shared)[0]}"
    ta = _tokens(a.name) - _FAMILY_TOKENS
    tb = _tokens(b.name) - _FAMILY_TOKENS
    a_first = a.name.split("-", 1)[0]
    b_first = b.name.split("-", 1)[0]
    if namespaces and a_first == b_first and a_first in namespaces:
        ta = ta - {a_first}
        tb = tb - {b_first}
    if ta and tb and len(ta & tb) / min(len(ta), len(tb)) >= _COLLISION_TOKEN_OVERLAP:
        return "name token overlap"
    return ""


def _trivial_trigger(trigger: str, name_tokens: set[str]) -> bool:
    """Single-word triggers that are name tokens (family namespace) or
    generic role/domain words carry no routing ambiguity."""
    if " " in trigger:
        return False
    return trigger.lower() in name_tokens or trigger.lower() in _GENERIC_TOKENS


def _has_negative_trigger(meta: SkillMeta, rival: str) -> bool:
    desc = meta.description
    return bool(_NEGATIVE_RE.search(desc)) and rival in desc


def generate_index(metas: list[SkillMeta]) -> dict[str, Any]:
    """Generated manifest — discovery tools read this, not frontmatters."""
    return {
        "generated": True,
        "count": len(metas),
        "skills": [
            {
                "name": m.name,
                "path": m.path,
                "description": m.description,
                "triggers": list(m.triggers),
                "personas": list(m.personas),
            }
            for m in metas
        ],
    }


def write_index(root: Path, metas: list[SkillMeta]) -> Path:
    index_path = root / "skills" / "index.json"
    index_path.write_text(
        json.dumps(generate_index(metas), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return index_path


def run_lint(root: Path, write: bool = False) -> dict[str, Any]:
    """Full lint report: per-skill issues + collisions + optional index."""
    metas = load_skills(root)
    issue_map = {
        m.name: lint_description(m) + lint_rubric(m) for m in metas
    }
    issue_map = {k: v for k, v in issue_map.items() if v}
    collisions = detect_collisions(metas)
    structure = lint_structure(root)
    index_path = str(write_index(root, metas)) if write else ""
    return {
        # Collisions are informational (heuristic trigger-overlap warnings) —
        # they surface in the report but do not fail the lint, matching docs.
        "ok": not issue_map and not structure,
        "skills": len(metas),
        "issues": issue_map,
        "collisions": collisions,
        "structure": structure,
        "index": index_path,
    }
