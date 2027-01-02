"""Governance: every persistent store in runtime code must be documented.

The data-retention inventory (docs/data-retention.md) is only worth what it
covers. This test mechanically scans runtime modules for persistent-store
file literals and requires each one to appear in the inventory — or to carry
an explicit, reviewed exemption here. Adding a store without documenting it
fails the suite.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "data-retention.md"

STORE_LITERAL = re.compile(r"""["']([\w./-]+\.(?:jsonl|db|sqlite|enc))["']""")

# Reviewed non-stores: filenames that match the scan but are not persistent
# aiZee data stores. Each entry needs a reason in the comment beside it.
EXEMPTIONS = {
    "thumbs.db",  # Windows shell artifact in skill-lock skip-list, not a store
    "workflow.db-wal",  # sqlite write-ahead sidecar of a documented store
    "saga.db-wal",
    "workflow.db-shm",
    "saga.db-shm",
}


def _scan_stores() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for source in (ROOT / "runtime").rglob("*.py"):
        text = source.read_text(encoding="utf-8", errors="replace")
        for match in STORE_LITERAL.finditer(text):
            name = match.group(1)
            if "/" in name and not name.startswith(("state", "memory", "brain")):
                continue  # path templates, not store filenames
            found.setdefault(name, set()).add(source.name)
    return found


def test_inventory_doc_exists() -> None:
    assert DOC.is_file(), "docs/data-retention.md is missing"


def test_every_runtime_store_is_documented() -> None:
    doc_text = DOC.read_text(encoding="utf-8")
    undocumented: dict[str, set[str]] = {}
    for name, sources in sorted(_scan_stores().items()):
        base = name.rsplit("/", 1)[-1]
        if base in EXEMPTIONS or name in EXEMPTIONS:
            continue
        if base not in doc_text:
            undocumented[name] = sources
    assert not undocumented, (
        "persistent stores missing from docs/data-retention.md: "
        + ", ".join(f"{name} (in {sorted(src)})" for name, src in undocumented.items())
        + " — document what it stores, or add a reviewed exemption in "
        "tests/test_data_retention_inventory.py"
    )


def test_exemptions_still_exist_in_code() -> None:
    """Exemptions rot silently otherwise — a renamed file must re-review."""
    scanned = _scan_stores()
    stale = {name for name in EXEMPTIONS if name not in scanned and not any(
        scanned_name.rsplit("/", 1)[-1] == name for scanned_name in scanned
    )}
    stale -= {"workflow.db-wal", "saga.db-wal", "workflow.db-shm", "saga.db-shm"}  # sidecars never appear as literals
    assert not stale, f"exemptions with no matching code reference: {sorted(stale)}"


def test_inventory_documents_content_sensitivity() -> None:
    """The inventory must mark the content-bearing stores honestly."""
    doc_text = DOC.read_text(encoding="utf-8")
    assert "content-bearing" in doc_text
    assert "chat_sessions.jsonl" in doc_text
