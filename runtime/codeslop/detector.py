#!/usr/bin/env python3
"""AI-slop detector for Python code and prose — deterministic, model-free.

Ported from the bittersecurity/decepticon study (``docs/QUALITY_BAR.md``):
the AI-slop signature catalog that project closes PRs over, rebuilt as an
AST+text scanner in the spirit of ``runtime/design_slop_verifier.py``
(which covers HTML/CSS only — this one covers code and prose).

Tier semantics mirror the design verifier:

- ``FLOOR`` — never ship. Objective defects: bare ``except:``, swallow-and-
  continue handlers, mutable default arguments, wildcard imports, suppressed
  return values. Not waivable.
- ``REFLEX`` — the defaults an unguided model reaches for: speculative
  ``**kwargs``, log-and-reraise wrappers, boolean-return if/else ladders,
  vague test names, dict-build-return instead of dataclasses, flag-word
  prose ("leverage", "robust", "comprehensive", "seamless"), docstrings
  that restate the signature, comments that translate the next line into
  English. Waivable on the record with ``# slop-waive:<rule-id> <reason>``.
- ``FINISH`` — craft advisories: em-dash salad, "ensuring optimal
  performance" endings, ``print()`` outside CLI/scripts surfaces.
"""
from __future__ import annotations

import ast
import re
import tokenize
from dataclasses import dataclass
from io import BytesIO

from runtime.codeslop.models import SlopTier

WAIVE_PREFIX = "slop-waive:"

# ---------------------------------------------------------------------------
# Prose rule catalog
# ---------------------------------------------------------------------------

_FLAG_WORDS = re.compile(
    r"\b(leverage[sd]?|robustly|comprehensively|seamlessly|elegantly|utilize[sd]?|"
    r"robust\s+\w+\s+handling|comprehensive\s+\w+)\b",
    re.IGNORECASE,
)
_THIS_PROVIDES = re.compile(
    r"^\s*(this\s+(module|function|class|file)\s+(provides|is responsible for|handles))",
    re.IGNORECASE,
)
_OPTIMAL_ENDING = re.compile(
    r"(ensuring|for|to\s+ensure)\s+(optimal|maximum|peak)\s+(performance|efficiency)\b",
    re.IGNORECASE,
)
_EMDASH = "—"


@dataclass(frozen=True)
class ProseHit:
    line: int
    rule_id: str
    evidence: str
    suggestion: str


def scan_prose_lines(lines: list[tuple[int, str]]) -> list[ProseHit]:
    """Scan ``(lineno, text)`` prose fragments for slop signatures."""
    hits: list[ProseHit] = []
    for lineno, text in lines:
        stripped = text.strip()
        if not stripped:
            continue
        if stripped.count(_EMDASH) >= 3:
            hits.append(
                ProseHit(
                    lineno,
                    "em-dash-salad",
                    stripped[:80],
                    "Use plain prose. One em-dash per paragraph is fine; a chain is slop.",
                )
            )
        match = _FLAG_WORDS.search(stripped)
        if match:
            hits.append(
                ProseHit(
                    lineno,
                    "flag-words",
                    match.group(0),
                    "Name what the code does instead of decorating it "
                    "(leverage/robust/comprehensive/seamless are flag words).",
                )
            )
        if _THIS_PROVIDES.search(stripped):
            hits.append(
                ProseHit(
                    lineno,
                    "this-module-provides",
                    stripped[:80],
                    "Delete. The signature already says what it is — say why.",
                )
            )
        if _OPTIMAL_ENDING.search(stripped):
            hits.append(
                ProseHit(
                    lineno,
                    "optimal-performance-ending",
                    stripped[-60:],
                    "Delete the closing performance flourish.",
                )
            )
    return hits


_COMMENT_STOPWORDS = frozenset(
    {"the", "and", "for", "with", "this", "that", "from", "into", "then", "here"}
)


