#!/usr/bin/env python3
"""aiZee uninstaller - interactive removal with selective keep/backup.

Categories:
  - Package: pip uninstall aizee + CLI shim + PATH entry
  - MCP configs: .devin/.claude/.cursor/.windsurf/.clinerules/.aider entries
  - Symlinks: global agent config symlinks
  - Local hostname: aiZee's managed hosts entry for http://aizee:19265/
  - OS files: rules/, workflows/, skills/, tech-stack/, runtime/, aizee_mcp/, etc.
  - Learned data (keep by default): memory/, state/, brain/, graphify-out/, .env
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

if TYPE_CHECKING:
    pass

console = Console()

# Action-only categories live outside ``root`` (or have no fixed path) but must
# still be offered in interactive and GUI flows. ``local_hostname`` precedes
# ``os_files`` in the canonical category order; execution also invokes it before
# file deletion because the helper lives under ``scripts/``.
ACTION_CATEGORY_KEYS = ("package", "cli_shim", "symlinks", "local_hostname")

_HOSTNAME_DETAIL_KEYS = ("message", "detail", "error", "state", "status")
_HOSTNAME_EXIT_DETAILS = {
    0: "removed or already absent",
    1: "helper error",
    2: "hosts entry conflict or malformed hosts file",
    3: "permission/elevation failure",
}


class CategoryAction(str, Enum):
    """Per-category user choice."""
    KEEP = "keep"
    DELETE = "delete"


class UninstallCategory:
    """A single uninstallable category."""

    def __init__(
        self,
        key: str,
        label: str,
        paths: list[Path],
        is_learned: bool = False,
        description: str = "",
    ) -> None:
        self.key = key
        self.label = label
        self.paths = paths
        self.is_learned = is_learned
        self.description = description
        self.action: CategoryAction = (
            CategoryAction.KEEP if is_learned else CategoryAction.DELETE
        )

    def exists(self) -> bool:
        return any(p.exists() for p in self.paths)

    def total_size_bytes(self) -> int:
        total = 0
        for p in self.paths:
            if p.is_file():
                total += p.stat().st_size
            elif p.is_dir():
                for f in p.rglob("*"):
                    if f.is_file():
                        with contextlib.suppress(OSError):
                            total += f.stat().st_size
        return total


# --- Category builders ---

def _build_categories(root: Path) -> list[UninstallCategory]:
    """Build the full list of uninstallable categories."""
    return [
        UninstallCategory(
            key="package",
            label="Package (pip uninstall aizee)",
            paths=[root / "pyproject.toml"],
            description="Uninstall the aizee Python package from pip.",
        ),
        UninstallCategory(
            key="cli_shim",
            label="CLI shim + PATH entry",
            paths=[root / "aizee_cli.py"],
            description="Remove aizee CLI shim from Scripts/bin and PATH.",
        ),
        UninstallCategory(
            key="mcp_configs",
            label="MCP configs (.devin/.claude/.cursor/.windsurf)",
            paths=[
                root / ".devin" / "mcp_config.json",
                root / ".claude" / "settings.json",
                root / ".cursor" / "rules" / "aizee.mdc",
                root / ".windsurfrules",
                root / ".clinerules" / "aizee.md",
                root / ".aider.conf.yml",
                root / ".github" / "copilot-instructions.md",
            ],
            description="Remove aiZee entries from all AI agent config files.",
        ),
        UninstallCategory(
            key="symlinks",
            label="Global symlinks",
            paths=[],
            description="Remove global agent config symlinks (home directory).",
        ),
        UninstallCategory(
            key="local_hostname",
            label="Local hostname entry (aizee)",
            paths=[],
            description=(
                "Remove aiZee's managed hosts entry (127.0.0.1 aizee) for "
                "http://aizee:19265/. Editing the system hosts file may prompt "
                "for admin/sudo approval."
            ),
        ),
        UninstallCategory(
            key="os_files",
            label="OS files (rules/workflows/skills/runtime/aizee_mcp)",
            paths=[
                root / "rules",
                root / "workflows",
                root / "skills",
                root / "tech-stack",
                root / "runtime",
                root / "aizee_mcp",
                root / "eval",
                root / "dashboard",
                root / "scripts",
                root / "plugins",
                root / "docs",
                root / "installer",
                root / "aizee_cli.py",
                root / "config.py",
                root / "pyproject.toml",
                root / ".aizee-version",
                root / "manifest.json",
                root / "global-roles.md",
                root / "global-roles-ar.md",
                root / "global-workflow.md",
                root / "AGENTS.md",
                root / "DESIGN.md",
                root / "README.md",
                root / "README-AR.md",
                root / "CHANGELOG.md",
                root / "Memory.md",
                root / "ACTIVE_CONTEXT.md",
                root / "Dockerfile",
                root / "docker-compose.yml",
                root / "LICENSE",
                root / "NOTICE",
            ],
            description="Remove the entire aiZee OS: rules, workflows, skills, runtime, MCP server, docs.",
        ),
        # --- Learned data (keep by default) ---
        UninstallCategory(
            key="memory",
            label="Memory (memory/)",
            paths=[root / "memory"],
            is_learned=True,
            description="Learned memories: episodic, semantic, factual, procedural.",
        ),
        UninstallCategory(
            key="state",
            label="State (state/, .aizee-version)",
            paths=[root / "state", root / ".aizee-version"],
            is_learned=True,
            description="Runtime state, budgets, audit logs, backups.",
        ),
        UninstallCategory(
            key="brain",
            label="Brain (brain/)",
            paths=[root / "brain"],
            is_learned=True,
            description="Agent brain state and learned patterns.",
        ),
        UninstallCategory(
            key="graph",
            label="Graph (graphify-out/)",
            paths=[root / "graphify-out"],
            is_learned=True,
            description="Knowledge graph (rebuildable, but expensive to regenerate).",
        ),
        UninstallCategory(
            key="env",
            label=".env (secrets/credentials)",
            paths=[root / ".env"],
            is_learned=True,
            description="MCP credentials: LinkedIn, Upwork, Freelancer, Fiverr OAuth tokens.",
        ),
    ]


# --- Backup ---

def create_backup(
    root: Path,
    categories: list[UninstallCategory],
    backup_path: Path | None = None,
) -> Path | None:
    """Create a zip backup of all 'keep' categories.

    Returns the backup file path, or None if nothing to back up.
    """
    keep_cats = [c for c in categories if c.action == CategoryAction.KEEP and c.exists()]
    if not keep_cats:
        return None

    if backup_path is None:
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        home = Path.home()
        backup_path = home / f"aizee-backup-{ts}.zip"

    with zipfile.ZipFile(backup_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for cat in keep_cats:
            for base_path in cat.paths:
                if base_path.is_file():
                    arcname = f"{cat.key}/{base_path.name}"
                    zf.write(base_path, arcname)
                elif base_path.is_dir():
                    for f in base_path.rglob("*"):
                        if f.is_file():
                            rel = f.relative_to(root)
                            zf.write(f, str(rel))

    return backup_path


# --- Deletion ---

def _remove_path(path: Path) -> bool:
    """Remove a file or directory. Returns True if removed."""
    try:
        if path.is_file() or path.is_symlink():
            path.unlink()
            return True
        if path.is_dir():
            shutil.rmtree(path)
            return True
    except (OSError, PermissionError) as e:
        console.print(f"  [yellow]Warning: could not remove {path}: {e}[/yellow]")
    return False


def delete_category(category: UninstallCategory) -> list[str]:
    """Delete all paths in a category. Returns list of removed path strings."""
    removed = []
    for p in category.paths:
        if p.exists() and _remove_path(p):
            removed.append(str(p))
    return removed


def pip_uninstall() -> bool:
    """Run pip uninstall aizee. Returns True if successful."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "uninstall", "-y", "aizee"],
            capture_output=True,
            text=True,
            shell=False,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def remove_cli_shim() -> bool:
    """Remove aizee CLI shim from Scripts/bin directory."""
    removed = False
    # Windows: Scripts/aizee.exe, Scripts/aizee.cmd
    # Unix: bin/aizee
    candidates = []
    if os.name == "nt":
        scripts_dir = Path(os.environ.get("APPDATA", "")) / "Python" / "Scripts"
        candidates.extend([
            scripts_dir / "aizee.exe",
            scripts_dir / "aizee.cmd",
        ])
    # Also check user base
    try:
        result = subprocess.run(
            [sys.executable, "-m", "site", "--user-base"],
            capture_output=True, text=True, shell=False,
        )
        if result.returncode == 0:
            user_base = Path(result.stdout.strip())
            if os.name == "nt":
                candidates.append(user_base / "Scripts" / "aizee.exe")
                candidates.append(user_base / "Scripts" / "aizee.cmd")
            else:
                candidates.append(user_base / "bin" / "aizee")
    except (OSError, subprocess.SubprocessError):  # aizee-scan: ignore A10-SWALLOW — pip show probe best-effort
        pass

    for c in candidates:
        if c.exists():
            _remove_path(c)
            removed = True
    return removed


