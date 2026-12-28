#!/usr/bin/env python3
"""File/tree scanning for the code-slop detector: waivers, walking, reports."""
from __future__ import annotations

import ast
import re
import tokenize
from io import BytesIO
from pathlib import Path

from runtime.codeslop.detector import (
    WAIVE_PREFIX,
    _CodeVisitor,
    scan_prose_lines,
    translating_comments,
)
from runtime.codeslop.models import SlopFinding, SlopKind, SlopReport, SlopTier

#: print() is CLI/scripts surface only — everywhere else it is FINISH slop.
_PRINT_ALLOWED_PARTS = {"scripts", "cli", "aizee_cli.py", "conftest.py"}

_SKIP_DIRS = {
    ".git", ".venv", "venv", "__pycache__", "node_modules", ".task",
    "dist", "build", ".mypy_cache", ".pytest_cache", ".ruff_cache",
}

_WAIVE_RE = re.compile(re.escape(WAIVE_PREFIX) + r"([a-z0-9\-]+)", re.IGNORECASE)


def _waivers_by_line(source: str) -> dict[int, set[str]]:
    """Map line number -> waived rule ids declared on that line."""
    waivers: dict[int, set[str]] = {}
    for lineno, line in enumerate(source.splitlines(), start=1):
        for match in _WAIVE_RE.finditer(line):
            waivers.setdefault(lineno, set()).add(match.group(1).lower())
    return waivers


def waivers_near(waivers: dict[int, set[str]], lineno: int, radius: int = 2) -> set[str]:
    """Waivers declared on the finding line or within ``radius`` lines above."""
    found: set[str] = set()
    for line in range(max(1, lineno - radius), lineno + 1):
        found |= waivers.get(line, set())
    return found


def _docstring_lines(tree: ast.Module) -> list[tuple[int, str]]:
    fragments: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            doc = ast.get_docstring(node, clean=False)
            if doc and node.body and isinstance(node.body[0], ast.Expr):
                start = node.body[0].lineno
                for offset, line in enumerate(doc.splitlines()):
                    fragments.append((start + offset, line))
    return fragments


def _comment_lines(source: str) -> list[tuple[int, str]]:
    fragments: list[tuple[int, str]] = []
    try:
        tokens = list(tokenize.tokenize(BytesIO(source.encode("utf-8")).readline))
    except (tokenize.TokenError, SyntaxError, UnicodeDecodeError, IndentationError):
        return fragments
    for tok in tokens:
        if tok.type == tokenize.COMMENT:
            fragments.append((tok.start[0], tok.string.lstrip("#").strip()))
    return fragments


def scan_python_source(source: str, path: str) -> list[SlopFinding]:
    """Scan one Python source string; unparseable input yields no findings."""
    findings: list[SlopFinding] = []
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return findings
    lines = source.splitlines()
    visitor = _CodeVisitor(path, lines)
    visitor.visit(tree)
    waivers = _waivers_by_line(source)

    for lineno, rule_id, tier, evidence, suggestion in visitor.findings:
        # FLOOR is never waivable — it marks objectively broken code, matching
        # design_slop_verifier's floor/reflex/finish contract.
        waived = tier is not SlopTier.FLOOR and rule_id in waivers_near(waivers, lineno)
        findings.append(
            SlopFinding(
                rule_id=rule_id, tier=tier, kind=SlopKind.CODE, path=path,
                line=lineno, evidence=evidence, suggestion=suggestion, waived=waived,
            )
        )

    prose_fragments = _docstring_lines(tree) + _comment_lines(source)
    for hit in scan_prose_lines(prose_fragments):
        waived = hit.rule_id in waivers_near(waivers, hit.line)
        findings.append(
            SlopFinding(
                rule_id=hit.rule_id, tier=_prose_tier(hit.rule_id), kind=SlopKind.PROSE,
                path=path, line=hit.line, evidence=hit.evidence,
                suggestion=hit.suggestion, waived=waived,
            )
        )
    for hit in translating_comments(source):
        waived = hit.rule_id in waivers_near(waivers, hit.line)
        findings.append(
            SlopFinding(
                rule_id=hit.rule_id, tier=SlopTier.REFLEX, kind=SlopKind.PROSE,
                path=path, line=hit.line, evidence=hit.evidence,
                suggestion=hit.suggestion, waived=waived,
            )
        )

    if "print(" in source and not any(part in path for part in _PRINT_ALLOWED_PARTS):
        for lineno, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("print(") or stripped.startswith("print ("):
                waived = "print-in-prod" in waivers_near(waivers, lineno)
                findings.append(
                    SlopFinding(
                        rule_id="print-in-prod", tier=SlopTier.FINISH, kind=SlopKind.CODE,
                        path=path, line=lineno, evidence=stripped[:60],
                        suggestion="print() is CLI/scripts surface — use structured "
                        "logging in library and runtime code.",
                        waived=waived,
                    )
                )
    return findings


