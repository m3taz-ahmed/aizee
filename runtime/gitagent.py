"""Gitagent manifest export (affaan-m/ECC ``agent.yaml`` adoption).

``agent.yaml`` (gitagent ``spec_version: 0.1.0``) is a portable manifest
describing an agent's identity + skill catalog so other tools can index
aiZee without parsing the repo. ``build_manifest`` derives the catalog
from the same discovery index ``aizee skill index`` serves, so the export
never disagrees with the committed inventory.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

SPEC_VERSION = "0.1.0"
MANIFEST_NAME = "agent.yaml"
_DESCRIPTION = (
    "Sovereign AI engineering control plane — governed CLI + MCP tools that "
    "enforce policy, budget, guardrails, and audit on agent actions."
)
_TAGS = [
    "agent-harness",
    "governance",
    "policy",
    "budget",
    "developer-tools",
    "cross-platform",
    "gitagent",
]


def build_manifest(root: Path) -> dict[str, Any]:
    """Build the gitagent manifest dict for this aiZee root."""
    import config
    from runtime.harness_exporter import build_discovery_index

    root = Path(root)
    index = build_discovery_index(root / "skills")
    return {
        "spec_version": SPEC_VERSION,
        "name": "aizee",
        "version": config.VERSION,
        "description": _DESCRIPTION,
        "license": "MIT",
        "skills": sorted(index.get("skills", {}).keys()),
        "tags": list(_TAGS),
    }


def write_manifest(root: Path, out: Path | None = None) -> Path:
    """Render + write ``agent.yaml``; returns the written path."""
    root = Path(root)
    path = out or (root / MANIFEST_NAME)
    if not path.is_absolute():
        path = root / path
    text = yaml.safe_dump(
        build_manifest(root), sort_keys=False, allow_unicode=True, width=100
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
