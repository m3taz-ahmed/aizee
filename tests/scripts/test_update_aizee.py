"""Tests for scripts/update_aizee.py source→mirror sync helpers."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "update_aizee", Path(__file__).resolve().parent.parent.parent / "scripts" / "update_aizee.py"
)
assert _SPEC is not None and _SPEC.loader is not None
_update_aizee = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_update_aizee)

source_version = _update_aizee.source_version
write_version_stamp = _update_aizee.write_version_stamp
_excluded_dir = _update_aizee._excluded_dir
mirror = _update_aizee.mirror


class TestVersionStamp:
    def test_source_version_reads_config(self, tmp_path: Path) -> None:
        (tmp_path / "config.py").write_text("VERSION = '9.9.9'\n", encoding="utf-8")
        assert source_version(tmp_path) == "9.9.9"

    def test_write_version_stamp_refreshes_excluded_marker(self, tmp_path: Path) -> None:
        marker = tmp_path / ".aizee-version"
        marker.write_text("6.8.0\n", encoding="utf-8")
        assert write_version_stamp(tmp_path, "6.14.0", dry_run=False) is True
        assert marker.read_text(encoding="utf-8") == "6.14.0\n"

    def test_write_version_stamp_dry_run_preserves_marker(self, tmp_path: Path) -> None:
        marker = tmp_path / ".aizee-version"
        marker.write_text("6.8.0\n", encoding="utf-8")
        assert write_version_stamp(tmp_path, "6.14.0", dry_run=True) is False
        assert marker.read_text(encoding="utf-8") == "6.8.0\n"

    def test_windows_batch_refreshes_version_stamp(self) -> None:
        batch = (Path(__file__).resolve().parent.parent.parent / "scripts" / "update_aizee.bat").read_text(encoding="utf-8")
        assert '>"%TARGET%\\.aizee-version" echo %AIZEE_VERSION%' in batch
        assert 'findstr /R /C:"^version *=' in batch


class TestDirectoryExclusions:
    def test_nested_package_tools_are_mirrored(self) -> None:
        assert not _excluded_dir(Path("aizee_mcp") / "tools")

    def test_root_tools_dir_stays_excluded(self) -> None:
        assert _excluded_dir(Path("tools"))

    def test_windows_batch_excludes_only_root_tools(self) -> None:
        batch = (Path(__file__).resolve().parent.parent.parent / "scripts" / "update_aizee.bat").read_text(encoding="utf-8")
        assert '"%SOURCE%\\tools"' in batch

    def test_mirror_copies_nested_tools_but_not_root_tools(self, tmp_path: Path) -> None:
        source = tmp_path / "source"
        target = tmp_path / "target"
        nested = source / "aizee_mcp" / "tools"
        nested.mkdir(parents=True)
        target.mkdir()
        (nested / "codemode_tools.py").write_text("# nested package module\n", encoding="utf-8")
        root_tools = source / "tools"
        root_tools.mkdir()
        (root_tools / "scratch.py").write_text("# local scratch\n", encoding="utf-8")

        mirror(source, target, dry_run=False)

        assert (target / "aizee_mcp" / "tools" / "codemode_tools.py").is_file()
        assert not (target / "tools").exists()

    def test_egg_info_dir_stays_excluded(self) -> None:
        assert _excluded_dir(Path("aizee.egg-info"))

    def test_windows_batch_excludes_egg_info(self) -> None:
        batch = (Path(__file__).resolve().parent.parent.parent / "scripts" / "update_aizee.bat").read_text(encoding="utf-8")
        assert "aizee.egg-info" in batch

    def test_mirror_preserves_target_egg_info(self, tmp_path: Path) -> None:
        source = tmp_path / "source"
        target = tmp_path / "target"
        (source / "aizee.egg-info").mkdir(parents=True)
        (target / "aizee.egg-info").mkdir(parents=True)
        (source / "aizee.egg-info" / "PKG-INFO").write_text("Version: 0.0.0\n", encoding="utf-8")
        (target / "aizee.egg-info" / "PKG-INFO").write_text("Version: 9.9.9\n", encoding="utf-8")

        mirror(source, target, dry_run=False)

        assert (target / "aizee.egg-info" / "PKG-INFO").read_text(encoding="utf-8") == "Version: 9.9.9\n"