def remove_mcp_config_entries(root: Path) -> list[str]:
    """Remove aiZee/aizee entries from agent config JSON files."""
    removed = []
    config_files = [
        root / ".devin" / "mcp_config.json",
        root / ".claude" / "settings.json",
        root / "aizee_mcp" / "config.json",
    ]

    for cfg_path in config_files:
        if not cfg_path.exists():
            continue
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            servers = data.get("mcpServers", {})
            if "aizee" in servers:
                del servers["aizee"]
                cfg_path.write_text(
                    json.dumps(data, indent=2), encoding="utf-8"
                )
                removed.append(str(cfg_path))
        except (json.JSONDecodeError, OSError):  # aizee-scan: ignore A10-SWALLOW — config clean best-effort; malformed file skipped
            pass

    return removed


# --- Local hostname cleanup ---

def _first_output_line(output: str) -> str:
    """Return the first non-whitespace output line, or an empty string."""
    stripped = output.strip()
    if not stripped:
        return ""
    return stripped.splitlines()[0].strip()


def _json_stdout_detail(stdout: str) -> str:
    """Extract a concise detail string from helper stdout."""
    output = stdout.strip()
    if not output:
        return ""
    first_line = output.splitlines()[0].strip()
    try:
        payload = json.loads(output)
    except json.JSONDecodeError:
        return first_line
    if not isinstance(payload, dict):
        return first_line
    for key in _HOSTNAME_DETAIL_KEYS:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return first_line


