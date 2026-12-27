#!/usr/bin/env python3
"""Mutation testing for Python — a check that never fails proves nothing.

Ported from 100x ``lib/mutate.mjs`` doctrine, rebuilt on ``ast`` instead of
a hand-rolled tokenizer: the mutations understand Python structurally, so
strings, comments and formatting are never touched.

One small defect at a time is planted in a copy of the covered code; the
row's own command runs on each. A defect nobody noticed is a *survivor*:
either the check misses it, or the edit changes nothing observable (an
equivalent mutant) — only a reader can tell which, so every survivor is
listed. Timeouts count as caught but never toward the ``--min`` floor, so
a check cannot meet the floor by hanging.

What a score cannot show: it is about the defects planted, never the ones
not planted. One edit at a time, from a fixed list of kinds — a defect
that needs two edits, or a kind not on the list, is not measured.
"""

from __future__ import annotations

import ast
import logging
import random
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from runtime.verifyledger.engine import VerifyLedger, verdict_of
from runtime.verifyledger.models import SKIP_DIRS, LedgerRow
from runtime.verifyledger.store import append_history, red_file, write_red_run

_logger = logging.getLogger(__name__)

DEFAULT_MAX = 300
DEFAULT_SEED = 1
DEFAULT_TIMEOUT_S = 600
BIGGEST_FILE = 400 * 1024
OUTPUT_KEPT = 20 * 1024

COMPARE_SWAPS: dict[type, type] = {
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq,
    ast.Lt: ast.LtE, ast.LtE: ast.Lt,
    ast.Gt: ast.GtE, ast.GtE: ast.Gt,
    ast.Is: ast.IsNot, ast.IsNot: ast.Is,
    ast.In: ast.NotIn, ast.NotIn: ast.In,
}
ARITH_SWAPS: dict[type, type] = {
    ast.Add: ast.Sub, ast.Sub: ast.Add,
    ast.Mult: ast.Div, ast.Div: ast.Mult,
}

# Mutation payloads: (op, description, payload). The payload is the
# replacement value or operator class — the application is data-driven.
DELETE_NODE = "delete-node"
DROP_FIRST = "drop-first"


@dataclass(frozen=True)
class MutationSite:
    """One place one defect can be planted, inside one file."""

    position: int  # index among variant-carrying nodes of that file, walk order
    variant: int  # which variant of that node
    file: str
    line: int
    col: int
    op: str
    description: str


def _variants(node: ast.AST) -> list[tuple[str, str, Any]]:
    """The defect kinds one node supports, as (op, description, payload)."""
    found: list[tuple[str, str, Any]] = []
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            found.append(("boolean", f"{node.value} for {not node.value}", not node.value))
        elif isinstance(node.value, int):
            found.append(("number", f"{node.value} off by one", node.value + 1))
    elif isinstance(node, ast.Compare) and node.ops:
        swap = COMPARE_SWAPS.get(type(node.ops[0]))
        if swap:
            found.append(("compare", f"{type(node.ops[0]).__name__} for {swap.__name__}", swap))
    elif isinstance(node, ast.BinOp):
        swap = ARITH_SWAPS.get(type(node.op))
        if swap:
            found.append(("arithmetic", f"{type(node.op).__name__} for {swap.__name__}", swap))
    elif isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            found.append(("logic", "and for or", ast.Or))
        if len(node.values) >= 2:
            found.append(("operand", "one test dropped from the chain", DROP_FIRST))
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        found.append(("negation", "not deleted", DELETE_NODE))
    elif isinstance(node, (ast.If, ast.While)):
        found.append(("condition", "test replaced by True", True))
        found.append(("condition", "test replaced by False", False))
    elif isinstance(node, ast.Return) and node.value is not None:
        found.append(("return-none", "return value replaced by None", None))
    return found


def collect_sites(source: str, file: str, from_line: int = 1, to_line: int = 1 << 30) -> list[MutationSite]:
    """Every defect the tool knows how to plant in *source*, in order."""
    tree = ast.parse(source)
    sites: list[MutationSite] = []
    position = 0
    for node in ast.walk(tree):
        variants = _variants(node)
        if not variants:
            continue
        line = getattr(node, "lineno", 0)
        col = getattr(node, "col_offset", 0)
        for variant_index, (op, desc, _payload) in enumerate(variants):
            if from_line <= line <= to_line:
                sites.append(MutationSite(position, variant_index, file, line, col, op, desc))
            position += 1
    return sites


