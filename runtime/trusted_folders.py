"""Trusted-folder gating for project-local instruction files.

Adopted from FreeHand's trust model: agent-instruction files (project
``skills/``, ``AGENTS.md``-style rule roots) must only be LOADED from
folders the user has explicitly trusted — an untrusted checkout can carry
poisoned skill files that execute as instructions.

The trust store is a small JSON file (``state/trusted-folders.json``):

    {"enforce": false, "folders": ["C:/work/proj"]}

- ``enforce`` off (default) = permissive mode: everything loads (today's
  behavior). On = gate: project-local skill dirs only load when the
  project root is trusted.
- The OS root itself is always trusted (it IS the control plane).
- Trust is path-prefix based after normalization; a trusted folder trusts
  its subtree.

Manage via ``aizee trust list|add|remove|check`` or edit the JSON file.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from runtime.strict_json import strict_json_loads


class TrustedFolders:
    """Path-prefix trust registry persisted under ``state/``."""

    def __init__(self, state_path: Path, *, os_root: Path | None = None) -> None:
        self.path = state_path
        self.os_root = os_root
        self._data = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"enforce": False, "folders": []}
        try:
            data = strict_json_loads(self.path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {"enforce": False, "folders": []}
        return {
            "enforce": bool(data.get("enforce", False)),
            "folders": [str(f) for f in data.get("folders", []) if isinstance(f, str)],
        }

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._data, indent=2), encoding="utf-8")

    # -- queries ---------------------------------------------------------
    @property
    def enforced(self) -> bool:
        return bool(self._data["enforce"])

    @property
    def folders(self) -> list[str]:
        return list(self._data["folders"])

    def is_trusted(self, path: Path) -> bool:
        """True when ``path`` is inside a trusted root (or the OS root)."""
        if not self.enforced:
            return True
        try:
            target = path.expanduser().resolve()
        except OSError:
            return False
        roots = [os.path.normcase(os.path.normpath(str(r))) for r in self._data["folders"]]
        if self.os_root is not None:
            roots.append(os.path.normcase(os.path.normpath(str(self.os_root.resolve()))))
        t = os.path.normcase(os.path.normpath(str(target)))
        return any(t == r or t.startswith(r + os.sep) for r in roots)

    def require_trust(self, path: Path) -> None:
        """Fail-closed guard: raise when enforcement is on and untrusted."""
        if not self.is_trusted(path):
            from runtime.schemas import ValidationError

            raise ValidationError(
                "untrusted folder — instruction files not loaded",
                context={"path": str(path)},
            )

    # -- mutations -------------------------------------------------------
    def trust(self, path: Path) -> bool:
        norm = str(path.expanduser().resolve())
        if norm not in self._data["folders"]:
            self._data["folders"].append(norm)
            self._save()
            return True
        return False

    def untrust(self, path: Path) -> bool:
        norm = str(path.expanduser().resolve())
        if norm in self._data["folders"]:
            self._data["folders"].remove(norm)
            self._save()
            return True
        return False

    def set_enforce(self, on: bool) -> None:
        self._data["enforce"] = bool(on)
        self._save()