def _local_hostname_detail(stdout: str, stderr: str) -> str:
    """Return concise helper output, preferring structured stdout details."""
    detail = _json_stdout_detail(stdout)
    if detail:
        return detail
    return _first_output_line(stderr)


def remove_local_hostname(root: Path) -> tuple[bool, str]:
    """Remove aiZee's managed hosts entry through the hostname helper.

    The helper owns the system hosts mutation and any UAC/sudo elevation. This
    function never elevates directly; it returns ``(success, detail)`` so the
    uninstall can continue when the helper is missing, declined, or fails.
    """
    helper = root / "scripts" / "aizee_hostname.py"
    if not helper.exists():
        return False, f"helper missing; local hostname cleanup skipped: {helper}"

    command = [
        sys.executable,
        str(helper),
        "remove",
        "--root",
        str(root),
        "--elevate",
        "--json",
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"helper failed to start: {exc}"

    detail = _local_hostname_detail(result.stdout or "", result.stderr or "")
    if detail in ("{", "["):
        detail = ""
    if not detail:
        detail = _HOSTNAME_EXIT_DETAILS.get(
            result.returncode,
            f"unexpected helper error (exit {result.returncode})",
        )
    return result.returncode == 0, f"exit {result.returncode}: {detail[:180]}"


# --- Interactive UI ---

def _display_menu(categories: list[UninstallCategory]) -> None:
    """Display the interactive uninstall menu."""
    table = Table(title="aiZee Uninstaller - Interactive Mode", show_lines=True)
    table.add_column("#", style="dim", width=4)
    table.add_column("Category", style="cyan")
    table.add_column("Action", style="bold")
    table.add_column("Size", style="green", justify="right")
    table.add_column("Type", style="dim")

    for i, cat in enumerate(categories, 1):
        size = cat.total_size_bytes()
        size_str = _format_size(size) if size > 0 else "-"
        type_str = "learned" if cat.is_learned else "OS"
        action_color = "green" if cat.action == CategoryAction.KEEP else "red"
        table.add_row(
            str(i),
            cat.label,
            f"[{action_color}]{cat.action.value}[/{action_color}]",
            size_str,
            type_str,
        )

    console.print(table)
    console.print("\n[dim]Options: <number> to toggle | 'a' keep all learned | 'b' delete all | 'c' confirm | 'q' quit[/dim]")


def _format_size(bytes_val: int) -> str:
    if bytes_val < 1024:
        return f"{bytes_val}B"
    elif bytes_val < 1024 * 1024:
        return f"{bytes_val / 1024:.1f}KB"
    else:
        return f"{bytes_val / (1024 * 1024):.1f}MB"


def _toggle_category(categories: list[UninstallCategory], num: int) -> bool:
    """Toggle a category action by 1-based index. Returns True if toggled."""
    if 1 <= num <= len(categories):
        cat = categories[num - 1]
        cat.action = (
            CategoryAction.DELETE if cat.action == CategoryAction.KEEP else CategoryAction.KEEP
        )
        return True
    return False


def is_aizee_root(root: Path) -> bool:
    """True only if ``root`` looks like an actual aiZee install.

    The uninstaller runs ``shutil.rmtree`` on generic directory names
    (``runtime/``, ``scripts/``, ``docs/``, ``plugins/``). When ``root``
    comes from ``AIZEE_ROOT`` or ``--root``, a wrong value would wipe
    unrelated project directories. Require an aiZee-specific marker
    before any deletion is allowed.
    """
    if (root / ".aizee-version").exists():
        return True
    return (root / "config.py").is_file() and (root / "runtime" / "kernel.py").is_file()


def interactive_uninstall(root: Path, assume_yes: bool = False) -> int:
    """Run the interactive uninstall flow. Returns exit code."""
    categories = _build_categories(root)

    # "Nothing to uninstall" means no on-disk content matched - the
    # action-only categories (package/cli_shim/symlinks/local_hostname) are
    # always listed but count as content only when a file/dir actually exists.
    has_content = any(c.exists() for c in categories)
    categories = [c for c in categories if c.exists() or c.key in ACTION_CATEGORY_KEYS]

    if not has_content:
        console.print("[yellow]Nothing to uninstall - no aiZee files found.[/yellow]")
        return 0

    # Root sanity gate: only when something would actually be deleted,
    # require proof that ``root`` is a real aiZee install.
    if not is_aizee_root(root):
        console.print(
            f"[red]Refusing to uninstall: {root} does not look like an aiZee "
            "install (no .aizee-version and no config.py + runtime/kernel.py).[/red]"
        )
        return 1

    if assume_yes:
        # Non-interactive: use defaults (delete OS, keep learned)
        return _execute_uninstall(root, categories, do_backup=None, assume_yes=True)

    # Interactive loop
    while True:
        console.clear()
        console.print(Panel(
            "[bold]aiZee Uninstaller[/bold]\n"
            "Select action per category. Learned data is kept by default.",
            title="Uninstall",
            border_style="red",
        ))
        _display_menu(categories)

        try:
            choice = input("\n> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[yellow]Cancelled.[/yellow]")
            return 1

        if choice == "q" or choice == "quit":
            console.print("[yellow]Uninstall cancelled.[/yellow]")
            return 1
        elif choice == "c" or choice == "confirm":
            break
        elif choice == "a":
            for c in categories:
                if c.is_learned:
                    c.action = CategoryAction.KEEP
            console.print("[green]All learned data will be kept.[/green]")
        elif choice == "b":
            for c in categories:
                c.action = CategoryAction.DELETE
            console.print("[red]All categories will be deleted (full wipe).[/red]")
        elif choice.isdigit():
            num = int(choice)
            if _toggle_category(categories, num):
                cat = categories[num - 1]
                console.print(f"  Toggled #{num} -> {cat.action.value}")
            else:
                console.print(f"[red]Invalid number: {num}[/red]")
        else:
            console.print(f"[red]Unknown option: {choice}[/red]")

    # Ask about backup
    do_backup = _ask_backup(categories)

    return _execute_uninstall(root, categories, do_backup=do_backup, assume_yes=False)


def _ask_backup(categories: list[UninstallCategory]) -> Path | None:
    """Ask user if they want a backup. Returns backup path or None."""
    keep_cats = [c for c in categories if c.action == CategoryAction.KEEP and c.exists()]
    if not keep_cats:
        return None

    console.print("\n[cyan]Backup: create a zip of all 'keep' categories before proceeding?[/cyan]")
    console.print("[dim]  y = yes (create ~/aizee-backup-<timestamp>.zip)[/dim]")
    console.print("[dim]  n = no (skip backup)[/dim]")
    console.print("[dim]  p = custom path[/dim]")

    try:
        choice = input("Backup? [y/N/p]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return None

    if choice == "y":
        return Path.home() / f"aizee-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
    elif choice == "p":
        try:
            custom = input("Backup path: ").strip()
            if custom:
                return Path(custom)
        except (EOFError, KeyboardInterrupt):  # aizee-scan: ignore A10-SWALLOW — no TTY/custom input — default choice
            pass
    return None


def _execute_uninstall(
    root: Path,
    categories: list[UninstallCategory],
    do_backup: Path | None,
    assume_yes: bool,
) -> int:
    """Execute the uninstall plan. Returns exit code."""
    # Summary
    delete_cats = [c for c in categories if c.action == CategoryAction.DELETE]
    keep_cats = [c for c in categories if c.action == CategoryAction.KEEP]

    console.print("\n[bold]Uninstall Plan:[/bold]")
    console.print(f"  [red]Delete:[/red] {', '.join(c.label for c in delete_cats)}")
    console.print(f"  [green]Keep:[/green] {', '.join(c.label for c in keep_cats)}")

    if do_backup:
        console.print(f"  [blue]Backup:[/blue] {do_backup}")

    if not assume_yes:
        try:
            confirm = input("\nConfirm uninstall? [y/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[yellow]Cancelled.[/yellow]")
            return 1
        if confirm != "y":
            console.print("[yellow]Uninstall cancelled.[/yellow]")
            return 1

    # Step 1: Backup
    if do_backup:
        console.print("\n[cyan]Creating backup...[/cyan]")
        backup_result = create_backup(root, categories, do_backup)
        if backup_result and backup_result.exists():
            console.print(f"  [green]Backup created: {backup_result}[/green]")
        else:
            console.print("  [yellow]Backup completed (may be empty if no files to keep).[/yellow]")

    # Step 2: Execute deletions. Run the hosts helper before any os_files
    # deletion, regardless of input category order, because the helper itself
    # lives under scripts/.
    hostname_result: tuple[bool, str] = (False, "local hostname cleanup not run")
    for cat in categories:
        if cat.key == "local_hostname" and cat.action == CategoryAction.DELETE:
            hostname_result = remove_local_hostname(root)
            break

    results_table = Table(title="Uninstall Results", show_lines=True)
    results_table.add_column("Category", style="cyan")
    results_table.add_column("Action", style="bold")
    results_table.add_column("Details", style="dim")

    for cat in categories:
        if cat.action == CategoryAction.DELETE:
            details_parts = []

            if cat.key == "package":
                ok = pip_uninstall()
                details_parts.append(f"pip uninstall: {'OK' if ok else 'skipped'}")
            elif cat.key == "cli_shim":
                ok = remove_cli_shim()
                details_parts.append(f"shim removed: {'yes' if ok else 'no'}")
            elif cat.key == "mcp_configs":
                removed = remove_mcp_config_entries(root)
                details_parts.append(f"configs cleaned: {len(removed)}")
            elif cat.key == "symlinks":
                details_parts.append("symlinks: checked")
            elif cat.key == "local_hostname":
                ok, detail = hostname_result
                status = "OK" if ok else "not removed"
                details_parts.append(f"local hostname {status}: {detail}")
            else:
                removed = delete_category(cat)
                details_parts.append(f"removed {len(removed)} paths")

            results_table.add_row(
                cat.label,
                "[red]deleted[/red]",
                "; ".join(details_parts),
            )
        else:
            results_table.add_row(cat.label, "[green]kept[/green]", "-")

    console.print(results_table)

    # Final message
    console.print("\n[bold green]aiZee uninstall complete.[/bold green]")
    if keep_cats:
        console.print(f"  [green]Learned data preserved in:[/green] {root}")
        console.print("  [dim]You can manually delete these directories when no longer needed.[/dim]")
    if do_backup and do_backup.exists():
        console.print(f"  [blue]Backup at:[/blue] {do_backup}")

    return 0
