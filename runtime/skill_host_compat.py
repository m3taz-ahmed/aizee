"""Skill host-compat lint (affaan-m/ECC validate-skill-host-compat adoption).

Skills are emitted to multiple harnesses (``aizee skill install``,
``skill link --pack``). A skill that hardcodes one harness's surface —
``.claude/`` paths, ``mcp__server__tool`` call syntax, ``$ARGUMENTS``
interpolation, or foreign frontmatter keys like ``allowed-tools`` —
silently breaks on other hosts. This linter flags those constructs before
export.

Severity model (ECC parity): foreign frontmatter keys are errors — they
declare capabilities the host may misparse; body markers are warnings —
prose references are often legitimate documentation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)

# Frontmatter keys that only make sense inside one harness's agent/spec
# file format — an error because hosts may misparsed them.
_FOREIGN_FM_KEYS: dict[str, str] = {
    "tools": "Claude/Codex agent-file key — declare capabilities in prose instead",
    "model": "Claude agent-file key — model tiers are harness config, not skill data",
    "permission-mode": "Claude Code settings key",
    "mode": "Codex agent-file key",
    "sandbox": "Codex agent-file key",
    "argument-hint": "Claude slash-command key",
    "disable-model-invocation": "Claude plugin key",
}

# Body markers: regex -> (harness surface, note). Kept conservative —
# these only fire on literal surface references, not on the harness name
# in prose (e.g. "claude" alone never matches).
_BODY_MARKERS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"\.claude/"), "claude", ".claude/ path — harness-private dir"),
    (re.compile(r"~/.claude"), "claude", "~/.claude path — harness-private dir"),
    (re.compile(r"\bCLAUDE\.md\b"), "claude", "CLAUDE.md — Claude-only context file"),
    (
        re.compile(r"mcp__[A-Za-z0-9_-]+__"),
        "claude",
        "mcp__<server>__<tool> syntax — Claude tool-call format",
    ),
    (re.compile(r"\.cursor/"), "cursor", ".cursor/ path — harness-private dir"),
    (re.compile(r"\b\.mdc\b"), "cursor", ".mdc — Cursor rules extension"),
    (re.compile(r"\.codex/"), "codex", ".codex/ path — harness-private dir"),
    (re.compile(r"\bCODEX\.md\b"), "codex", "CODEX.md — Codex-only context file"),
    (
        re.compile(r"\$ARGUMENTS"),
        "claude",
        "$ARGUMENTS — Claude slash-command interpolation",
    ),
    (re.compile(r"\.gemini/|\bGEMINI\.md\b"), "gemini", "Gemini CLI surface"),
    (re.compile(r"\.windsurf/|\bWINDSURF"), "windsurf", "Windsurf surface"),
)


@dataclass(frozen=True)
class CompatFinding:
    skill: str
    level: str  # "error" | "warning"
    rule: str
    message: str
    line: int = 0
    excerpt: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "skill": self.skill,
            "level": self.level,
            "rule": self.rule,
            "message": self.message,
            "line": self.line,
            "excerpt": self.excerpt[:120],
        }


@dataclass
class CompatReport:
    ok: bool = True
    skills: int = 0
    errors: int = 0
    warnings: int = 0
    findings: list[CompatFinding] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "skills": self.skills,
            "errors": self.errors,
            "warnings": self.warnings,
            "findings": [f.to_dict() for f in self.findings],
        }


def scan_text(text: str, skill: str) -> list[CompatFinding]:
    """Scan one skill file's text for harness-specific constructs."""
    findings: list[CompatFinding] = []
    match = _FRONTMATTER_RE.match(text)
    if match:
        try:
            data = yaml.safe_load(match.group(1)) or {}
        except yaml.YAMLError:
            data = {}
        if isinstance(data, dict):
            for key in data:
                k = str(key)
                if k in _FOREIGN_FM_KEYS:
                    findings.append(
                        CompatFinding(
                            skill=skill,
                            level="error",
                            rule="foreign-frontmatter",
                            message=f"frontmatter key '{k}': {_FOREIGN_FM_KEYS[k]}",
                        )
                    )
    body_start = text[: match.end()] if match else ""
    body = text[len(body_start) :] if match else text
    for lineno, line in enumerate(body.splitlines(), start=1):
        if line.lstrip().startswith(("name:", "description:", "triggers:")):
            continue
        for rx, harness, note in _BODY_MARKERS:
            m = rx.search(line)
            if m:
                findings.append(
                    CompatFinding(
                        skill=skill,
                        level="warning",
                        rule=f"harness:{harness}",
                        message=note,
                        line=lineno,
                        excerpt=line.strip(),
                    )
                )
    return findings


def scan_skills(root: Path, names: list[str] | None = None) -> CompatReport:
    """Scan every skill under <root>/skills (or a name subset)."""
    root = Path(root)
    skills_dir = root / "skills"
    report = CompatReport()
    if not skills_dir.is_dir():
        return report
    wanted = {n.lower() for n in names} if names else None

    def _scan_file(name: str, path: Path) -> None:
        if wanted is not None and name.lower() not in wanted:
            return
        report.skills += 1
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            report.findings.append(
                CompatFinding(
                    skill=name, level="error", rule="io", message=str(exc)
                )
            )
            return
        report.findings.extend(scan_text(text, name))

    for f in sorted(skills_dir.glob("*.md")):
        if f.name.lower() in {"readme.md", "index.json"}:
            continue
        _scan_file(f.stem, f)
    for d in sorted(skills_dir.iterdir()):
        if d.is_dir() and (d / "SKILL.md").exists():
            _scan_file(d.name, d / "SKILL.md")
    report.errors = sum(1 for f in report.findings if f.level == "error")
    report.warnings = sum(1 for f in report.findings if f.level == "warning")
    report.ok = report.errors == 0
    return report
