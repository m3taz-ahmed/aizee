"""Tests for scripts/sync_installed_pkg.py wheel-payload comparison."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "sync_installed_pkg",
    Path(__file__).resolve().parent.parent.parent / "scripts" / "sync_installed_pkg.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_sync_pkg = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_sync_pkg)

_package_digest = _sync_pkg._package_digest
_is_shipped_payload_file = _sync_pkg._is_shipped_payload_file


def _write_minimal_payload(base: Path, runtime_text: str = "VALUE = 1\n") -> None:
    runtime = base / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "mod.py").write_text(runtime_text, encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("mod.py", True),
        ("data.yaml", True),
        ("data.yml", True),
        ("data.json", True),
        ("doc.md", True),
        ("_osroot.tar.gz", False),
        ("devin_sessions_archive.db", False),
        ("Dockerfile", False),
        ("notes.txt", False),
    ],
)
def test_shipped_payload_filter_matches_pyproject_package_data(name: str, expected: bool) -> None:
    assert _is_shipped_payload_file(Path(name)) is expected


def test_package_digest_ignores_non_shipped_files(tmp_path: Path) -> None:
    source = tmp_path / "source"
    installed = tmp_path / "installed"
    _write_minimal_payload(source)
    _write_minimal_payload(installed)

    memory = source / "memory"
    memory.mkdir()
    (memory / "devin_sessions_archive.db").write_bytes(b"local archive bytes")
    code2video = source / "plugins" / "code2video"
    code2video.mkdir(parents=True)
    (code2video / "Dockerfile").write_text("FROM python\n", encoding="utf-8")

    assert _package_digest(source) == _package_digest(installed)


def test_package_digest_tracks_shipped_python_and_data(tmp_path: Path) -> None:
    left = tmp_path / "left"
    right = tmp_path / "right"
    _write_minimal_payload(left, "VALUE = 1\n")
    _write_minimal_payload(right, "VALUE = 2\n")
    assert _package_digest(left) != _package_digest(right)

    osroot = tmp_path / "osroot"
    _write_minimal_payload(osroot)
    before = _package_digest(osroot)
    (osroot / "runtime" / "_osroot.tar.gz").write_bytes(b"bundle")
    assert _package_digest(osroot) != before

    outside_runtime = tmp_path / "outside_runtime"
    _write_minimal_payload(outside_runtime)
    before_outside = _package_digest(outside_runtime)
    plugins = outside_runtime / "plugins"
    plugins.mkdir()
    (plugins / "_osroot.tar.gz").write_bytes(b"not a shipped bundle")
    assert _package_digest(outside_runtime) == before_outside


def test_clean_build_artifacts_removes_generated_build_tree(tmp_path: Path) -> None:
    root = tmp_path / "root"
    build_lib = root / "build" / "lib"
    build_lib.mkdir(parents=True)
    (build_lib / "aizee_cli.py").write_text("# generated\n", encoding="utf-8")

    _sync_pkg._clean_build_artifacts(root)

    assert not (root / "build").exists()


def test_reinstall_cleans_build_artifacts_after_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "root"
    build_lib = root / "build" / "lib"
    build_lib.mkdir(parents=True)
    (build_lib / "aizee_cli.py").write_text("# generated\n", encoding="utf-8")

    class Result:
        returncode = 0

    monkeypatch.setattr(_sync_pkg.subprocess, "run", lambda *args, **kwargs: Result())

    assert _sync_pkg._reinstall(root) == 0
    assert not (root / "build").exists()


def test_reinstall_preserves_build_artifacts_after_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "root"
    build_lib = root / "build" / "lib"
    build_lib.mkdir(parents=True)
    (build_lib / "aizee_cli.py").write_text("# generated\n", encoding="utf-8")

    class Result:
        returncode = 1

    monkeypatch.setattr(_sync_pkg.subprocess, "run", lambda *args, **kwargs: Result())

    assert _sync_pkg._reinstall(root) == 1
    assert (root / "build" / "lib" / "aizee_cli.py").is_file()


def _prepare_installed_pair(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "root"
    installed = tmp_path / "installed"
    _write_minimal_payload(root)
    _write_minimal_payload(installed)
    (root / "pyproject.toml").write_text('[project]\nversion = "6.21.0"\n', encoding="utf-8")
    return root, installed


def _mock_installed(monkeypatch: pytest.MonkeyPatch, installed: Path) -> list[Path]:
    calls: list[Path] = []

    def fake_reinstall(root: Path) -> int:
        calls.append(root)
        return 0

    monkeypatch.setattr(_sync_pkg, "_installed_version", lambda: "6.21.0")
    monkeypatch.setattr(_sync_pkg, "_installed_code_root", lambda: installed)
    monkeypatch.setattr(_sync_pkg, "_reinstall", fake_reinstall)
    return calls


def test_main_noops_when_only_non_shipped_files_differ(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, installed = _prepare_installed_pair(tmp_path)
    docker_dir = root / "plugins" / "code2video"
    docker_dir.mkdir(parents=True)
    (docker_dir / "Dockerfile").write_text("FROM python\n", encoding="utf-8")
    calls = _mock_installed(monkeypatch, installed)
    monkeypatch.setattr(sys, "argv", ["sync_installed_pkg.py", str(root)])

    assert _sync_pkg.main() == 0
    assert calls == []


def test_main_reinstalls_when_shipped_payload_drifts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, installed = _prepare_installed_pair(tmp_path)
    (root / "runtime" / "mod.py").write_text("VALUE = 2\n", encoding="utf-8")
    calls = _mock_installed(monkeypatch, installed)
    monkeypatch.setattr(sys, "argv", ["sync_installed_pkg.py", str(root)])

    assert _sync_pkg.main() == 0
    assert calls == [root]
