"""Tests for scripts/build_osroot_bundle.py gitignore filtering."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "build_osroot_bundle",
    Path(__file__).resolve().parent.parent.parent / "scripts" / "build_osroot_bundle.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_bundle = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_bundle)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def test_iter_files_excludes_gitignored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if shutil.which("git") is None:
        pytest.skip("git not available")
    _git(tmp_path, "init")
    demo = tmp_path / "skills" / "demo"
    demo.mkdir(parents=True)
    (demo / "SKILL.md").write_text("---\nname: demo\n---\n", encoding="utf-8")
    local = tmp_path / "skills" / "local-only"
    local.mkdir()
    (local / "SKILL.md").write_text("---\nname: local-only\n---\n", encoding="utf-8")
    (local / "library.md").write_text("licensed content", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("skills/local-only/\n", encoding="utf-8")
    monkeypatch.setattr(_bundle, "ROOT", tmp_path)
    files = _bundle._iter_files()
    assert any(p.parent.name == "demo" for p in files)
    assert all("local-only" not in p.parts for p in files)


def test_iter_files_non_repo_includes_all(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    demo = tmp_path / "skills" / "demo"
    demo.mkdir(parents=True)
    (demo / "SKILL.md").write_text("x", encoding="utf-8")
    monkeypatch.setattr(_bundle, "ROOT", tmp_path)
    files = _bundle._iter_files()
    assert any(p.parent.name == "demo" for p in files)
