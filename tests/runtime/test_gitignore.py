"""Tests for runtime.gitignore — shipped-artifact gitignore filtering."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from runtime.gitignore import ignored_paths


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    if shutil.which("git") is None:
        pytest.skip("git not available")
    _git(tmp_path, "init")
    return tmp_path


def test_non_git_dir_returns_empty(tmp_path: Path) -> None:
    f = tmp_path / "x.txt"
    f.write_text("x", encoding="utf-8")
    assert ignored_paths(tmp_path, [f]) == set()


def test_ignored_and_tracked(repo: Path) -> None:
    (repo / ".gitignore").write_text("local-only/\n*.tmp\n", encoding="utf-8")
    keep = repo / "skills" / "keep.md"
    drop = repo / "local-only" / "f.txt"
    tmpf = repo / "a.tmp"
    for p in (keep, drop, tmpf):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")
    assert ignored_paths(repo, [keep, drop, tmpf]) == {drop, tmpf}


def test_relative_and_outside_paths(repo: Path) -> None:
    (repo / ".gitignore").write_text("secret.txt\n", encoding="utf-8")
    sec = repo / "secret.txt"
    sec.write_text("x", encoding="utf-8")
    outside = repo.parent / "outside-secret.txt"
    got = ignored_paths(repo, [sec, outside, Path("secret.txt")])
    # relative input resolves under root -> ignored; outside-root path skipped
    assert got == {sec, Path("secret.txt")}


def test_info_exclude_respected(repo: Path) -> None:
    (repo / ".git" / "info").mkdir(parents=True, exist_ok=True)
    (repo / ".git" / "info" / "exclude").write_text("private/\n", encoding="utf-8")
    priv = repo / "private" / "s.txt"
    priv.parent.mkdir(parents=True, exist_ok=True)
    priv.write_text("x", encoding="utf-8")
    pub = repo / "public.txt"
    pub.write_text("x", encoding="utf-8")
    assert ignored_paths(repo, [priv, pub]) == {priv}


def test_empty_input(repo: Path) -> None:
    assert ignored_paths(repo, []) == set()
