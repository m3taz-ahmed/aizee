#!/usr/bin/env python3
"""Manage the local ``aizee`` hostname for the aiZee dashboard.

Installs or removes a managed hosts-file block mapping ``aizee`` to
``127.0.0.1`` so the dashboard is reachable at ``http://aizee:19265/``.

Usage:
    python scripts/aizee_hostname.py status|install|remove \\
        [--root ROOT] [--hosts-file PATH] [--json] [--elevate]

Exit codes:
    0 = success / already correct
    1 = unexpected error
    2 = conflict or malformed marker state (refused, or leftover after removal)
    3 = permission denied / elevation unavailable or declined

Safety contract:

- Before any mutation the original hosts bytes are backed up to
  ``<root>/state/hosts-backup-<timestamp>-<pid>.txt`` (when the file exists).
- ``--elevate`` makes a best-effort, OS-appropriate privilege escalation
  for install/remove **only after a direct permission failure**. Windows
  uses a generated temporary cmd+ps1 runner with PowerShell
  ``Start-Process -Verb RunAs -Wait`` (a UAC prompt appears; declining it
  is reported, never hidden). POSIX uses ``sudo`` when available.
- Success is never fabricated: after any elevation attempt the hosts file
  is re-inspected and the verified state is what gets reported.
- No secrets are ever printed; output contains only paths and states.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# Scripts execute with scripts/ as sys.path[0]; insert the repo root so
# `runtime` and `config` are importable regardless of invocation cwd.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import config  # noqa: E402
from runtime.local_hostname import (  # noqa: E402
    DASHBOARD_PORT,
    HOSTNAME,
    HostsInspection,
    HostsWriteResult,
    default_hosts_path,
    inspect_hosts_file,
    install_hosts_file,
    remove_hosts_file,
)

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_REFUSED = 2
EXIT_PERMISSION = 3

DASHBOARD_URL = f"http://{HOSTNAME}:{DASHBOARD_PORT}/"
_SCRIPT = Path(__file__).resolve()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _exit_for_state(state: str) -> int:
    """Map a result/inspection state to a CLI exit code."""
    if state in ("managed", "absent", "external-loopback"):
        return EXIT_OK
    if state in ("conflict", "malformed"):
        return EXIT_REFUSED
    if state == "permission-denied":
        return EXIT_PERMISSION
    return EXIT_ERROR


def backup_hosts_file(root: Path, hosts_path: Path) -> Path | None:
    """Copy the current hosts bytes into ``<root>/state/``.

    Returns the backup path, or None when the hosts file does not exist
    or cannot be read (the mutation itself will surface the read error).
    """
    try:
        data = hosts_path.read_bytes()
    except OSError:
        return None
    state_dir = root / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y%m%d-%H%M%S")
    backup = state_dir / f"hosts-backup-{timestamp}-{os.getpid()}.txt"
    backup.write_bytes(data)
    return backup


def _inspection_payload(inspection: HostsInspection) -> dict[str, object]:
    """JSON-safe view of an inspection."""
    return {
        "state": inspection.state,
        "exists": inspection.exists,
        "resolves": inspection.resolves,
        "managed_blocks": inspection.managed_blocks,
        "malformed": inspection.malformed,
        "unmanaged_loopback": inspection.unmanaged_loopback,
        "managed_canonical": inspection.managed_canonical,
        "conflicts": list(inspection.conflicts),
        "detail": inspection.detail,
    }


def _emit(payload: dict[str, object], json_mode: bool) -> None:
    """Print the outcome payload in JSON or human-readable form."""
    if json_mode:
        print(json.dumps(payload, indent=2, sort_keys=True))
        return
    print(f"command:  {payload.get('command')}")
    print(f"state:    {payload.get('state')}")
    if "changed" in payload:
        print(f"changed:  {payload.get('changed')}")
    print(f"detail:   {payload.get('detail')}")
    print(f"hosts:    {payload.get('path')}")
    if payload.get("backup"):
        print(f"backup:   {payload.get('backup')}")
    if payload.get("elevated"):
        print("elevated: yes")
    print(f"exit:     {payload.get('exit_code')}")
    print(f"dashboard url after install: {DASHBOARD_URL}")


# ---------------------------------------------------------------------------
# Elevation (best effort — always verified by re-inspection afterwards)
# ---------------------------------------------------------------------------


def _child_argv(command: str, hosts_path: Path, root: Path) -> list[str]:
    """Build the privileged child invocation of this very script."""
    return [
        sys.executable,
        str(_SCRIPT),
        command,
        "--hosts-file",
        str(hosts_path),
        "--root",
        str(root),
        "--elevated-child",
        "--json",
    ]


def _elevate_posix(command: str, hosts_path: Path, root: Path) -> str:
    """Re-run the operation via sudo. Returns a detail note for output."""
    sudo = shutil.which("sudo")
    if sudo is None:
        return "elevation unavailable: sudo not found on this system"
    argv = [sudo, *_child_argv(command, hosts_path, root)]
    try:
        subprocess.run(argv, timeout=300, check=False)
    except OSError as exc:
        return f"elevation failed to launch: {exc}"
    except subprocess.TimeoutExpired:
        return "elevation timed out waiting for the privileged process"
    return "elevated process finished (sudo); outcome verified by re-inspection"


def _ps_quote(value: str) -> str:
    """Quote a literal for generated PowerShell scripts."""
    return "'" + value.replace("'", "''") + "'"


def _elevate_windows(command: str, hosts_path: Path, root: Path) -> str:
    """Re-run the operation through a UAC-elevated PowerShell child.

    The child is a generated PowerShell script, avoiding the fragile nested
    quoting of a ``cmd.exe`` intermediary. The child records its output and
    exit code; the launcher only performs ``Start-Process -Verb RunAs -Wait``.
    """
    tmpdir = Path(tempfile.mkdtemp(prefix="aizee-hostname-elevate-"))
    try:
        log_file = tmpdir / "elevated-output.txt"
        exit_file = tmpdir / "elevated-exitcode.txt"
        child_ps1 = tmpdir / "elevated-child.ps1"
        launcher_ps1 = tmpdir / "elevate-launcher.ps1"
        child_argv = _child_argv(command, hosts_path, root)
        child_args = ",\n".join(_ps_quote(part) for part in child_argv[1:])
        child_ps1.write_text(
            "$arguments = @(\n" + child_args + "\n)\n"
            "try {\n"
            f"  & {_ps_quote(child_argv[0])} @arguments *> {_ps_quote(str(log_file))}\n"
            "  $code = $LASTEXITCODE\n"
            "  if ($null -eq $code) { $code = 0 }\n"
            "} catch {\n"
            f"  $_ | Out-File -FilePath {_ps_quote(str(log_file))} -Append -Encoding utf8\n"
            "  $code = 1\n"
            "}\n"
            f"[System.IO.File]::WriteAllText({_ps_quote(str(exit_file))}, [string]$code)\n"
            "exit $code\n",
            encoding="utf-8",
        )
        launcher_args = ",".join(
            _ps_quote(part)
            for part in ("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(child_ps1))
        )
        launcher_ps1.write_text(
            "try {\n"
            "  Start-Process -FilePath 'powershell.exe' -Verb RunAs -Wait "
            f"-ArgumentList @({launcher_args})\n"
            "  exit 0\n"
            "} catch {\n"
            "  exit 5\n"
            "}\n",
            encoding="utf-8",
        )
        try:
            proc = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(launcher_ps1),
                ],
                capture_output=True,
                text=True,
                timeout=600,
                check=False,
            )
        except OSError as exc:
            return f"elevation failed to launch: {exc}"
        except subprocess.TimeoutExpired:
            return "elevation timed out waiting for the UAC prompt"
        if proc.returncode == 5:
            return "elevation declined at the UAC prompt or failed to start"
        if not exit_file.exists():
            return "elevated runner produced no exit marker; treating as declined/failed"
        try:
            child_exit = int(exit_file.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            child_exit = -1
        log_ref = "log unavailable"
        try:
            state_dir = root / "state"
            state_dir.mkdir(parents=True, exist_ok=True)
            retained_log = state_dir / "hostname-elevated-last.log"
            if log_file.exists():
                shutil.copyfile(log_file, retained_log)
            log_ref = str(retained_log)
        except OSError:
            pass
        return (
            f"elevated process finished (UAC child exit {child_exit}; log {log_ref}); "
            "outcome verified by re-inspection"
        )
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _elevate(command: str, hosts_path: Path, root: Path) -> str:
    """Dispatch to the OS-appropriate best-effort elevation mechanism."""
    if os.name == "nt":
        return _elevate_windows(command, hosts_path, root)
    return _elevate_posix(command, hosts_path, root)


def _verify_install(hosts_path: Path) -> tuple[int, str]:
    """Re-inspect after an elevated install; return (exit_code, detail)."""
    post = inspect_hosts_file(hosts_path)
    if post.state in ("managed", "external-loopback"):
        return EXIT_OK, f"verified after elevation: {post.detail}"
    if post.state in ("conflict", "malformed"):
        return EXIT_REFUSED, f"elevated install refused: {post.detail}"
    return EXIT_PERMISSION, "elevation declined or ineffective: hosts file unchanged/unreadable"


def _verify_remove(hosts_path: Path) -> tuple[int, str]:
    """Re-inspect after an elevated removal; return (exit_code, detail)."""
    post = inspect_hosts_file(hosts_path)
    if post.state == "permission-denied":
        return EXIT_PERMISSION, "cannot verify removal: hosts file unreadable after elevation"
    if post.managed_blocks > 0:
        return EXIT_PERMISSION, "elevation declined or ineffective: managed block still present"
    if post.state == "malformed":
        return EXIT_REFUSED, "managed block removed but malformed marker content remains"
    if post.state == "conflict":
        return EXIT_REFUSED, f"managed block removed; unmanaged conflict remains: {post.detail}"
    return EXIT_OK, f"verified after elevation: {post.detail}"


# ---------------------------------------------------------------------------
# Command implementations
# ---------------------------------------------------------------------------


def _cmd_status(hosts_path: Path, json_mode: bool) -> int:
    """Report the current aizee hostname state without mutating anything."""
    inspection = inspect_hosts_file(hosts_path)
    exit_code = _exit_for_state(inspection.state)
    payload: dict[str, object] = {
        "command": "status",
        "path": str(hosts_path),
        "exit_code": exit_code,
        "dashboard_url": DASHBOARD_URL,
        **_inspection_payload(inspection),
    }
    _emit(payload, json_mode)
    return exit_code


def _mutation_backup_needed(command: str, pre: HostsInspection) -> bool:
    """True when the upcoming operation is expected to write the file."""
    if not pre.exists:
        return False
    if command == "install":
        if pre.state == "absent":
            return True
        return pre.state == "managed" and not pre.managed_canonical
    return pre.managed_blocks > 0


def _cmd_mutate(
    command: str,
    hosts_path: Path,
    root: Path,
    json_mode: bool,
    elevate: bool,
    elevated_child: bool,
) -> int:
    """Install or remove the managed block, with backup + elevation."""
    mutate = install_hosts_file if command == "install" else remove_hosts_file

    pre = inspect_hosts_file(hosts_path)
    backup: Path | None = None
    if _mutation_backup_needed(command, pre):
        try:
            backup = backup_hosts_file(root, hosts_path)
        except OSError as exc:
            # Fail closed: never mutate without a successful backup.
            refusal = {
                "command": command,
                "state": "error",
                "changed": False,
                "path": str(hosts_path),
                "detail": f"refusing to mutate without a backup: {exc}",
                "backup": None,
                "elevated": False,
                "elevated_child": elevated_child,
                "exit_code": EXIT_ERROR,
                "dashboard_url": DASHBOARD_URL,
            }
            _emit(refusal, json_mode)
            return EXIT_ERROR

    result: HostsWriteResult = mutate(hosts_path)

    elevated = False
    exit_code = _exit_for_state(result.state)
    detail = result.detail

    if (
        result.state == "permission-denied"
        and elevate
        and not elevated_child
    ):
        elevated = True
        note = _elevate(command, hosts_path, root)
        verify = _verify_install if command == "install" else _verify_remove
        exit_code, verify_detail = verify(hosts_path)
        detail = f"{note}; {verify_detail}"
        state = inspect_hosts_file(hosts_path).state
    else:
        state = result.state
        if result.state == "permission-denied" and not elevate:
            detail = f"{result.detail} - re-run as administrator/root or pass --elevate"

    payload: dict[str, object] = {
        "command": command,
        "state": state,
        "changed": result.changed,
        "path": str(hosts_path),
        "detail": detail,
        "backup": str(backup) if backup is not None else None,
        "elevated": elevated,
        "elevated_child": elevated_child,
        "exit_code": exit_code,
        "dashboard_url": DASHBOARD_URL,
    }
    _emit(payload, json_mode)
    return exit_code


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="aizee_hostname",
        description="Manage the local 'aizee' hosts entry for the aiZee dashboard.",
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=None, help="aiZee root for state/ backups")
    common.add_argument("--hosts-file", default=None, help="override the hosts file path")
    common.add_argument("--json", action="store_true", help="machine-readable output")
    common.add_argument(
        "--elevate",
        action="store_true",
        help="best-effort privilege escalation after a direct permission failure",
    )
    common.add_argument(
        "--elevated-child",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "install", "remove"):
        sub.add_parser(name, parents=[common], help=f"{name} the aizee hosts entry")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    args = build_parser().parse_args(argv)
    try:
        root = Path(args.root) if args.root else config.discover_root()
        hosts_path = Path(args.hosts_file) if args.hosts_file else default_hosts_path()
        if args.command == "status":
            return _cmd_status(hosts_path, args.json)
        return _cmd_mutate(
            args.command,
            hosts_path,
            root,
            args.json,
            args.elevate and not args.elevated_child,
            args.elevated_child,
        )
    except Exception as exc:  # CLI boundary: report cleanly, never traceback-dump
        payload = {
            "command": getattr(args, "command", "unknown"),
            "state": "error",
            "detail": f"unexpected error: {exc.__class__.__name__}: {exc}",
            "exit_code": EXIT_ERROR,
        }
        _emit(payload, bool(getattr(args, "json", False)))
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
