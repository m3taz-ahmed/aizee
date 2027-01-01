"""Tests for the evaluative microsandbox adapter."""

from __future__ import annotations

import subprocess
import sys
import types

import pytest

from runtime.untrusted_exec import (
    ExecResult,
    MicrosandboxExecutor,
    SandboxCapabilities,
    SandboxUnavailableError,
    probe_capabilities,
)


def test_probe_reports_environment() -> None:
    caps = probe_capabilities()
    # This machine has no microsandbox — the probe must report honestly.
    assert isinstance(caps.available, bool)
    if not caps.available:
        assert caps.notes  # reason documented, never silent


def test_probe_detects_python_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    # Branch coverage without a real install: fake the import boundary.
    module = types.ModuleType("microsandbox")
    monkeypatch.setitem(sys.modules, "microsandbox", module)
    monkeypatch.setattr("shutil.which", lambda _name: None)
    caps = probe_capabilities()
    assert caps.python_sdk is True
    assert caps.available is True


def test_probe_detects_cli_binary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/msb" if name == "msb" else None)
    caps = probe_capabilities()
    assert caps.cli_binary == "/usr/bin/msb"
    assert caps.available is True


def test_probe_documents_absence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda _name: None)
    # Ensure the sdk import really fails even if a fake leaked into modules.
    monkeypatch.delitem(sys.modules, "microsandbox", raising=False)
    caps = probe_capabilities()
    if not caps.python_sdk:  # machine-dependent, but the note contract holds
        assert any("microsandbox" in note for note in caps.notes)


def test_unavailable_raises_not_falls_back() -> None:
    # The security posture in one test: no silent host execution, ever.
    executor = MicrosandboxExecutor(SandboxCapabilities(notes=["nothing here"]))
    assert executor.available is False
    with pytest.raises(SandboxUnavailableError, match="refusing to silently fall back"):
        executor.execute(["echo", "hi"])


def test_capabilities_available_logic() -> None:
    assert SandboxCapabilities(python_sdk=True).available is True
    assert SandboxCapabilities(cli_binary="/usr/bin/msb").available is True
    assert SandboxCapabilities().available is False


def test_empty_command_rejected() -> None:
    executor = MicrosandboxExecutor(SandboxCapabilities(cli_binary="/bin/msb"))
    with pytest.raises(ValueError, match="non-empty"):
        executor.execute([])
    with pytest.raises(ValueError, match="non-empty"):
        executor.execute(["ok", 42])  # type: ignore[list-item]


def test_cli_backend_command_construction(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        captured.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="out", stderr="err")

    monkeypatch.setattr(subprocess, "run", fake_run)
    executor = MicrosandboxExecutor(SandboxCapabilities(cli_binary="/bin/msb"))
    result = executor.execute(["echo", "hello"], env={"A": "1"}, memory_mb=256)
    assert result.exit_code == 0
    assert result.backend == "msb-cli"
    assert result.stdout == "out"
    cmd = captured[0]
    assert cmd[0] == "/bin/msb"
    assert "--rm" in cmd  # ephemeral sandbox discipline
    # Secrets scoping: exactly the declared env, nothing inherited.
    env_idx = cmd.index("--env")
    assert cmd[env_idx + 1] == "A=1"
    assert cmd[-2:] == ["echo", "hello"]


def test_cli_backend_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout"), output="partial")

    monkeypatch.setattr(subprocess, "run", fake_run)
    executor = MicrosandboxExecutor(SandboxCapabilities(cli_binary="/bin/msb"))
    result = executor.execute(["sleep", "999"], timeout=1)
    assert result.timed_out is True
    assert result.exit_code == -1
    assert result.stdout == "partial"


def test_cli_backend_missing_binary_fails_closed() -> None:
    executor = MicrosandboxExecutor(SandboxCapabilities(cli_binary="/bin/msb"))
    executor.caps.cli_binary = None
    with pytest.raises(RuntimeError, match="without a CLI binary"):
        executor._execute_cli(["true"], timeout=1, env={}, memory_mb=128)


# -- SDK backend with a pyi-faithful fake module ------------------------------------


class _FakeExecOutput:
    exit_code = 7
    stdout_text = "sdk-out"
    stderr_text = "sdk-err"


class _FakeSandbox:
    def __init__(self) -> None:
        self.exec_calls: list = []

    async def exec(self, cmd, args, *, env=None, timeout=None):
        self.exec_calls.append((cmd, args, env, timeout))
        return _FakeExecOutput()


class _FakeSandboxes:
    def __init__(self) -> None:
        self.sandbox = _FakeSandbox()
        self.removed: list[str] = []
        self.create_kwargs: dict = {}

    async def create(self, name, **kwargs):
        self.create_kwargs = kwargs
        return self.sandbox

    async def remove(self, name):
        self.removed.append(name)


def _install_fake_sdk(monkeypatch: pytest.MonkeyPatch) -> _FakeSandboxes:
    sandboxes = _FakeSandboxes()
    module = types.ModuleType("microsandbox")

    class _SandboxNS:
        @staticmethod
        def local():
            return sandboxes

    module.Sandbox = _SandboxNS  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "microsandbox", module)
    return sandboxes


def test_sdk_backend_flow(monkeypatch: pytest.MonkeyPatch) -> None:
    sandboxes = _install_fake_sdk(monkeypatch)
    executor = MicrosandboxExecutor(SandboxCapabilities(python_sdk=True))
    result = executor.execute(["ls", "-la"], env={"K": "V"}, timeout=5)
    assert result.exit_code == 7
    assert result.stdout == "sdk-out"
    assert result.stderr == "sdk-err"
    assert result.backend == "msb-sdk"
    # exec received the split command and the scoped env.
    cmd, args, env, timeout = sandboxes.sandbox.exec_calls[0]
    assert cmd == "ls"
    assert args == ["-la"]
    assert env == {"K": "V"}
    assert timeout == 5
    # Ephemeral discipline: the sandbox was removed after execution.
    assert len(sandboxes.removed) == 1
    assert sandboxes.removed[0].startswith("aizee-exec-")


def test_sdk_removal_failure_does_not_mask_result(monkeypatch: pytest.MonkeyPatch) -> None:
    sandboxes = _install_fake_sdk(monkeypatch)

    async def failing_remove(name):
        raise RuntimeError("hypervisor stuck")

    sandboxes.remove = failing_remove  # type: ignore[method-assign]
    executor = MicrosandboxExecutor(SandboxCapabilities(python_sdk=True))
    result = executor.execute(["true"])
    assert result.backend == "msb-sdk"  # result survives cleanup failure


def test_sdk_interface_drift_fails_loudly(monkeypatch: pytest.MonkeyPatch) -> None:
    sandboxes = _install_fake_sdk(monkeypatch)

    async def drifting_create(name, **kwargs):
        raise TypeError("unexpected keyword argument 'memory'")

    sandboxes.create = drifting_create  # type: ignore[method-assign]
    executor = MicrosandboxExecutor(SandboxCapabilities(python_sdk=True))
    with pytest.raises(SandboxUnavailableError, match="interface mismatch"):
        executor.execute(["true"])


def test_exec_result_dataclass() -> None:
    r = ExecResult(exit_code=0, stdout="o", stderr="e", backend="test")
    assert r.timed_out is False
