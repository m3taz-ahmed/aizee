#!/usr/bin/env python3
"""Mechanical enforcement of banned patterns — the doctrine as a scanner.

Ported from the bittersecurity/decepticon study (``.semgrep/decepticon-rules.yml``):
banned patterns die faster when a machine enforces them than when a reviewer
remembers them. The original is a semgrep ruleset; this extraction is a
dependency-free AST+regex scanner so aiZee can run it in its own harness
without a semgrep install.

Rules (ids stable for waivers):

- ``shell-true`` — ``subprocess.*(shell=True)`` / ``os.system`` / ``os.popen``
  is a command-injection vector outside explicitly allowlisted paths. The
  allowlist exists for modules whose entire point is running the operator's
  shell string (e.g. the proof runner).
- ``blanket-type-ignore`` — ``# type: ignore`` / ``# pyright: ignore`` without
  a rule code disables every check on the line; scoped suppressions keep
  unrelated future errors visible.
- ``weak-hash`` — md5/sha1 without ``usedforsecurity=False``; the explicit
  flag documents non-cryptographic intent at the call site.
- ``verify-false`` — ``verify=False`` disables TLS certificate validation
  (CWE-295) outside allowlisted probe tooling.
- ``assert-in-prod`` — ``python -O`` strips assertions; production-path code
  must use explicit ``raise`` for runtime contract checks.
- ``hardcoded-secret`` — configurable secret literals must never ship.

Inline waiver: ``# guard-waive:<rule-id> <reason>`` on or near the line.
Unlike slop waivers there is no tiering here — every waiver is on the
record and auditable, which is what makes them acceptable.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

WAIVE_PREFIX = "guard-waive:"


@dataclass(frozen=True)
class GuardViolation:
    """One banned-pattern hit."""

    rule_id: str
    path: str
    line: int
    evidence: str
    suggestion: str
    waived: bool = False


@dataclass
class GuardReport:
    """Aggregated scan result."""

    violations: list[GuardViolation] = field(default_factory=list)
    files_scanned: int = 0

    def active(self) -> list[GuardViolation]:
        return [v for v in self.violations if not v.waived]

    @property
    def passes(self) -> bool:
        return not self.active()

    def counts_by_rule(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for violation in self.active():
            counts[violation.rule_id] = counts.get(violation.rule_id, 0) + 1
        return counts


_SUGGESTIONS = {
    "shell-true": "build the argv list explicitly — shell=True is a command-injection vector",
    "blanket-type-ignore": "scope the suppression: # type: ignore[<code>] — blanket ignores hide future errors",
    "weak-hash": "pass usedforsecurity=False explicitly, or use sha256",
    "verify-false": "never disable TLS verification outside allowlisted probe tooling (CWE-295)",
    "assert-in-prod": "python -O strips assertions — use explicit `if ... raise` for runtime checks",
    "hardcoded-secret": "secrets must come from the environment or keyring, never literals",
}

_WAIVE_RE = re.compile(re.escape(WAIVE_PREFIX) + r"([a-z0-9\-]+)", re.IGNORECASE)
_TYPE_IGNORE_RE = re.compile(r"^\s*(type:\s*ignore|pyright:\s*ignore)(?![\[(])")


def _comment_lines(source: str) -> list[tuple[int, str]]:
    """Real comments only, via tokenize — a type-ignore inside a docstring is
    documentation, not a suppression."""
    import io
    import tokenize

    found: list[tuple[int, str]] = []
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for token in tokens:
            if token.type == tokenize.COMMENT:
                found.append((token.start[0], token.string.lstrip("#").strip()))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return found
    return found

_SUBPROCESS_FUNCS = {"run", "call", "check_output", "check_call", "Popen"}


def _waivers_by_line(source: str) -> dict[int, set[str]]:
    waivers: dict[int, set[str]] = {}
    for lineno, line in enumerate(source.splitlines(), start=1):
        for match in _WAIVE_RE.finditer(line):
            waivers.setdefault(lineno, set()).add(match.group(1).lower())
    return waivers


def _waived(waivers: dict[int, set[str]], rule_id: str, lineno: int, radius: int = 2) -> bool:
    for line in range(max(1, lineno - radius), lineno + 1):
        if rule_id in waivers.get(line, set()):
            return True
    return False


def _is_subprocess_call(node: ast.Call) -> bool:
    """True for subprocess.run/Popen-style calls."""
    func = node.func
    if not isinstance(func, ast.Attribute):
        return False
    base = func.value
    return isinstance(base, ast.Name) and base.id == "subprocess" and func.attr in _SUBPROCESS_FUNCS


def _is_os_shell_call(node: ast.Call) -> bool:
    """True for os.system/os.popen — inherently shell, no keyword needed."""
    func = node.func
    return (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id == "os"
        and func.attr in {"system", "popen"}
    )


def _has_shell_true(node: ast.Call) -> bool:
    for keyword in node.keywords:
        if (
            keyword.arg == "shell"
            and isinstance(keyword.value, ast.Constant)
            and keyword.value.value is True
        ):
            return True
    return False


def _is_hash_call(node: ast.Call) -> str | None:
    func = node.func
    if (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id == "hashlib"
        and func.attr in {"md5", "sha1"}
    ):
        return func.attr
    return None


def _has_usedforsecurity_false(node: ast.Call) -> bool:
    for keyword in node.keywords:
        if (
            keyword.arg == "usedforsecurity"
            and isinstance(keyword.value, ast.Constant)
            and keyword.value.value is False
        ):
            return True
    return False


def _has_verify_false(node: ast.Call) -> bool:
    for keyword in node.keywords:
        if (
            keyword.arg == "verify"
            and isinstance(keyword.value, ast.Constant)
            and keyword.value.value is False
        ):
            return True
    return False


@dataclass(frozen=True)
class GuardConfig:
    """Path-policy for one scan.

    ``shell_allowlist``/``verify_allowlist`` — path fragments where the rule
    does not apply (the module's entire job is the flagged behavior).
    ``assert_include`` — path fragments counting as production for the
    assert rule; tests are always excluded. ``secret_literals`` — literals
    that must never appear.
    """

    shell_allowlist: tuple[str, ...] = ()
    verify_allowlist: tuple[str, ...] = ()
    test_path_markers: tuple[str, ...] = ("tests/", "test_", "/tests\\", "\\tests\\", "conftest")
    secret_literals: tuple[str, ...] = ()


DEFAULT_CONFIG = GuardConfig()


def scan_python_source(
    source: str, path: str, config: GuardConfig = DEFAULT_CONFIG
) -> list[GuardViolation]:
    """Scan one Python source string for banned patterns."""
    violations: list[GuardViolation] = []
    waivers = _waivers_by_line(source)

    def add(rule_id: str, lineno: int, evidence: str) -> None:
        violations.append(
            GuardViolation(
                rule_id=rule_id,
                path=path,
                line=lineno,
                evidence=evidence,
                suggestion=_SUGGESTIONS[rule_id],
                waived=_waived(waivers, rule_id, lineno),
            )
        )

    # comment-level rules use tokenize output — strings never count as comments
    for lineno, comment in _comment_lines(source):
        if _TYPE_IGNORE_RE.search(comment):
            add("blanket-type-ignore", lineno, f"# {comment}"[:80])
    # secret literals are line-level: a literal in a string IS the violation
    for lineno, line in enumerate(source.splitlines(), start=1):
        for literal in config.secret_literals:
            if literal and literal in line:
                add("hardcoded-secret", lineno, "secret literal present")

    # AST-level rules
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return violations

    in_shell_allowlist = any(fragment in path for fragment in config.shell_allowlist)
    in_verify_allowlist = any(fragment in path for fragment in config.verify_allowlist)
    is_test = any(marker in path for marker in config.test_path_markers)

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if not in_shell_allowlist and _is_os_shell_call(node):
                func = node.func
                name = func.attr if isinstance(func, ast.Attribute) else "?"
                add("shell-true", node.lineno, f"os.{name}(...)")
            elif not in_shell_allowlist and _is_subprocess_call(node) and _has_shell_true(node):
                func = node.func
                name = func.attr if isinstance(func, ast.Attribute) else "?"
                add("shell-true", node.lineno, f"{name}(..., shell=True)")
            if _is_hash_call(node) and not _has_usedforsecurity_false(node):
                add("weak-hash", node.lineno, f"hashlib.{_is_hash_call(node)}(...) without usedforsecurity=False")
            if not in_verify_allowlist and _has_verify_false(node):
                add("verify-false", node.lineno, "verify=False")
        elif isinstance(node, ast.Assert) and not is_test:
            add("assert-in-prod", node.lineno, "assert in production-path code")
    return violations


_SKIP_DIRS = {
    ".git", ".venv", "venv", "__pycache__", "node_modules", ".task",
    "dist", "build", ".mypy_cache", ".pytest_cache", ".ruff_cache",
}


def scan_path(
    root: Path, project_root: Path | None = None, config: GuardConfig = DEFAULT_CONFIG
) -> GuardReport:
    """Scan a file or tree for banned patterns."""
    report = GuardReport()
    if root.is_file():
        files = [root]
    else:
        files = [
            candidate
            for candidate in sorted(root.rglob("*.py"))
            if candidate.is_file() and not any(part in _SKIP_DIRS for part in candidate.parts)
        ]
    for path in files:
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        try:
            display = str(path.relative_to(project_root)) if project_root else str(path)
        except ValueError:
            display = str(path)
        report.files_scanned += 1
        report.violations.extend(scan_python_source(source, display, config))
    return report


def format_report(report: GuardReport) -> str:
    """Human-readable report."""
    counts = report.counts_by_rule()
    lines = [f"scanned {report.files_scanned} files — {len(report.active())} active violation(s)"]
    for violation in sorted(report.violations, key=lambda v: (v.path, v.line)):
        mark = "WAIVED" if violation.waived else "VIOLATION"
        lines.append(
            f"  [{mark}] {violation.path}:{violation.line} {violation.rule_id}: "
            f"{violation.evidence} -> {violation.suggestion}"
        )
    if counts:
        summary = ", ".join(f"{rule}={count}" for rule, count in sorted(counts.items()))
        lines.append(f"active by rule: {summary}")
    lines.append(f"guard gate: {'PASS' if report.passes else 'FAIL'}")
    return "\n".join(lines)
