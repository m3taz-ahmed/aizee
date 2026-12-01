"""Tests for runtime.gitagent — agent.yaml manifest export."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from runtime.gitagent import build_manifest, write_manifest


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    skills = tmp_path / "skills"
    skills.mkdir()
    (skills / "alpha.md").write_text(
        "---\nname: alpha\ndescription: A\n---\nx", encoding="utf-8"
    )
    d = skills / "beta"
    d.mkdir()
    (d / "SKILL.md").write_text(
        "---\nname: beta\ndescription: B\n---\nx", encoding="utf-8"
    )
    return tmp_path


def test_build_manifest_shape(root: Path) -> None:
    m = build_manifest(root)
    assert m["spec_version"] == "0.1.0"
    assert m["name"] == "aizee" and m["license"] == "MIT"
    assert m["skills"] == ["alpha", "beta"]
    assert "gitagent" in m["tags"]
    assert isinstance(m["description"], str) and m["description"]


def test_write_manifest_default(root: Path) -> None:
    path = write_manifest(root)
    assert path == root / "agent.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["name"] == "aizee" and data["skills"] == ["alpha", "beta"]


def test_write_manifest_out_absolute(root: Path, tmp_path: Path) -> None:
    out = tmp_path / "elsewhere" / "m.yaml"
    out.parent.mkdir()
    path = write_manifest(root, out)
    assert path == out and path.exists()


def test_write_manifest_out_relative(root: Path) -> None:
    path = write_manifest(root, Path("sub/agent.yaml"))
    assert path == root / "sub" / "agent.yaml"
    assert path.parent.name == "sub"
