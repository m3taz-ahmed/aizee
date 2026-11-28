"""Regression tests for scripts/aizee_mcp_wrapper.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "aizee_mcp_wrapper",
    Path(__file__).resolve().parent.parent.parent / "scripts" / "aizee_mcp_wrapper.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_wrapper = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_wrapper)


class TestDiscoverRoot:
    def test_env_root_beats_script_checkout(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        source = tmp_path / "source"
        scripts = source / "scripts"
        scripts.mkdir(parents=True)
        (source / "config.py").write_text("VERSION = '1.0.0'\n", encoding="utf-8")
        mirror = tmp_path / "mirror"
        mirror.mkdir()
        monkeypatch.setenv("AIZEE_ROOT", str(mirror))
        monkeypatch.setattr(_wrapper, "__file__", str(scripts / "aizee_mcp_wrapper.py"))

        assert _wrapper.discover_root() == str(mirror.resolve())

    def test_script_checkout_is_fallback_without_env(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        source = tmp_path / "source"
        scripts = source / "scripts"
        scripts.mkdir(parents=True)
        (source / "config.py").write_text("VERSION = '1.0.0'\n", encoding="utf-8")
        monkeypatch.delenv("AIZEE_ROOT", raising=False)
        monkeypatch.setattr(_wrapper, "__file__", str(scripts / "aizee_mcp_wrapper.py"))
        monkeypatch.chdir(tmp_path)

        assert _wrapper.discover_root() == str(source.resolve())


class TestMain:
    def test_server_exit_code_is_propagated(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        class Completed:
            returncode = 23

        monkeypatch.setattr(_wrapper, "_reexec_if_missing_deps", lambda: None)
        monkeypatch.setattr(_wrapper, "discover_root", lambda: str(tmp_path))
        monkeypatch.setattr(_wrapper.subprocess, "run", lambda *args, **kwargs: Completed())

        with pytest.raises(SystemExit) as exc_info:
            _wrapper.main()

        assert exc_info.value.code == 23