def translating_comments(source: str) -> list[ProseHit]:
    """Comments that restate the very next code line in English.

    ``# increment the counter`` above ``counter += 1`` translates code into
    prose — the canonical comment slop. Bidirectional heuristic: the comment
    is short, digit-free, carries no semantic markers (``why``/``because``/
    ``workaround`` …), and at least one content word is shared with the code
    line in BOTH directions (a comment content word overlaps a code token,
    and a code identifier overlaps the comment) — so genuinely explanatory
    comments with information the line does not carry survive.
    """
    hits: list[ProseHit] = []
    try:
        tokens = list(tokenize.tokenize(BytesIO(source.encode("utf-8")).readline))
    except (tokenize.TokenError, SyntaxError, UnicodeDecodeError):
        return hits
    lines = source.splitlines()
    semantic_markers = re.compile(
        r"\b(why|because|workaround|hack|bug|fixme|todo|note|warning|careful|legacy|upstream)\b",
        re.IGNORECASE,
    )
    for tok in tokens:
        if tok.type != tokenize.COMMENT:
            continue
        comment = tok.string.lstrip("#").strip()
        if not comment or semantic_markers.search(comment):
            continue
        if re.search(r"\d", comment):
            continue
        all_words = re.findall(r"[A-Za-z]{2,}", comment.lower())
        if not 2 <= len(all_words) <= 7:
            continue
        content_words = [w for w in all_words if w not in _COMMENT_STOPWORDS and len(w) >= 3]
        if not content_words:
            continue
        lineno = tok.start[0]
        nxt = ""
        for following in lines[lineno:]:
            if following.strip():
                nxt = following
                break
        if not nxt:
            continue
        code_tokens = set(re.findall(r"[A-Za-z]{2,}", nxt.lower()))
        if not code_tokens:
            continue
        overlap = any(
            word in token or token in word
            for word in content_words
            for token in code_tokens
        )
        code_in_comment = any(token in comment.lower() for token in code_tokens)
        if overlap and code_in_comment:
            hits.append(
                ProseHit(
                    lineno,
                    "translating-comment",
                    comment[:80],
                    "Delete — the comment restates the next line in English.",
                )
            )
    return hits


# ---------------------------------------------------------------------------
# AST code rules
# ---------------------------------------------------------------------------

_VAGUE_TEST_NAMES = re.compile(
    r"^test_(works|happy_path|basic|basic_functionality|function_works|it_works|success)$"
)
_VAGUE_VARS = {"data", "info", "obj", "item", "result"}


def _is_pass_only(body: list[ast.stmt]) -> bool:
    return len(body) == 1 and isinstance(body[0], ast.Pass)


def _is_none_assign_only(body: list[ast.stmt]) -> bool:
    """``except Exception: result = None`` — silent failure on a load-bearing call."""
    if len(body) != 1:
        return False
    stmt = body[0]
    if not isinstance(stmt, ast.Assign):
        return False
    return isinstance(stmt.value, ast.Constant) and stmt.value.value is None


def _is_log_reraise_only(body: list[ast.stmt]) -> bool:
    """Except block that only logs then bare-raises — defensive wrapper slop."""
    if len(body) != 2:
        return False
    first, second = body
    if not isinstance(second, ast.Raise) or second.exc is not None:
        return False
    if not isinstance(first, ast.Expr) or not isinstance(first.value, ast.Call):
        return False
    func = first.value.func
    name = ""
    if isinstance(func, ast.Attribute):
        name = func.attr
    elif isinstance(func, ast.Name):
        name = func.id
    return name in {"debug", "info", "warning", "error", "exception", "critical", "log"}


def _constant_default(node: ast.expr) -> bool:
    """True for ``[]``/``{}``/``set()`` mutable default expressions."""
    if isinstance(node, (ast.List, ast.Dict, ast.Set)):
        return True
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"list", "dict", "set"}
    )