def _prose_tier(rule_id: str) -> SlopTier:
    if rule_id in {"flag-words", "this-module-provides"}:
        return SlopTier.REFLEX
    return SlopTier.FINISH


def scan_markdown_source(source: str, path: str) -> list[SlopFinding]:
    """Prose rules over a markdown document; code fences and tables excluded."""
    findings: list[SlopFinding] = []
    waivers = _waivers_by_line(source)
    fragments: list[tuple[int, str]] = []
    in_fence = False
    for lineno, line in enumerate(source.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or stripped.startswith(("|", "---")):
            continue
        fragments.append((lineno, line))
    for hit in scan_prose_lines(fragments):
        waived = hit.rule_id in waivers_near(waivers, hit.line)
        findings.append(
            SlopFinding(
                rule_id=hit.rule_id, tier=_prose_tier(hit.rule_id), kind=SlopKind.PROSE,
                path=path, line=hit.line, evidence=hit.evidence,
                suggestion=hit.suggestion, waived=waived,
            )
        )
    return findings


def iter_scan_files(root: Path) -> tuple[list[Path], int]:
    """Collect scannable files under root; returns (files, skipped_dirs_count)."""
    files: list[Path] = []
    skipped = 0
    if root.is_file():
        return [root], 0
    for candidate in sorted(root.rglob("*")):
        if any(part in _SKIP_DIRS for part in candidate.parts):
            continue
        if not candidate.is_file():
            continue
        if candidate.suffix in {".py", ".md"}:
            files.append(candidate)
        else:
            skipped += 1
    return files, skipped


def scan_path(root: Path, project_root: Path | None = None) -> SlopReport:
    """Scan a file or directory tree into a SlopReport."""
    report = SlopReport()
    files, skipped = iter_scan_files(root)
    report.files_skipped = skipped
    for path in files:
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            report.files_skipped += 1
            continue
        try:
            display = str(path.relative_to(project_root)) if project_root else str(path)
        except ValueError:
            display = str(path)
        report.files_scanned += 1
        if path.suffix == ".py":
            report.findings.extend(scan_python_source(source, display))
        elif path.suffix == ".md":
            report.findings.extend(scan_markdown_source(source, display))
    return report


def format_report(report: SlopReport) -> str:
    """Human-readable report text."""
    counts = report.counts_by_tier()
    lines = [
        f"scanned {report.files_scanned} files "
        f"(floor={counts['floor']} reflex={counts['reflex']} finish={counts['finish']})",
    ]
    for finding in sorted(report.findings, key=lambda f: (f.path, f.line)):
        mark = "WAIVED" if finding.waived else finding.tier.value.upper()
        lines.append(
            f"  [{mark}] {finding.path}:{finding.line} {finding.rule_id}: "
            f"{finding.evidence} -> {finding.suggestion}"
        )
    verdict = "PASS" if report.passes_floor else "FAIL"
    lines.append(f"floor gate: {verdict}")
    return "\n".join(lines)
