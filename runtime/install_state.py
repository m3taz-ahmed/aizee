"""Harness install-state ledger (affaan-m/ECC install-state adoption).

Every ``aizee skill install`` records what was placed where so later
commands can answer "what did aiZee put on this machine?", detect drift,
and uninstall exactly the recorded files — never arbitrary directories.

Ledger: ``<root>/state/harness-installs.json`` (``state/`` is gitignored —
install destinations are machine-local facts).

Format::

    {"version": 1,
     "installs": {"<harness>:<skill>":
        {"skill": "...", "harness": "...", "dest": "...",
         "files": ["SKILL.md", ...], "hash": "<folder sha256[:16]>",
         "installed": "<iso8601>", "source": "aizee"}}}
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from runtime.skill_lock import folder_hash

STATE_VERSION = 1
STATE_REL = "state/harness-installs.json"


@dataclass
class InstallRecord:
    """One recorded skill install destination."""

    skill: str
    harness: str
    dest: str
    files: list[str] = field(default_factory=list)
    hash: str = ""
    installed: str = ""
    source: str = "aizee"

    def to_dict(self) -> dict[str, Any]:
        return {
            "skill": self.skill,
            "harness": self.harness,
            "dest": self.dest,
            "files": self.files,
            "hash": self.hash,
            "installed": self.installed,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InstallRecord:
        return cls(
            skill=str(data.get("skill", "")),
            harness=str(data.get("harness", "")),
            dest=str(data.get("dest", "")),
            files=[str(f) for f in data.get("files", [])],
            hash=str(data.get("hash", "")),
            installed=str(data.get("installed", "")),
            source=str(data.get("source", "aizee")),
        )


@dataclass
class DriftReport:
    ok: bool = True
    entries: int = 0
    missing: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "entries": self.entries,
            "missing": self.missing,
            "changed": self.changed,
        }


class InstallState:
    """Ledger of aiZee-owned skill installs across harnesses."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.path = self.root / STATE_REL

    def _read(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"version": STATE_VERSION, "installs": {}}
        if not isinstance(data, dict) or data.get("version") != STATE_VERSION:
            return {"version": STATE_VERSION, "installs": {}}
        if not isinstance(data.get("installs"), dict):
            data["installs"] = {}
        return data

    def _write(self, installs: dict[str, dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"version": STATE_VERSION, "installs": installs}, indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )

    @staticmethod
    def key(skill: str, harness: str) -> str:
        return f"{harness}:{skill}"

    def record(self, skill: str, harness: str, dest: Path, files: list[str]) -> InstallRecord:
        """Record (or refresh) an install entry after a successful copy."""
        data = self._read()
        dest = Path(dest)
        rec = InstallRecord(
            skill=skill,
            harness=harness,
            dest=str(dest),
            files=sorted(files),
            hash=folder_hash(dest) if dest.exists() else "",
            installed=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        data["installs"][self.key(skill, harness)] = rec.to_dict()
        self._write(data["installs"])
        return rec

    def entries(self) -> dict[str, InstallRecord]:
        return {
            k: InstallRecord.from_dict(v)
            for k, v in self._read()["installs"].items()
            if isinstance(v, dict)
        }

    def find(self, skill: str, harness: str | None = None) -> list[InstallRecord]:
        """Records for a skill, optionally narrowed to one harness."""
        return [
            r
            for r in self.entries().values()
            if r.skill == skill and (harness is None or r.harness == harness)
        ]

    def remove(self, skill: str, harness: str | None = None) -> list[InstallRecord]:
        """Drop matching records; returns what was removed (dests untouched —
        callers delete files first so partial failures stay recorded)."""
        data = self._read()
        removed: list[InstallRecord] = []
        for k in list(data["installs"]):
            rec = InstallRecord.from_dict(data["installs"][k])
            if rec.skill == skill and (harness is None or rec.harness == harness):
                removed.append(rec)
                del data["installs"][k]
        if removed:
            self._write(data["installs"])
        return removed

    def check(self) -> DriftReport:
        """Recompute destination hashes; report missing/changed installs."""
        report = DriftReport(entries=0)
        for rec in self.entries().values():
            report.entries += 1
            dest = Path(rec.dest)
            if not dest.exists():
                report.missing.append(self.key(rec.skill, rec.harness))
                continue
            if folder_hash(dest) != rec.hash:
                report.changed.append(self.key(rec.skill, rec.harness))
        report.ok = not (report.missing or report.changed)
        return report
