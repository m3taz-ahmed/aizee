#!/usr/bin/env python3
"""Structural validator for the aiZee workflow library.

The validator intentionally distinguishes executable runner workflows from
advisory/engine-driven/reference documents. It fails on structural drift that
breaks routing or release documentation, while reporting target-state runtime
references as warnings instead of pretending every adoption workflow is already
implemented.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WF_DIR = ROOT / "workflows"

BRACKET_WORKFLOW_RE = re.compile(r"^\[WORKFLOW\]\s*(.+)$", re.MULTILINE)
BRACKET_FILE_RE = re.compile(r"^\[FILE\]\s*(.+)$", re.MULTILINE)
BRACKET_TRIGGER_RE = re.compile(r"^\[TRIGGER\]\s*(.+)$", re.MULTILINE)
BRACKET_MODE_RE = re.compile(r"^\[MODE\]\s*(.+)$", re.MULTILINE | re.IGNORECASE)
OBJ_RE = re.compile(r"^\[OBJ\]\s*(.+)$", re.MULTILINE)
STEP_RE = re.compile(r"^\s*\d+\.\s*\[(?:REQ|CMD|PROHIBIT)\]", re.MULTILINE)
FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---", re.DOTALL)
MD_TRIGGER_RE = re.compile(r"^\s*>\s*\*?\*?Trigger:?\*?\*?\s*`?([^`\n]+)`?", re.MULTILINE | re.IGNORECASE)
PATH_RE = re.compile(r"`((?:skills|tech-stack|workflows|runtime|scripts|eval|aizee_mcp|memory|dashboard)/[^`\s]+)`")

REFERENCE_MODES = {"advisory", "reference", "engine-driven", "manual"}


def _frontmatter(text: str) -> dict[str, str]:
    match = FRONTMATTER_RE.search(text)
    if not match:
        return {}
    data: dict[str, str] = {}
    key = ""
    for line in match.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith((" ", "-")) and ":" in line:
            key, value = line.split(":", 1)
            key = key.strip()
            data[key] = value.strip()
        elif key and line.strip().startswith("-"):
            item = line.strip().lstrip("- ").strip()
            data[key] = f"{data.get(key, '')},{item}".strip(",")
    return data


def _trigger_text(text: str, fm: dict[str, str]) -> str:
    bracket = BRACKET_TRIGGER_RE.search(text)
    if bracket:
        return bracket.group(1).strip()
    for key in ("trigger", "triggers"):
        if fm.get(key):
            return fm[key]
    markdown = MD_TRIGGER_RE.search(text)
    return markdown.group(1).strip() if markdown else ""


def _split_triggers(raw: str) -> list[str]:
    cleaned = raw.strip().strip("[]")
    return [part.strip().strip("`\"'") for part in re.split(r",|\bor\b", cleaned) if part.strip()]


def _refs(text: str) -> list[str]:
    refs = []
    for raw in PATH_RE.findall(text):
        ref = raw.rstrip(".,;:)]}")
        # Version-selection expressions and alternation templates are resolved
        # by VER-01 at runtime; they are not literal files.
        if any(token in ref for token in ("{", "}", "|", "*", "<", ">")):
            continue
        refs.append(ref)
    return sorted(set(refs))


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []
    numbered: dict[str, str] = {}
    trigger_map: dict[str, list[str]] = defaultdict(list)

    files = sorted(p for p in WF_DIR.glob("*.md") if p.name != "README.md")
    if not files:
        errors.append("workflows library is empty")

    for path in files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        stem = path.stem
        fm = _frontmatter(text)
        bracket_wf = BRACKET_WORKFLOW_RE.search(text)
        bracket_file = BRACKET_FILE_RE.search(text)
        markdown_title = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
        obj = OBJ_RE.search(text)
        triggers = _split_triggers(_trigger_text(text, fm))
        steps = len(STEP_RE.findall(text))
        mode_match = BRACKET_MODE_RE.search(text)
        mode = (fm.get("execution") or fm.get("mode") or (mode_match.group(1).strip() if mode_match else "")).lower()

        if not (bracket_wf or bracket_file or fm or markdown_title):
            errors.append(f"{path.name}: missing recognizable workflow title/header")
        if not (obj or fm.get("description") or markdown_title):
            errors.append(f"{path.name}: missing objective/description metadata")
        if not triggers:
            errors.append(f"{path.name}: missing trigger metadata")
        for trigger in triggers:
            if len(trigger) < 100:
                trigger_map[trigger.lower()].append(stem)

        number_match = re.match(r"^(\d{2})-", stem)
        if number_match:
            number = number_match.group(1)
            if number in numbered:
                errors.append(f"{path.name}: duplicate workflow number {number} also used by {numbered[number]}")
            numbered[number] = stem
            if bracket_wf and not bracket_wf.group(1).strip().startswith(number):
                errors.append(f"{path.name}: [WORKFLOW] title does not start with filename number {number}")
            if not bracket_wf and not (fm or markdown_title):
                errors.append(f"{path.name}: numbered workflow has no recognizable title format")

        # Only bracket workflows are candidates for WorkflowRunner execution.
        # Frontmatter/markdown-heading documents are advisory/engine-driven by
        # format. A bracket workflow without runner steps must say so.
        if bracket_wf and steps == 0 and mode not in REFERENCE_MODES:
            errors.append(
                f"{path.name}: bracket workflow has no executable numbered [REQ]/[CMD]/[PROHIBIT] steps "
                "and no [MODE] advisory/reference/engine-driven marker"
            )

        for ref in _refs(text):
            candidate = ROOT / ref
            exists = candidate.exists() or (not candidate.suffix and candidate.with_suffix(".md").exists())
            if not exists:
                # Runtime references in adoption workflows may describe target
                # state. Warn rather than fail until the execution-mode metadata
                # contract is fully rolled out.
                if ref.startswith("runtime/"):
                    warnings.append(f"{path.name}: target-state runtime reference not present: {ref}")
                else:
                    errors.append(f"{path.name}: missing referenced file: {ref}")

    expected = [f"{index:02d}" for index in range(74)]
    missing_numbers = [number for number in expected if number not in numbered]
    if missing_numbers:
        errors.append(f"missing numbered workflow sequence: {', '.join(missing_numbers)}")

    for trigger, owners in sorted(trigger_map.items()):
        unique = sorted(set(owners))
        if len(unique) > 1:
            errors.append(f"duplicate trigger {trigger!r}: {', '.join(unique)}")

    for warning in warnings:
        print(f"WARNING: {warning}")
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        print(f"Workflow validation failed: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"Workflow validation passed: {len(files)} files, {len(numbered)} numbered, {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
