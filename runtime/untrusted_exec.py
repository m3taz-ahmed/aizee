#!/usr/bin/env python3
"""Optional untrusted-code execution via microsandbox (evaluative adapter).

aiZee's enforcement is policy-grade: it decides what MAY run, but the
kernel provides no hard isolation for what runs. microsandbox (Apache-2.0)
runs untrusted code in microVMs — on Windows via the Hypervisor Platform —
and its design adds two disciplines this adapter preserves:

1. **Secrets never enter the sandbox.** No host environment is forwarded
   unless the caller explicitly maps a variable. A sandboxed process that
   is fully compromised still finds no credentials inside.
2. **No silent degradation.** When microsandbox is unavailable this
   adapter does NOT fall back to host execution — a security control that
   silently becomes no control is worse than an honest error. Callers
   decide: block the action, or explicitly choose host execution with the
   policy gate fully aware.

This is an EVALUATIVE adapter: it detects the capability at runtime and
never adds a hard dependency. ``pip install microsandbox`` or an ``msb``
binary on PATH enables it; nothing breaks without either.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Any

_logger = logging.getLogger(__name__)


class SandboxUnavailableError(RuntimeError):
    """Raised when untrusted execution is requested but no sandbox exists.

    Deliberately NOT a silent fallback: the caller must consciously choose
    between blocking the action and running it on the host with full
    policy visibility.
    """


@dataclass
class ExecResult:
    """Outcome of a sandboxed execution."""

    exit_code: int
    stdout: str
    stderr: str
    backend: str  # which executor produced this result
    timed_out: bool = False


@dataclass
class SandboxCapabilities:
    """What the host can offer — probed once, cached per process."""

    python_sdk: bool = False
    cli_binary: str | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def available(self) -> bool:
        return self.python_sdk or self.cli_binary is not None


def probe_capabilities() -> SandboxCapabilities:
    """Detect microsandbox availability without importing heavy machinery."""
    caps = SandboxCapabilities()
    try:
        import microsandbox  # noqa: F401 - presence probe only

        caps.python_sdk = True
    except ImportError:
        caps.notes.append("python package 'microsandbox' not installed")
    binary = shutil.which("msb")
    if binary:
        caps.cli_binary = binary
    else:
        caps.notes.append("msb CLI not on PATH")
    if not caps.available:
        _logger.info("microsandbox unavailable: %s", "; ".join(caps.notes))
    return caps


class MicrosandboxExecutor:
    """Execute commands inside microsandbox microVMs when available.

    The executor never inherits host environment variables into the
    sandbox: ``env`` is the COMPLETE environment the command sees.
    """

    def __init__(self, capabilities: SandboxCapabilities | None = None) -> None:
        self.caps = capabilities or probe_capabilities()

    @property
    def available(self) -> bool:
        return self.caps.available

    def require_available(self) -> None:
        """Fail loudly rather than degrade silently."""
        if not self.caps.available:
            raise SandboxUnavailableError(
                "microsandbox unavailable ("
                + "; ".join(self.caps.notes)
                + ") — refusing to silently fall back to host execution. "
                "Install the microsandbox package or msb CLI, or make an "
                "explicit policy decision to run on the host."
            )

    def execute(
        self,
        command: list[str],
        *,
        timeout: float = 60.0,
        env: dict[str, str] | None = None,
        memory_mb: int = 512,
    ) -> ExecResult:
        """Run *command* inside a fresh microVM.

        ``env`` is the complete sandbox environment — empty by default,
        which is the security point: credentials must be consciously
        mapped in, never inherited by accident.
        """
        self.require_available()
        if not command or not all(isinstance(part, str) for part in command):
            raise ValueError("command must be a non-empty list of strings")
        if self.caps.cli_binary is not None:
            return self._execute_cli(command, timeout=timeout, env=env or {}, memory_mb=memory_mb)
        return self._execute_sdk(command, timeout=timeout, env=env or {}, memory_mb=memory_mb)

    def _execute_cli(
        self, command: list[str], *, timeout: float, env: dict[str, str], memory_mb: int
    ) -> ExecResult:
        """CLI backend: msb run with an ephemeral sandbox."""
        if self.caps.cli_binary is None:  # guarded by execute()
            raise RuntimeError("CLI backend selected without a CLI binary")
        cli_cmd = [self.caps.cli_binary, "run", "--rm", "--memory", str(memory_mb)]
        for key, value in env.items():
            cli_cmd.extend(["--env", f"{key}={value}"])
        cli_cmd.extend(["--", *command])
        try:
            proc = subprocess.run(
                cli_cmd, capture_output=True, text=True, timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            return ExecResult(
                exit_code=-1,
                stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
                stderr="execution timed out",
                backend="msb-cli",
                timed_out=True,
            )
        return ExecResult(
            exit_code=proc.returncode, stdout=proc.stdout, stderr=proc.stderr, backend="msb-cli"
        )

    def _execute_sdk(
        self, command: list[str], *, timeout: float, env: dict[str, str], memory_mb: int
    ) -> ExecResult:
        """Python SDK backend — imported lazily so the probe stays cheap.

        Written against the pyi-documented SDK surface: ``Sandbox.local()``
        yields the sandbox manager, ``create(name, ...)`` boots a microVM,
        ``sandbox.exec(cmd, args, env=..., timeout=...)`` returns an
        ``ExecOutput`` with ``exit_code``/``stdout_text``/``stderr_text``,
        and the sandbox is removed afterwards so ephemeral executions never
        accumulate state on the host.
        """
        try:
            import microsandbox
        except ImportError as exc:  # pragma: no cover - probe guarantees this path unreachable
            raise SandboxUnavailableError("microsandbox SDK vanished after probe") from exc
        # The SDK surface is async-first; the adapter presents a sync
        # interface because aiZee's enforcement path is synchronous.
        import asyncio
        import uuid

        async def _run() -> Any:
            sandboxes = microsandbox.Sandbox.local()
            name = f"aizee-exec-{uuid.uuid4().hex[:12]}"
            sandbox = await sandboxes.create(name, memory=memory_mb)
            try:
                return await sandbox.exec(command[0], command[1:], env=env, timeout=timeout)
            finally:
                # Ephemeral discipline: an execution never leaves a VM behind.
                try:
                    await sandboxes.remove(name)
                except Exception:
                    _logger.warning("microsandbox: failed to remove %s", name)

        try:
            output = asyncio.run(_run())
        except TypeError as exc:
            # SDK signature drift surfaces here — fail loudly, never guess.
            raise SandboxUnavailableError(f"microsandbox SDK interface mismatch: {exc}") from exc
        return ExecResult(
            exit_code=getattr(output, "exit_code", 0),
            stdout=getattr(output, "stdout_text", "") or "",
            stderr=getattr(output, "stderr_text", "") or "",
            backend="msb-sdk",
        )