def _find_target(tree: ast.AST, site: MutationSite) -> ast.AST | None:
    """The node the site's position names, walking in collection order."""
    position = 0
    for node in ast.walk(tree):
        count = len(_variants(node))
        if not count:
            continue
        if position <= site.position < position + count:
            return node
        position += count
    return None


def _replace_in_parent(tree: ast.AST, target: ast.AST, replacement: ast.AST) -> bool:
    """Swap *target* for *replacement* in whichever field or list holds it."""
    for parent in ast.walk(tree):
        for field_name in parent._fields:
            value = getattr(parent, field_name, None)
            if value is target:
                setattr(parent, field_name, replacement)
                return True
            if isinstance(value, list):
                for index, item in enumerate(value):
                    if item is target:
                        value[index] = replacement
                        return True
    return False


def _apply_payload(tree: ast.AST, node: ast.AST, site: MutationSite, payload: Any) -> None:
    """One edit, exactly where the site says — never anywhere else."""
    if (site.op == "boolean" and isinstance(node, ast.Constant)) or (site.op == "number" and isinstance(node, ast.Constant)):
        node.value = payload
    elif site.op == "compare" and isinstance(node, ast.Compare):
        node.ops[0] = payload()
    elif (site.op == "arithmetic" and isinstance(node, ast.BinOp)) or (site.op == "logic" and isinstance(node, ast.BoolOp)):
        node.op = payload()
    elif site.op == "operand" and isinstance(node, ast.BoolOp):
        node.values = node.values[1:]
    elif site.op == "negation" and isinstance(node, ast.UnaryOp):
        _replace_in_parent(tree, node, node.operand)
    elif site.op == "condition" and isinstance(node, (ast.If, ast.While)):
        node.test = ast.Constant(value=payload)
    elif site.op == "return-none" and isinstance(node, ast.Return):
        node.value = ast.Constant(value=None)