class _CodeVisitor(ast.NodeVisitor):
    """Collects AST-detectable slop findings for one module."""

    def __init__(self, path: str, lines: list[str]) -> None:
        self.path = path
        self.lines = lines
        self.findings: list[tuple[int, str, SlopTier, str, str]] = []

    def add(self, node: ast.AST, rule_id: str, tier: SlopTier, evidence: str, suggestion: str) -> None:
        lineno = getattr(node, "lineno", 0)
        self.findings.append((lineno, rule_id, tier, evidence, suggestion))

    # -- exception handling -------------------------------------------------
    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.type is None:
            self.add(
                node, "bare-except", SlopTier.FLOOR, "bare except:",
                "Catch the specific exception class — bare except swallows "
                "KeyboardInterrupt and SystemExit.",
            )
        elif _is_pass_only(node.body):
            self.add(
                node, "except-pass", SlopTier.FLOOR, "except ...: pass",
                "The exception is what you say it is — handle it meaningfully "
                "or let it propagate.",
            )
        elif _is_none_assign_only(node.body):
            self.add(
                node, "except-silent-none", SlopTier.FLOOR, "except ...: x = None",
                "Swallow-then-continue hides a load-bearing failure — raise a "
                "domain error with `raise ... from exc`.",
            )
        elif _is_log_reraise_only(node.body):
            self.add(
                node, "log-reraise-wrapper", SlopTier.REFLEX, "except: log; raise",
                "Let exceptions propagate — log at the boundary, not at each step.",
            )
        self.generic_visit(node)

    # -- function definitions ------------------------------------------------
    def _check_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        args = node.args
        for default in list(args.defaults) + list(args.kw_defaults):
            if default is not None and _constant_default(default):
                self.add(
                    node, "mutable-default", SlopTier.FLOOR,
                    f"def {node.name}(...=mutable)",
                    "Mutable defaults are shared across calls — use None and "
                    "build inside.",
                )
                break
        if args.kwarg is not None and args.kwarg.arg in {"kwargs", "kw"}:
            body_names = {
                n.id for n in ast.walk(node) if isinstance(n, ast.Name)
            } | {
                n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)
            }
            if "kwargs" not in body_names and "kw" not in body_names:
                self.add(
                    node, "speculative-kwargs", SlopTier.REFLEX,
                    f"def {node.name}(..., **kwargs) never used",
                    "Remove — add the parameter when the second caller arrives.",
                )
        if _VAGUE_TEST_NAMES.match(node.name):
            self.add(
                node, "vague-test-name", SlopTier.REFLEX, node.name,
                "The test name must describe the behavior, not the function.",
            )

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._check_function(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._check_function(node)
        self.generic_visit(node)

    # -- imports ---------------------------------------------------------------
    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if any(alias.name == "*" for alias in node.names):
            self.add(
                node, "wildcard-import", SlopTier.FLOOR,
                f"from {node.module or ''} import *",
                "Explicit imports — wildcard imports an unknown surface.",
            )
        self.generic_visit(node)

    # -- boolean return ladders --------------------------------------------------
    def visit_If(self, node: ast.If) -> None:
        if (
            len(node.body) == 1
            and isinstance(node.body[0], ast.Return)
            and isinstance(node.body[0].value, ast.Constant)
            and node.body[0].value.value is True
            and len(node.orelse) == 1
            and isinstance(node.orelse[0], ast.Return)
            and isinstance(node.orelse[0].value, ast.Constant)
            and node.orelse[0].value.value is False
        ):
            self.add(
                node, "boolean-return-ladder", SlopTier.REFLEX,
                "if cond: return True / else: return False",
                "`return cond` — or `return bool(cond)` when the type matters.",
            )
        self.generic_visit(node)

    # -- suppressed returns / vague vars / dict-build ----------------------------
    def visit_Assign(self, node: ast.Assign) -> None:
        if (
            len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "_"
            and isinstance(node.value, ast.Call)
        ):
            self.add(
                node, "suppressed-return", SlopTier.FLOOR, "_ = call()",
                "Use the value or do not call it — a suppressed return hides "
                "a load-bearing result.",
            )
        elif (
            len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in _VAGUE_VARS
            and isinstance(node.value, ast.Call)
        ):
            self.add(
                node, "vague-variable", SlopTier.REFLEX,
                f"{node.targets[0].id} = ...",
                "Rename to describe the thing — data/result/item say nothing.",
            )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if (
            isinstance(node.func, ast.Attribute)
            and node.func.attr == "assert_called_with"
        ):
            self.add(
                node, "assert-mock-shape", SlopTier.REFLEX,
                "mock.assert_called_with(...)",
                "Assert the observable outcome, not the call shape of a mock.",
            )
        self.generic_visit(node)