def apply_mutation(source: str, site: MutationSite) -> str | None:
    """The source with exactly one defect planted; ``None`` when invalid."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    target = _find_target(tree, site)
    if target is None:
        return None
    variants = _variants(target)
    if site.variant >= len(variants):
        return None
    _op, _desc, payload = variants[site.variant]
    _apply_payload(tree, target, site, payload)
    try:
        mutated = ast.unparse(tree)
        compile(mutated, site.file, "exec")
    except (SyntaxError, ValueError, TypeError):
        return None
    return mutated


def copy_project(root: Path, dest: Path) -> None:
    """A throwaway copy of the project, without state and noise dirs."""
    def ignore(_dir: str, names: list[str]) -> set[str]:
        return {n for n in names if n in SKIP_DIRS or n == "verify" or n.startswith(".git")}

    shutil.copytree(root, dest, ignore=ignore)


def mutate_row(
    ledger: VerifyLedger,
    row: LedgerRow,
    max_sites: int = DEFAULT_MAX,
    seed: int = DEFAULT_SEED,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    from_line: int = 1,
    to_line: int = 1 << 30,
) -> dict[str, Any]:
    """Plant defects in the covered code and count what the check catches.

    The first defect the check notices is kept as the row's red run — the
    proof that the property *can* fail, written to ``verify/red/<id>.txt``.
    Sampling is deterministic: same seed, same defects, so reports compare.
    """
    targets = _python_targets(ledger.project_root, row)
    if not targets:
        return {"errors": [f"no Python files in the covers of {row.id} — mutation testing reads Python only"]}
    sites = _collect_all(ledger.project_root, targets, from_line, to_line)
    if not sites:
        return {"errors": ["no mutable sites found in the covered Python code"]}
    random.Random(seed).shuffle(sites)
    planted = sites[:max_sites]
    scratch = Path(tempfile.mkdtemp(prefix="aizee-mutate-"))
    try:
        return _run_mutants(ledger, row, planted, scratch, timeout_s, seed, len(sites))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _python_targets(root: Path, row: LedgerRow) -> list[str]:
    targets: list[str] = []
    for entry in row.covers_list():
        full = root / entry
        if full.is_file() and full.suffix == ".py" and full.stat().st_size <= BIGGEST_FILE:
            targets.append(entry)
        elif full.is_dir():
            for path in sorted(full.rglob("*.py")):
                if path.stat().st_size <= BIGGEST_FILE and not any(part in SKIP_DIRS for part in path.parts):
                    targets.append(path.relative_to(root).as_posix())
    return targets


def _collect_all(root: Path, targets: list[str], from_line: int, to_line: int) -> list[MutationSite]:
    sites: list[MutationSite] = []
    for target in targets:
        source = (root / target).read_text(encoding="utf-8")
        try:
            sites.extend(collect_sites(source, target, from_line, to_line))
        except SyntaxError:
            _logger.debug("skipping unparseable file %s", target)
    return sites


def _run_mutants(
    ledger: VerifyLedger, row: LedgerRow, planted: list[MutationSite],
    scratch: Path, timeout_s: int, seed: int, possible: int,
) -> dict[str, Any]:
    copy_root = scratch / "project"
    copy_project(ledger.project_root, copy_root)
    baseline = ledger.run_command(row.command, timeout_s, cwd=copy_root)
    if baseline["exit"] != 0:
        return {"errors": ["the check does not start green on the unmutated copy — fix it first"]}
    results = []
    red_written = False
    for site in planted:
        item = _run_one(ledger, copy_root, row, site, timeout_s)
        results.append(item)
        if item["status"] == "killed" and not red_written:
            red_written = _keep_red(ledger, row, site, item)
    return _mutation_report(row, planted, results, possible, seed)


def _run_one(ledger: VerifyLedger, copy_root: Path, row: LedgerRow, site: MutationSite, timeout_s: int) -> dict[str, Any]:
    target = copy_root / site.file
    original = target.read_text(encoding="utf-8")
    mutated = apply_mutation(original, site)
    if mutated is None:
        return {"site": site, "status": "invalid", "how": "the edit does not compile"}
    target.write_text(mutated, encoding="utf-8")
    try:
        ran = ledger.run_command(row.command, timeout_s, cwd=copy_root)
    finally:
        target.write_text(original, encoding="utf-8")
    verdict = verdict_of(row, ran["exit"], ran["timed_out"], timeout_s, ran["output"])
    return {
        "site": site, "status": "killed" if not verdict["ok"] else "survived",
        "how": verdict["note"], "timed_out": ran["timed_out"], "exit": ran["exit"],
        "output": ran["output"][-OUTPUT_KEPT:],
    }


def _keep_red(ledger: VerifyLedger, row: LedgerRow, site: MutationSite, item: dict[str, Any]) -> bool:
    red = red_file(ledger.project_root, row.id)
    red.parent.mkdir(parents=True, exist_ok=True)
    defect = f"{site.op} at {site.file}:{site.line} — {site.description}"
    red.write_text(write_red_run(row.command, defect, str(item["exit"]), item["output"]), encoding="utf-8")
    append_history(ledger.project_root, row.id, "mutate-red", "", "", defect, "red-kept")
    return True


def _mutation_report(
    row: LedgerRow, planted: list[MutationSite], results: list[dict[str, Any]], possible: int, seed: int
) -> dict[str, Any]:
    killed = sum(1 for r in results if r["status"] == "killed")
    survived = sum(1 for r in results if r["status"] == "survived")
    invalid = sum(1 for r in results if r["status"] == "invalid")
    timed_out = sum(1 for r in results if r.get("timed_out"))
    score = killed / (killed + survived) if killed + survived else None
    score_without = (killed - timed_out) / (killed + survived) if killed + survived else None
    survivors = [
        {"file": r["site"].file, "line": r["site"].line, "op": r["site"].op, "description": r["site"].description}
        for r in results if r["status"] == "survived"
    ]
    return {
        "errors": [], "id": row.id, "command": row.command,
        "possible": possible, "planted": len(planted),
        "killed": killed, "survived": survived, "invalid": invalid, "timed_out": timed_out,
        "score": score, "score_without_timeouts": score_without, "seed": seed,
        "survivors": survivors,
        "limit": (
            "a count is about the defects planted, never the ones not planted — one edit at a time, "
            "from a fixed list of kinds; read each survivor: a gap in the check, or an edit that changes nothing?"
        ),
    }


def under_floor(result: dict[str, Any], minimum: float | None) -> bool:
    """Whether a run scored under the floor — timeouts never count toward it."""
    if minimum is None or result.get("score_without_timeouts") is None:
        return False
    return float(result["score_without_timeouts"]) * 100 < minimum - 1e-9
