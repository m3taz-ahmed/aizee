#!/usr/bin/env python3
"""aiZee CLI."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

import config
from runtime.schemas import AizeeError

if TYPE_CHECKING:
    from runtime.kernel import Kernel
    from runtime.session_vault import SessionVault

console = Console()


class CLIInputError(ValueError):
    """Raised when a CLI argument fails validation (bad JSON, wrong type)."""


def _load_json(raw: str, label: str, expected_type: type = dict) -> Any:
    """Parse a JSON CLI argument with a friendly error instead of a traceback."""
    if not raw:
        return expected_type()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CLIInputError(f"Invalid JSON for {label}: {exc}") from exc
    if not isinstance(parsed, expected_type):
        raise CLIInputError(f"{label} must be JSON {expected_type.__name__}, got {type(parsed).__name__}")
    return parsed


def _root(args: argparse.Namespace) -> Path:
    root = args.root if args.root else config.discover_root()
    s = str(root)
    if len(s) > 2 and s[1] == ":" and s[2] not in "/\\":
        raise CLIInputError(
            f"--root {s} is drive-relative — the shell likely ate the "
            "backslashes; quote it or use forward slashes (E:/server/.ai)"
        )
    if not args.root:
        _warn_mirror_divergence(root)
        _warn_install_drift(root)
        _hint_missing_os_root(root)
    return root


_VERSION_RE = re.compile(r'^version\s*=\s*"([^"\n]+)"', re.MULTILINE)


def _root_version(root: Path) -> str | None:
    """Read the resolved root's declared version from its pyproject.toml."""
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return None
    try:
        match = _VERSION_RE.search(pyproject.read_text(encoding="utf-8"))
    except OSError:
        return None
    return match.group(1) if match else None


def _warn_install_drift(root: Path) -> None:
    """Warn when the running code's version lags the resolved root.

    Wheels carry code only — a synced/released OS root at a newer version
    keeps serving stale code paths until the package is reinstalled.
    ``scripts/update_aizee.bat`` reinstalls automatically on sync; this
    warning catches every other drift path."""
    root_version = _root_version(root)
    if root_version is None or root_version == config.VERSION:
        return
    print(
        f"[aizee] warning: running code is v{config.VERSION} but root {root} "
        f"is v{root_version} — reinstall to pick up new code: "
        f'pip install --upgrade "{root}" (scripts\\update_aizee.bat does this on sync)',
        file=sys.stderr,
    )


def _hint_missing_os_root(root: Path) -> None:
    """Hint at bootstrap when the resolved root has no doctrine tree.

    A fresh ``pip install aizee`` resolves the root to site-packages —
    code imports fine but skills/workflows/… do not exist there yet."""
    if (root / "skills").is_dir():
        return
    print(
        f"[aizee] note: {root} has no skills/ — run 'aizee bootstrap --yes' "
        "to materialize the OS root (pip installs ship code only)",
        file=sys.stderr,
    )


def _warn_mirror_divergence(root: Path) -> None:
    """Warn when the resolved root diverges from a source-looking cwd.

    The documented trap: AIZEE_ROOT points at the deployment mirror while the
    user runs commands from the source repo — gates then validate stale
    content silently. Warn only (mirrors legitimately lag); an explicit
    ``--root`` suppresses this since the caller made an informed choice."""
    try:
        cwd = Path.cwd().resolve()
        resolved = Path(root).resolve()
    except OSError:
        return
    if resolved == cwd:
        return
    source_markers = all(
        (cwd / marker).exists() for marker in ("AGENTS.md", "runtime", "aizee_cli.py")
    )
    if not source_markers:
        return
    print(
        f"[aizee] warning: resolved root is {resolved} but cwd {cwd} looks "
        "like the aiZee source repo — commands will run against the resolved "
        "root. Pass --root to select a different root.",
        file=sys.stderr,
    )


def _project_root(args: argparse.Namespace) -> Path:
    project = args.project
    if isinstance(project, Path):
        return project
    return config.discover_project_root()


def _kernel(args: argparse.Namespace) -> Kernel:
    from runtime.kernel import Kernel

    return Kernel(_root(args), _project_root(args))


def cmd_status(args: argparse.Namespace) -> int:
    k = _kernel(args)
    status = k.status()
    table = Table(title=f"aiZee Status (v{status['version']})")
    table.add_column("Property", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Root", status["root"])
    table.add_row("Personas", str(len(status["personas"])))
    table.add_row("Skills", str(len(status["skills"])))
    table.add_row("Workflows", str(len(status["workflows"])))
    table.add_row("Budgets", str(len(status["budgets"])))
    table.add_row("Rules", str(len(status["rules"])))

    # New governance stats (P1-P3)
    fw_rules = status.get("mcp_firewall_rules", 0)
    loop = status.get("loop_detector", {})
    table.add_row("MCP Firewall Rules", str(fw_rules))
    table.add_row("Loop Detector", f"window={loop.get('window', '?')}, blocks={loop.get('blocks', 0)}")

    console.print(table)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    k = _kernel(args)
    action_args = _load_json(args.args, "--args")
    if args.approve:
        action_args["approved"] = True
    result = k.act(args.action, **action_args)
    if result["ok"]:
        console.print(Panel(f"[green]Action '{args.action}' Allowed[/green]\n" + json.dumps(result, indent=2)))
    else:
        console.print(Panel(f"[red]Action '{args.action}' Blocked/Denied[/red]\n" + json.dumps(result, indent=2)))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    k = _kernel(args)
    context = _load_json(args.context, "--context")
    result = k.run_workflow(args.workflow, context)
    print(json.dumps(result, indent=2, default=str))
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    from memory.store import MemoryStore

    root = _project_root(args)
    store = MemoryStore(root)
    results = store.search_hybrid(
        args.query, k=args.limit, kind=args.kind, explain=getattr(args, "explain", False)
    )

    table = Table(title="Hybrid Context Query")
    table.add_column("Kind", style="cyan")
    table.add_column("Source", style="magenta")
    table.add_column("Score", style="green")
    table.add_column("Content")
    for r in results:
        score = f"{r['score']:.4f}" if r["score"] is not None else "-"
        table.add_row(r["kind"], r["source"], score, r["content"][:120])
    console.print(table)
    return 0


def cmd_memory(args: argparse.Namespace) -> int:
    from memory.handoff import scope_root
    from memory.store import MemoryStore

    root = _project_root(args)
    store = MemoryStore(scope_root(getattr(args, "scope", "project"), root))
    if args.subcommand == "search":
        table = Table(title="Memory Search")
        table.add_column("Kind", style="cyan")
        table.add_column("Bank", style="yellow")
        table.add_column("Content")
        for mem in store.search(args.query, args.kind, limit=args.limit, bank=args.bank):
            table.add_row(mem.kind, mem.bank, mem.content[:120])
        console.print(table)
    elif args.subcommand == "banks":
        table = Table(title="Memory Banks")
        table.add_column("Bank", style="cyan")
        table.add_column("Memories", style="green")
        for bank_name, cnt in store.banks().items():
            table.add_row(bank_name, str(cnt))
        console.print(table)
    elif args.subcommand == "reflect":
        result = store.reflect(args.query, bank=args.bank, limit=args.limit)
        if not result.answer:
            console.print("[yellow]No supporting memories found.[/yellow]")
            return 1
        console.print(result.answer)
        console.print(f"[dim]({len(result.supporting)} supporting memories, synthesized={result.synthesized})[/dim]")
    elif args.subcommand == "vector":
        table = Table(title="Vector Search")
        table.add_column("ID", style="cyan")
        table.add_column("Kind", style="cyan")
        table.add_column("Source", style="magenta")
        table.add_column("Score", style="green")
        for vr in store.search_vector(args.query, k=args.limit, kind=args.kind):
            fetched = store.get(vr["id"])
            kind = fetched.kind if fetched else "-"
            source = fetched.source if fetched else "-"
            table.add_row(str(vr["id"]), kind, source, f"{vr['score']:.4f}")
        console.print(table)
    elif args.subcommand == "add":
        if not args.kind or not args.content:
            console.print("[red]--kind and --content are required for 'add'[/red]")
            return 1
        m = store.add(args.kind, args.content, source=args.source or "cli", bank=args.bank or "global")
        console.print(f"[green]Added memory:[/green] {m.id} (bank={m.bank})")
    elif args.subcommand == "handoff":
        from memory.handoff import write_handoff

        body = args.body
        if args.body_file:
            body = Path(args.body_file).read_text(encoding="utf-8")
        if not args.to_harness or not body.strip():
            console.print("[red]handoff requires --to-harness and --body/--body-file[/red]")
            return 1
        try:
            hoff = write_handoff(
                root, args.from_harness, args.to_harness,
                args.title or "untitled", body, scope=args.scope,
            )
        except ValueError as exc:
            console.print(f"[red]{exc}[/red]")
            return 1
        console.print(
            f"[green]Handoff written:[/green] {hoff['id']} → {hoff['path']} "
            f"(scope={hoff['scope']}, memory={hoff['memory_id']})"
        )
    elif args.subcommand == "handoffs":
        from memory.handoff import list_handoffs

        rows = list_handoffs(root, scope=args.scope)
        if not rows:
            console.print("[yellow]No handoffs found.[/yellow]")
            return 0
        table = Table(title=f"Handoffs ({args.scope})")
        table.add_column("ID", style="cyan")
        table.add_column("Title")
        table.add_column("Path", style="dim")
        for h in rows:
            table.add_row(h["id"], h["title"], h["path"])
        console.print(table)
    elif args.subcommand == "instinct-add":
        from memory.instincts import add_instinct

        if not args.trigger or not args.action:
            console.print("[red]instinct-add requires --trigger and --action[/red]")
            return 2
        inst = add_instinct(root, args.trigger, args.action, scope=args.scope)
        console.print(
            f"[green]Instinct '{inst['id']}' recorded[/green] "
            f"(scope={inst['scope']}, confidence={inst['confidence']})"
        )
    elif args.subcommand == "instinct-reinforce":
        from memory.instincts import reinforce

        if not args.instinct_id:
            console.print("[red]instinct-reinforce requires --instinct-id[/red]")
            return 2
        try:
            inst = reinforce(root, args.instinct_id, scope=args.scope)
        except KeyError as exc:
            console.print(f"[red]{exc}[/red]")
            return 1
        msg = (
            f"[green]Instinct reinforced[/green] hits={inst['hits']} "
            f"confidence={inst['confidence']}"
        )
        if inst["promoted"]:
            msg += " [cyan](promoted to user scope)[/cyan]"
        console.print(msg)
    elif args.subcommand == "instincts":
        from memory.instincts import list_instincts

        rows = list_instincts(root, scope=args.scope, min_confidence=args.min_confidence)
        if not rows:
            console.print("[yellow]No instincts found.[/yellow]")
            return 0
        table = Table(title=f"Instincts ({args.scope})")
        table.add_column("Confidence", style="cyan")
        table.add_column("Trigger → Action")
        table.add_column("Hits", justify="right")
        for i in rows:
            table.add_row(
                str(i.get("confidence", "")),
                i.get("content", ""),
                str(i.get("hits", "")),
            )
        console.print(table)
    elif args.subcommand == "ingest":
        from memory.ingest import Ingestor

        with console.status("Ingesting memories..."):
            ingestor = Ingestor(store, _root(args))
            ids = ingestor.ingest_all()
        console.print(f"[green]Ingested {len(ids)} memories[/green]")

        # Auto-compact Memory.md when it exceeds its own 500-line charter;
        # dropped sections are archived under memory/archive/, never lost.
        from memory.compactor import compact_memory

        compact_res = compact_memory(_root(args) / "Memory.md", dry_run=False)
        if compact_res.needed:
            console.print(
                f"[yellow]Memory.md auto-compacted: {compact_res.before_lines} -> "
                f"{compact_res.after_lines} lines "
                f"({compact_res.archived_sections} sections archived)[/yellow]"
            )

        # Auto-ingest: watch for changes in tech-stack/, rules/, workflows/
        if getattr(args, "watch", False):
            import time

            os_root = _root(args)
            watch_dirs = [os_root / "tech-stack", os_root / "rules", os_root / "workflows"]
            snapshots = {}
            for d in watch_dirs:
                if d.exists():
                    snapshots[d] = {str(f.relative_to(d)): (f.stat().st_mtime, f.stat().st_size) for f in d.rglob("*.md")}
            console.print("[cyan]Watching tech-stack/, rules/, workflows/ for changes...[/cyan]")
            console.print("[dim]Press Ctrl+C to stop.[/dim]")
            try:
                while True:
                    changed = False
                    for d in watch_dirs:
                        if not d.exists():
                            continue
                        current = {str(f.relative_to(d)): (f.stat().st_mtime, f.stat().st_size) for f in d.rglob("*.md")}
                        if current != snapshots.get(d):
                            changed = True
                            snapshots[d] = current
                    if changed:
                        console.print("[yellow]Change detected - re-ingesting...[/yellow]")
                        ingestor2 = Ingestor(store, os_root)
                        new_ids = ingestor2.ingest_all()
                        console.print(f"[green]Re-ingested {len(new_ids)} memories[/green]")
                    time.sleep(2)
            except KeyboardInterrupt:
                console.print("[cyan]Stopped watching.[/cyan]")
    elif args.subcommand == "snapshot":
        from memory.snapshot import export_snapshot

        out = Path(args.out or (root / "state" / "snapshots" / "latest"))
        info = export_snapshot(store.db_path, out, aizee_version=getattr(config, "VERSION", ""))
        console.print(
            f"[green]snapshot → {info.dir}[/green] "
            f"tables={sum(info.tables.values())} sha={info.source_sha256[:12]}"
        )
    elif args.subcommand == "compact":
        from memory.compactor import compact_memory

        target = _root(args) / "Memory.md"
        res = compact_memory(target, max_lines=args.max_lines, dry_run=not args.apply)
        console.print_json(json.dumps(res.to_dict(), indent=2))
        return 0 if res.ok else 1
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    root = _root(args)
    script = root / "scripts" / "sync-agent-configs.py"
    if not script.exists():
        console.print(f"[red]Sync script not found: {script}[/red]")
        return 1
    try:
        proc = subprocess.run([sys.executable, str(script)], check=False)
    except OSError as exc:
        console.print(f"[red]Sync failed: {exc}[/red]")
        return 1
    if proc.returncode != 0:
        console.print(f"[red]Sync exited with code {proc.returncode}[/red]")
    return proc.returncode


def cmd_graphify(args: argparse.Namespace) -> int:
    try:
        proc = subprocess.run(["graphify", "update", "."], check=False)
    except FileNotFoundError:
        console.print("[red]'graphify' command not found on PATH.[/red]")
        return 1
    except OSError as exc:
        console.print(f"[red]graphify failed: {exc}[/red]")
        return 1
    if proc.returncode != 0:
        console.print(f"[red]graphify exited with code {proc.returncode}[/red]")
        return proc.returncode
    return 0


def cmd_version(args: argparse.Namespace) -> int:
    console.print(f"aiZee v{config.VERSION}")
    return 0


def cmd_policy(args: argparse.Namespace) -> int:
    if args.subcommand == "lint":
        return _policy_lint(args)
    k = _kernel(args)
    if args.subcommand == "test":
        if not args.action:
            console.print("[red]action argument required for 'policy test'[/red]")
            return 1
        action_args = _load_json(args.args, "--args")
        result = k.act(args.action, dry_run=True, **action_args)
        print(json.dumps(result, indent=2, default=str))
    return 0


def _policy_lint(args: argparse.Namespace) -> int:
    """Static-lint policy rule files (wires the PolicyLinter into the CLI)."""
    import yaml

    from runtime.policy_lint import LintSeverity, PolicyLinter

    target = Path(args.path) if args.path else _root(args) / "runtime" / "policies"
    files = [target] if target.is_file() else sorted(target.glob("*.yaml"))
    if not files:
        console.print(f"[yellow]No policy files found at {target}[/yellow]")
        return 0
    linter = PolicyLinter()
    errors = 0
    table = Table(title=f"Policy Lint ({len(files)} file(s))")
    for col in ("File", "ID", "Severity", "Rule", "Finding"):
        table.add_column(col, style="cyan" if col == "File" else None)
    for path in files:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        rules = data.get("rules", []) if isinstance(data, dict) else []
        for f in linter.lint(rules):
            if f.severity is LintSeverity.ERROR:
                errors += 1
            sev = {"error": "red", "warning": "yellow", "info": "dim"}.get(f.severity.value, "white")
            table.add_row(path.name, f.rule_id, f"[{sev}]{f.severity.value}[/{sev}]", f.rule_name, f.message)
    console.print(table)
    if errors:
        console.print(f"[red]{errors} error-level finding(s)[/red]")
        return 1
    console.print("[green]No error-level findings[/green]")
    return 0


def cmd_budget(args: argparse.Namespace) -> int:
    k = _kernel(args)
    if args.subcommand == "list":
        table = Table(title="Budgets")
        table.add_column("Scope", style="cyan")
        table.add_column("Max Tokens", style="green")
        table.add_column("Max Cost USD", style="green")
        table.add_column("Period", style="green")
        for scope, budget in k.budget.budgets.items():
            table.add_row(
                scope,
                str(budget.max_tokens) if budget.max_tokens else "-",
                f"${budget.max_cost_usd:.2f}" if budget.max_cost_usd else "-",
                budget.period,
            )
        console.print(table)
    elif args.subcommand == "usage":
        table = Table(title="Budget Usage")
        table.add_column("Scope", style="cyan")
        table.add_column("Tokens", style="green")
        table.add_column("Cost USD", style="green")
        table.add_column("Calls", style="green")
        table.add_column("Period Key", style="green")
        for scope, usage in k.budget.usage.items():
            table.add_row(
                scope,
                str(usage.get("tokens", 0)),
                f"${usage.get('cost', 0):.4f}",
                str(usage.get("calls", 0)),
                str(usage.get("period_key", "")),
            )
        console.print(table)
    elif args.subcommand == "set":
        from runtime.budget import Budget

        budget = Budget(
            max_tokens=args.max_tokens,
            max_cost_usd=args.max_cost,
            period=args.period,
            on_exceed=args.on_exceed,
        )
        k.budget.set_budget(args.scope, budget)
        k.budget.save()
        console.print(f"[green]Budget '{args.scope}' updated[/green]")
    elif args.subcommand in ("quote", "approve", "charge", "report"):
        from runtime.budget import SpendLedger

        ledger = SpendLedger(Path(_root(args)) / "state")
        if args.subcommand == "quote":
            if not args.provider or args.estimate is None:
                console.print("[red]budget quote requires --provider and --estimate[/red]")
                return 1
            q = ledger.quote(args.provider, args.estimate, key=args.key, account=args.account)
            k.audit.log(
                "spend.quote",
                {"key": q.key, "provider": q.provider, "estimate": q.estimate,
                 "account": q.account, "currency": q.currency},
            )
            console.print(f"[green]quote {q.key}: {q.provider} est ${q.estimate:.4f} {q.currency}[/green]")
        elif args.subcommand == "approve":
            q = ledger.approve(args.key)
            k.audit.log("spend.approve", {"key": q.key, "provider": q.provider})
            console.print(f"[green]approved {q.key} (single-use)[/green]")
        elif args.subcommand == "charge":
            amount = ledger.charge(args.key, actual=args.actual)
            k.audit.log("spend.charge", {"key": args.key, "actual": amount})
            console.print(f"[green]charged {args.key}: ${amount:.4f}[/green]")
        else:
            report = ledger.report()
            k.audit.log("spend.report", {"total": report["total"], "providers": list(report["providers"])})
            console.print(f"Total charged: ${report['total']:.4f}")
            for provider, e in report["providers"].items():
                console.print(f"  {provider}: ${e['charged']:.4f} across {e['calls']} call(s) {e['accounts']}")
    return 0


def cmd_project(args: argparse.Namespace) -> int:
    if args.subcommand == "init":
        target = Path(args.path).resolve()
        target.mkdir(parents=True, exist_ok=True)
        for sub in (".ai", "runtime/policies", "workflows", "rules", "tech-stack", "state", "brain"):
            (target / sub).mkdir(parents=True, exist_ok=True)
        (target / ".ai" / "active-context.md").write_text("# Active Context\n\n", encoding="utf-8")
        (target / "runtime" / "policies" / "default.yaml").write_text(
            "default_action: ask\nrules:\n"
            "  - name: allow-read\n    condition: \"type in ['view', 'Read']\"\n    action: allow\n",
            encoding="utf-8",
        )
        console.print(f"[green]Initialized project at {target}[/green]")
        console.print("Set AGENT_PROJECT_ROOT or use --root to target this project.")
    return 0


def cmd_saga(args: argparse.Namespace) -> int:
    k = _kernel(args)
    steps = _load_json(args.steps, "--steps", expected_type=list)
    context = _load_json(args.context, "--context")
    result = k.run_saga(args.saga_id, steps, context)
    print(json.dumps(result, indent=2, default=str))
    return 0


def cmd_telemetry(args: argparse.Namespace) -> int:
    k = _kernel(args)
    if args.subcommand == "summary":
        print(json.dumps(k.telemetry.summary(), indent=2))
    elif args.subcommand == "events":
        events = k.telemetry.query(limit=args.limit, event_type=args.type)
        print(json.dumps(events, indent=2, default=str))
    elif args.subcommand == "system":
        from runtime.telemetry import system_metrics

        print(json.dumps(system_metrics(), indent=2))
    elif args.subcommand in ("context", "context-purge"):
        from runtime.context_telemetry import ContextTelemetryStore

        store = ContextTelemetryStore(k.root / "state" / "context_telemetry.db")
        if args.subcommand == "context":
            print(json.dumps(store.summary(days=args.days, top=args.top), indent=2))
        else:
            removed = store.purge(older_than_days=args.days)
            print(json.dumps({"purged": removed, "older_than_days": args.days}))
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    """Audit log commands (show, verify)."""
    from runtime.audit import AuditLogger

    root = _root(args)
    # Attach the signer only when a key already exists — constructing one
    # here must not generate a key as a side effect of a verify command.
    signer = None
    key_file = root / "state" / "audit_signing.key"
    if key_file.exists():
        from runtime.audit_signing import AuditSigner

        signer = AuditSigner(key_path=key_file)
    logger = AuditLogger(root, signer=signer)

    if args.subcommand == "show":
        entries = logger.read_entries(
            event_type=args.type if args.type else None,
            limit=args.limit,
        )
        if not entries:
            console.print("[yellow]No audit entries found.[/yellow]")
            return 0
        table = Table(title=f"Audit Log (last {len(entries)})")
        table.add_column("Timestamp", style="dim")
        table.add_column("Type", style="cyan")
        table.add_column("Details", style="green")
        for e in entries:
            ts = e.get("ts", "-")[:19]
            etype = e.get("type", "-")
            details = json.dumps(e.get("details", {}), default=str)[:100]
            table.add_row(ts, etype, details)
        console.print(table)
    elif args.subcommand == "verify":
        result = logger.verify_chain()
        sig_note = (
            f" | sigs: {result.get('signatures_checked', 0)} ok, "
            f"{result.get('signatures_failed', 0)} bad, "
            f"{result.get('signatures_unchecked', 0)} unchecked, "
            f"{result.get('unsigned_entries', 0)} unsigned"
        )
        legacy = result.get("legacy_entries", 0)
        if legacy:
            sig_note += f" | legacy: {legacy} pre-chain entries (unverifiable)"
        if result["valid"]:
            console.print(f"[green]Chain valid - {result['entries_checked']} entries checked{sig_note}[/green]")
        elif result["broken_at"] is not None:
            console.print(f"[red]Chain BROKEN at entry {result['broken_at']}{sig_note}[/red]")
        else:
            console.print(f"[red]Signature verification FAILED{sig_note}[/red]")
        return 0 if result["valid"] else 1
    return 0


def cmd_spec(args: argparse.Namespace) -> int:
    """Spec-driven development commands (scaffold, analyze, converge)."""
    from pathlib import Path

    from runtime.spec_engine import SpecEngine

    os_root = _root(args)
    specs_dir = os_root / "specs"
    engine = SpecEngine(specs_dir)

    if args.subcommand == "list":
        specs = engine.list_specs()
        if not specs:
            console.print("[yellow]No specs found.[/yellow]")
            return 0
        table = Table(title="Specs")
        table.add_column("ID", style="cyan")
        table.add_column("Title", style="green")
        table.add_column("Phase", style="magenta")
        for s in specs:
            table.add_row(s.get("id", "-"), s.get("title", "-"), s.get("phase", "-"))
        console.print(table)
    elif args.subcommand == "analyze":
        report = engine.analyze_artifacts(args.spec_id)
        print(json.dumps(report, indent=2, default=str))
    elif args.subcommand == "converge":
        codebase = Path(args.codebase) if args.codebase else _project_root(args)
        report = engine.converge_to_code(args.spec_id, codebase)
        print(json.dumps(report, indent=2, default=str))
    elif args.subcommand == "review":
        from runtime.spec.review import ReviewPreset, load_document, plan_review

        if not args.file and not args.spec_id:
            console.print("[red]spec_id or --file required for review[/red]")
            return 1
        doc_path = Path(args.file) if args.file else specs_dir / f"{args.spec_id}.plan.md"
        if not args.file and not doc_path.exists():
            doc_path = specs_dir / f"{args.spec_id}.md"
        if not doc_path.exists():
            console.print(f"[red]Design doc not found:[/red] {doc_path} (pass --file or spec_id)")
            return 1
        try:
            text = load_document(doc_path)
            preset = ReviewPreset(args.preset) if args.preset else ReviewPreset.INTERACTIVE
            plan = plan_review(text, preset)
        except (ValueError, OSError) as exc:
            console.print(f"[red]Review plan failed:[/red] {exc}")
            return 1
        plan["document"] = str(doc_path)
        print(json.dumps(plan, indent=2, default=str))
    elif args.subcommand == "scaffold":
        if not args.template or not args.title:
            console.print("[red]--template and --title required for scaffold[/red]")
            return 1
        if args.template == "spec":
            result = engine.scaffold_spec(args.spec_id, args.title)
        elif args.template == "plan":
            result = engine.scaffold_plan(args.spec_id)
        elif args.template == "tasks":
            result = engine.scaffold_tasks(args.spec_id)
        else:
            console.print(f"[red]Unknown template: {args.template}[/red]")
            return 1
        console.print(f"[green]Scaffolded {args.template}:[/green] {result}")
    elif args.subcommand == "derive-checklist":
        if not args.spec_id:
            console.print("[red]spec_id required for derive-checklist[/red]")
            return 1
        print(json.dumps(engine.derive_checklist(args.spec_id), indent=2, default=str))
    elif args.subcommand == "advance":
        if not args.spec_id:
            console.print("[red]spec_id required for advance[/red]")
            return 1
        can_advance, reason = engine.can_advance(args.spec_id)
        if not can_advance:
            console.print(f"[red]Cannot advance spec '{args.spec_id}': {reason}[/red]")
            return 1
        try:
            spec = engine.advance(args.spec_id)
        except ValueError as exc:
            console.print(f"[red]Failed to advance spec '{args.spec_id}': {exc}[/red]")
            return 1
        console.print(
            f"[green]Advanced spec '{args.spec_id}' to phase:[/green] {spec.phase.value}"
        )
    elif args.subcommand == "propose":
        if not args.spec_id:
            console.print("[red]change name required for propose[/red]")
            return 1
        try:
            change_dir = engine.propose(args.spec_id, args.title)
        except (ValueError, FileExistsError) as exc:
            console.print(f"[red]{exc}[/red]")
            return 1
        console.print(f"[green]Proposed change:[/green] {change_dir}")
        console.print("[dim]Edit proposal.md, design.md, tasks.md, then implement.[/dim]")
    elif args.subcommand == "changes":
        infos = engine.list_changes()
        if not infos:
            console.print("[yellow]No active changes.[/yellow]")
            return 0
        table = Table(title="Active Changes")
        table.add_column("Name", style="cyan")
        table.add_column("Artifacts", style="green")
        table.add_column("Tasks", style="magenta")
        for info in infos:
            artifacts = "".join([
                "P" if info.has_proposal else "-",
                "D" if info.has_design else "-",
                "T" if info.has_tasks else "-",
            ])
            table.add_row(info.name, artifacts, f"{info.tasks_done}/{info.tasks_total}")
        console.print(table)
    elif args.subcommand == "archive":
        if not args.spec_id:
            console.print("[red]change name required for archive[/red]")
            return 1
        try:
            target = engine.archive(args.spec_id)
        except FileNotFoundError as exc:
            console.print(f"[red]{exc}[/red]")
            return 1
        console.print(f"[green]Archived change:[/green] {target}")
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    """Run skill behavioral scenarios (static or live)."""
    from eval.skill_scenarios import format_results, run_dir, run_file

    root = _root(args)
    target = Path(args.path) if args.path else root / "eval" / "scenarios"
    if not target.is_absolute():
        target = root / target
    kwargs = {"live": args.live, "endpoint": args.endpoint, "model": args.model,
              "timeout": args.timeout}
    try:
        results = run_file(target, root, **kwargs) if target.is_file() else run_dir(target, root, **kwargs)
    except (ValueError, OSError) as exc:
        console.print(f"[red]Scenario run failed:[/red] {exc}")
        return 1
    report = format_results(results)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["failed"] == 0 else 1


def cmd_intel(args: argparse.Namespace) -> int:
    """Domain intelligence: DNS, WHOIS, certs, subdomains, IP info."""
    from runtime import domain_intel

    try:
        if args.intel_action == "resolve":
            resp = domain_intel.doh_query(args.domain, args.type, provider=args.provider,
                                          timeout=args.timeout)
            out: dict[str, Any] = {"domain": args.domain, "status": resp.rcode_name, "provider": resp.provider,
                         "answers": [{"name": a.name, "type": a.rtype, "ttl": a.ttl, "data": a.data}
                                     for a in resp.answers]}
        elif args.intel_action == "walk":
            res = domain_intel.AuthoritativeWalker().walk(args.domain, args.type,
                                                          timeout=args.timeout)
            out = {"domain": res.domain, "qtype": res.qtype, "final_code": res.final_code,
                   "answers": [{"name": a.name, "type": a.rtype, "ttl": a.ttl, "data": a.data}
                               for a in res.answers],
                   "trace": [{"server": s.queried, "action": s.action, "detail": s.detail}
                             for s in res.trace]}
        elif args.intel_action == "whois":
            out = domain_intel.whois_lookup(args.domain, timeout=args.timeout)
        elif args.intel_action == "certs":
            out = {"domain": args.domain,
                   "certificates": domain_intel.cert_history(args.domain, timeout=args.timeout)}
        elif args.intel_action == "subdomains":
            out = {"domain": args.domain,
                   "subdomains": domain_intel.enumerate_subdomains(args.domain, timeout=args.timeout)}
        elif args.intel_action == "ip":
            out = domain_intel.ip_info(args.domain)
        elif args.intel_action == "summary":
            out = domain_intel.domain_summary(args.domain, timeout=args.timeout)
        else:
            console.print(f"[red]Unknown intel action:[/red] {args.intel_action}")
            return 1
    except Exception as exc:  # ValidationError + transport errors surface uniformly
        console.print(f"[red]Intel failed:[/red] {exc}")
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
    return 0


def cmd_task(args: argparse.Namespace) -> int:
    """Task contract commands: classify, decompose, lifecycle, finish."""
    from runtime.task_contract import TaskContractManager, classify_prompt

    mgr = TaskContractManager(_project_root(args))
    action = args.task_action

    if action == "classify":
        heuristic = classify_prompt(args.prompt)
        if args.level:
            record = mgr.record_classification(
                args.prompt, args.level, args.reason or heuristic["reason"]
            )
            print(json.dumps(record, indent=2, ensure_ascii=False))
        else:
            print(json.dumps({"heuristic": heuristic}, indent=2, ensure_ascii=False))
        return 0

    if action == "status":
        status = mgr.status()
        if args.json or status.get("plan") is None:
            print(json.dumps(status, indent=2, ensure_ascii=False))
        else:
            console.print(f"[cyan]{status['plan']}[/cyan] — {status['title']} [{status['status']}]")
            for t in status["tasks"]:
                console.print(f"  [{t['status']}] {t['id']} (deps: {t['depends_on'] or '-'})")
            nxt = status.get("next_pending")
            if nxt:
                console.print(f"[green]Next:[/green] aizee task start {nxt}")
        return 0

    if action == "context":
        block = mgr.hook_inject_block()
        print(block if block else "No active plan.")
        return 0

    if action == "decompose":
        tasks = _json_input(args.tasks, "--tasks")
        if not isinstance(tasks, list):
            console.print("[red]--tasks must be a JSON list of task objects[/red]")
            return 1
        plan = mgr.decompose(
            args.title, args.prompt, tasks, args.classification, args.reason
        )
        console.print(f"[green]Plan active:[/green] {plan.id} — {len(plan.tasks)} task(s)")
        nxt = plan.next_pending()
        if nxt:
            console.print(f"[green]Next:[/green] aizee task start {nxt.id}")
        return 0

    if action == "start":
        task = mgr.start(args.task_id)
        console.print(f"[green]Started:[/green] {task.id} — {task.title}")
        if task.files:
            console.print(f"[dim]Declared scope: {', '.join(task.files)}[/dim]")
        return 0

    if action == "verify":
        result = mgr.verify(args.task_id, args.evidence, run_cmd=args.run)
        console.print(f"[green]Verified:[/green] {result['task']} — now `aizee task complete`")
        return 0

    if action == "complete":
        task = mgr.complete(args.task_id, args.note)
        console.print(f"[green]Done:[/green] {task.id}")
        nxt = mgr.require_plan().next_pending()
        if nxt:
            console.print(f"[green]Next:[/green] aizee task start {nxt.id}")
        return 0

    if action == "block":
        task = mgr.block(args.task_id, args.reason)
        console.print(f"[yellow]Blocked:[/yellow] {task.id} — {args.reason}")
        return 0

    if action == "amend":
        ops = _json_input(args.ops, "--ops")
        if not isinstance(ops, list):
            console.print("[red]--ops must be a JSON list of amend operations[/red]")
            return 1
        plan = mgr.amend(ops, args.reason)
        console.print(f"[green]Amended:[/green] {plan.id} — {len(plan.amendments)} amendment(s)")
        return 0

    if action == "finish":
        report = mgr.finish(args.note, not_checked=args.not_checked)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        console.print("[yellow]Plan closed — run the final checklist before declaring done.[/yellow]")
        return 0

    if action == "abandon":
        plan = mgr.abandon(args.reason)
        console.print(f"[yellow]Abandoned:[/yellow] {plan.id}")
        return 0

    if action == "scope":
        result = mgr.scope_check(args.path)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result["allowed"] else 1

    if action == "overcheck":
        from runtime.overengineering import detect_overengineering

        oe_report = detect_overengineering(_root(args), _project_root(args))
        print(json.dumps(oe_report.to_dict(), indent=2, ensure_ascii=False))
        return 0

    if action == "curriculum":
        from runtime.curriculum import synthesize_curriculum

        targets = [t.strip() for t in args.stack.split(",") if t.strip()]
        cur = synthesize_curriculum(_root(args), targets)
        if args.plan:
            print(json.dumps(cur.to_plan_tasks(), indent=2, ensure_ascii=False))
        else:
            print(json.dumps(cur.to_dict(), indent=2, ensure_ascii=False))
        return 0

    return 0


def cmd_proof(args: argparse.Namespace) -> int:
    """Proof receipts: sealed before/after evidence for fixes and features."""
    from runtime.proof import ProofManager
    from runtime.proof.receipt import build_receipt

    mgr = ProofManager(_project_root(args))
    action = args.proof_action

    if action == "start":
        proof = mgr.start(args.kind, args.ask)
        console.print(f"[green]Proof open:[/green] {proof.id}")
        console.print("[dim]Record tries with: aizee proof try \"<what>\" --run \"<command>\"[/dim]")
        return 0

    if action == "try":
        if bool(args.run) == bool(args.shot):
            console.print("[red]A try takes --run \"<command>\" or --shot <picture.png>, one of the two.[/red]")
            return 1
        if args.run:
            entry = mgr.try_command(
                args.id, args.what, args.run, expect=args.expect,
                before=args.before, check=args.check, wired=args.wired,
                cwd=args.cwd, timeout_s=args.timeout, inconclusive=args.inconclusive,
            )
        else:
            entry = mgr.try_shot(args.id, args.what, Path(args.shot), before=args.before, wired=args.wired)
        if entry.inconclusive:
            state = f"inconclusive — {entry.inconclusive_reason or 'no reason given'}"
        else:
            state = "works" if entry.passed else "recorded — still failing"
        console.print(f"[green]Try {entry.n}:[/green] {state}")
        return 0 if entry.passed and not entry.inconclusive else 1

    if action == "again":
        result = mgr.again(args.id)
        console.print(f"[green]Re-ran {result['rerun']} command(s).[/green]")
        for name in result["stale_pictures"]:
            console.print(f"[yellow]Picture out of date, take it again:[/yellow] {name}")
        return 0

    if action == "finish":
        review = None
        if args.review:
            review = {"note": args.review, "by": args.reviewed_by}
        result = mgr.finish(
            args.id, not_checked=args.not_checked, review=review, no_review=args.no_review,
            failure_path=args.failure_path, no_failure_path=args.no_failure_path,
            no_wire=args.no_wire,
        )
        print(result["receipt"])
        return 0

    if action == "drop":
        proof = mgr.drop(args.id, args.why)
        console.print(f"[yellow]Dropped:[/yellow] {proof.id} — {args.why}")
        return 0

    if action == "list":
        proofs = mgr.list_proofs()
        if not proofs:
            console.print("[dim]No proofs here yet.[/dim]")
            return 0
        for proof in proofs:
            console.print(f"  [{proof.state.value}] {proof.id} — {proof.ask}")
        return 0

    if action == "receipt":
        proof = mgr.pick(args.id)
        print(build_receipt(proof, mgr.proofs_dir))
        return 0

    return 0

def cmd_verify(args: argparse.Namespace) -> int:
    """Verification ledger: properties that prove themselves by failing."""
    from runtime.verifyledger import VerifyLedger
    from runtime.verifyledger.mutation import mutate_row, under_floor

    ledger = VerifyLedger(_project_root(args))
    action = args.verify_action

    def report_errors(errors: list[str]) -> int:
        for error in errors:
            console.print(f"[red]{error}[/red]")
        return 1

    if action == "add":
        out = ledger.add({
            "id": args.id, "kind": args.kind, "property": args.property,
            "covers": args.covers, "command": args.check_cmd, "level": args.level,
        })
        if out["errors"]:
            return report_errors(out["errors"])
        console.print(f"[green]Property added:[/green] {args.id} — now run it, then prove it can fail with `aizee verify mutate {args.id}`")
        return 0

    if action == "run":
        out = ledger.run(args.id, timeout_s=args.timeout)
        if out["errors"]:
            return report_errors(out["errors"])
        state = "[green]holds[/green]" if out["ok"] else "[red]broken[/red]"
        console.print(f"{args.id}: {state} — {out['note']}")
        return 0 if out["ok"] else 1

    if action == "sync":
        out = ledger.sync(args.id, args.note)
        if out["errors"]:
            return report_errors(out["errors"])
        console.print(f"[green]{args.id} synced[/green] — the sync moved forward; someone read the change")
        return 0

    if action == "amend":
        changes = {k: v for k, v in {"property": args.property, "covers": args.covers, "command": args.check_cmd, "level": args.level}.items() if v}
        out = ledger.amend(args.id, changes, args.evidence)
        if out["errors"]:
            return report_errors(out["errors"])
        console.print(f"[yellow]{args.id} amended[/yellow] — unchecked again until it runs green")
        return 0

    if action == "retire":
        out = ledger.retire(args.id, args.why)
        if out["errors"]:
            return report_errors(out["errors"])
        console.print(f"[yellow]{args.id} retired[/yellow]")
        return 0

    if action == "waive":
        out = ledger.waive(args.paths, args.why)
        if out["errors"]:
            return report_errors(out["errors"])
        console.print(f"[yellow]Waived:[/yellow] {', '.join(out['added'])}")
        return 0

    if action == "mutate":
        row = ledger.row(args.id)
        if row is None:
            return report_errors([f"no such property: {args.id}"])
        console.print(f"[dim]Planting defects in the code {args.id} covers…[/dim]")
        out = mutate_row(ledger, row, max_sites=args.max, seed=args.seed, timeout_s=args.timeout)
        if out["errors"]:
            return report_errors(out["errors"])
        score = f"{out['score'] * 100:.0f}%" if out["score"] is not None else "—"
        console.print(
            f"[green]{out['killed']} caught[/green], [yellow]{out['survived']} survived[/yellow], "
            f"{out['invalid']} invalid of {out['planted']} planted — score {score}"
        )
        for survivor in out["survivors"]:
            console.print(f"  [yellow]survived[/yellow] {survivor['file']}:{survivor['line']} — {survivor['op']}: {survivor['description']}")
        console.print(f"[dim]{out['limit']}[/dim]")
        return 1 if under_floor(out, args.min) else 0

    if action == "audit":
        out = ledger.audit()
        for row in out["rows"]:
            color = {"holds": "green", "broken": "red", "stale": "yellow", "unproven": "yellow"}.get(row["state"], "dim")
            suffix = f" — {row['why'][:100]}" if row.get("why") else ""
            console.print(f"  [{color}]{row['state']}[/{color}] {row['id']}{suffix}")
        console.print(f"[dim]{out['counts']}[/dim]")
        return 0

    if action == "gaps":
        out = ledger.gaps()
        if not out["uncovered"]:
            console.print("[green]Every code file is covered by a property or a waiver.[/green]")
            return 0
        console.print(f"[yellow]{len(out['uncovered'])} code file(s) no property covers:[/yellow]")
        for file in out["uncovered"][:40]:
            console.print(f"  {file}")
        return 1

    if action == "gate":
        out = ledger.check_ledger(required=args.required)
        for warning in out["warnings"]:
            console.print(f"[yellow]warning:[/yellow] {warning}")
        for error in out["errors"]:
            console.print(f"[red]{error}[/red]")
        if not out["errors"]:
            console.print("[green]The ledger has nothing against finishing.[/green]")
        return 1 if out["errors"] else 0

    return 0

def cmd_review(args: argparse.Namespace) -> int:
    """Independent judge rounds: brief, findings, triage, close."""
    from runtime.reviewrounds import ReviewRounds, check_triage
    from runtime.reviewrounds.rounds import LENSES

    rounds = ReviewRounds(_project_root(args))
    action = args.review_action

    if action == "status":
        st = rounds.status(args.rounds)
        if st["in_progress"]:
            console.print(f"Round {st['slot']} of {st['total']} in progress — {LENSES[st['lens']]}")
        elif st["done"]:
            console.print("[green]All rounds held.[/green]")
        elif st["next"] is not None:
            console.print(f"Next: round {st['next']} of {st['total']} — {LENSES[st['lens']]}")
        summary = rounds.summary(args.rounds)
        if summary:
            console.print(f"[dim]{summary['held']} round(s) held; {summary['counts']}[/dim]")
        edited = rounds.edited_after_close()
        if edited:
            console.print(f"[red]Findings edited after close in round(s): {edited}[/red]")
            return 1
        return 0

    if action == "start":
        out = rounds.start_round(args.rounds)
        if out.get("done"):
            console.print("[green]All rounds are held — nothing to start.[/green]")
            return 0
        rounds.write_brief(f"# Brief — round {out['slot']}\n\nJudge the work through: {LENSES[out['lens']]}\n")
        state = "fresh round" if out["fresh"] else "round resumed"
        console.print(f"[green]Round {out['slot']}[/green] ({LENSES[out['lens']]}) — {state}; brief written")
        return 0

    if action == "triage":
        if not rounds.findings_file.exists():
            console.print("[red]No findings.md — start a round and let the judge write findings first.[/red]")
            return 1
        findings = rounds.findings_file.read_text(encoding="utf-8")
        triage_text = rounds.triage_file.read_text(encoding="utf-8") if rounds.triage_file.exists() else ""
        result = check_triage(findings, triage_text)
        for warning in result["warnings"]:
            console.print(f"[yellow]{warning}[/yellow]")
        if result["errors"]:
            for error in result["errors"]:
                console.print(f"[red]{error}[/red]")
            return 1
        entry = rounds.close_round(args.rounds, result)
        if entry is None:
            console.print("[red]The round could not close — is a round in progress?[/red]")
            return 1
        ready = {True: "yes", False: "no", None: "unwritten"}[entry["ready"]]
        console.print(
            f"[green]Round {entry['slot']} closed[/green] — ready to ship: {ready}; "
            f"{entry['counts']['accepted']} accepted, {entry['counts']['rejected']} rejected, {entry['counts']['deferred']} deferred"
        )
        following = rounds.status(args.rounds)
        if following["done"]:
            console.print("[green]All rounds held.[/green]")
        elif following["next"]:
            console.print(f"Next: round {following['next']} — {LENSES[following['lens']]}")
        return 0

    return 0


def cmd_handoff(args: argparse.Namespace) -> int:
    """Context-reset handoff: check, done, resume."""
    from runtime.handoff import HandoffError, HandoffManager

    mgr = HandoffManager(_project_root(args))
    action = args.handoff_action

    try:
        if action == "request":
            mgr.request(args.note or None)
            console.print("[green]Handoff requested at the next boundary.[/green]")
            return 0
        if action == "check":
            out = mgr.check(used=args.used, window=args.window, handoff_at=args.at, handoff_after=args.after, unattended=args.unattended)
            if out["handoff"]:
                console.print(f"[red]HANDOFF.[/red] {'; '.join(out['reasons'])}")
                console.print("Finish the stage-end work, write .task/HANDOFF.md, then `aizee handoff done`.")
            else:
                console.print(f"[green]NO HANDOFF.[/green] boundaries since last: {out['boundaries_since']}")
                if out["suppressed"]:
                    console.print(f"[dim]unattended suppression: {'; '.join(out['suppressed'])}[/dim]")
            return 1 if out["handoff"] else 0
        if action == "cancel":
            if mgr.cancel_request():
                console.print("[green]Handoff request cancelled.[/green]")
            else:
                console.print("[dim]No handoff request pending.[/dim]")
            return 0
        if action == "done":
            record = mgr.done()
            console.print(f"[green]Handoff {record['id']} written[/green] for {record['stage']} at commit {record['commit'][:7]}.")
            console.print("This thread stops here. Tell the owner: open a new clean session and resume there.")
            return 0
        if action == "resume":
            out = mgr.resume()
            if not out["pending"]:
                console.print("[dim]No pending handoff. Continue as usual.[/dim]")
                return 0
            if out["stale"]:
                console.print(f"[yellow]STALE:[/yellow] written at {out['record']['commit'][:7]}, the code is now at {(out['head'] or '')[:7]}. Check git log before repeating work.")
            console.print(f"[green]Resuming handoff {out['record']['id']}[/green] — archived at {out['archive']}")
            console.print(f"[dim]{out['trust']}[/dim]")
            if out["text"]:
                print()
                print(out["text"].strip())
            return 0
    except HandoffError as exc:
        console.print(f"[red]{exc}[/red]")
        return 1
    return 0


def cmd_visual(args: argparse.Namespace) -> int:
    """Web visual verification matrix."""
    from runtime.webvisual import VisualVerifier
    from runtime.webvisual.runner import playwright_missing

    missing = playwright_missing()
    if missing:
        console.print(f"[red]{missing}[/red]")
        return 1
    shots = Path(args.shots) if args.shots else None
    verifier = VisualVerifier()
    names = [n.strip() for n in args.viewports.split(",")] if args.viewports else None
    result = verifier.check(args.url, matrix=args.matrix, shots_dir=shots, viewport_names=names)
    color = {"broken": "red", "weak": "yellow", "info": "green"}[result.verdict]
    console.print(f"[{color}]{result.verdict.upper()}[/{color}] {args.url} — matrix {args.matrix}")
    for viewport in result.viewports:
        vcolor = {"broken": "red", "weak": "yellow", "info": "green"}.get(viewport.verdict, "dim")
        console.print(f"  [{vcolor}]{viewport.verdict}[/{vcolor}] {viewport.name} — {len(viewport.findings)} finding(s)")
        for finding in viewport.findings[:6]:
            console.print(f"    {finding.get('check')}: {finding.get('detail', '')[:110]}")
        if viewport.error:
            console.print(f"    [red]{viewport.error}[/red]")
    return 1 if result.verdict == "broken" else 0


def cmd_slop(args: argparse.Namespace) -> int:
    """AI-slop scan: comment/prose slop, defensive coding, vague tests."""
    from runtime.codeslop.scanner import format_report, scan_path

    target = Path(args.path) if args.path else _project_root(args)
    report = scan_path(target, project_root=_project_root(args))
    print(format_report(report))
    # craft-tier findings are advisory; floor violations fail the gate
    return 0 if report.passes_floor else 1


def cmd_guard(args: argparse.Namespace) -> int:
    """Banned-pattern enforcement: shell=True, blanket ignores, weak hashes."""
    from runtime.guardrules import format_report, scan_path

    target = Path(args.path) if args.path else _project_root(args)
    report = scan_path(target, project_root=_project_root(args))
    print(format_report(report))
    return 0 if report.passes else 1


def cmd_steer(args: argparse.Namespace) -> int:
    """Operator steering inbox: post guidance, drain it, count what is pending."""
    from runtime.steering.core import SteeringInbox, format_guidance

    inbox = SteeringInbox(_project_root(args) / ".task" / "steering")
    action = args.steer_action

    if action == "post":
        message = inbox.post(args.text, kind=args.kind, priority=args.priority)
        console.print(f"[green]Posted:[/green] {message.kind} — {message.text[:80]}")
        return 0

    if action == "drain":
        messages = inbox.drain()
        if not messages:
            console.print("[dim]Inbox empty.[/dim]")
            return 0
        print(format_guidance(messages))
        return 0

    if action == "pending":
        count = inbox.pending_count()
        console.print(f"{count} guidance message(s) pending")
        return 0

    return 0


def cmd_hitl(args: argparse.Namespace) -> int:
    """Operator decision surface for the human-in-the-loop approval gate."""
    from runtime.hitl import ApprovalDecision, FileApprovalTransport

    transport = FileApprovalTransport(_project_root(args) / ".task" / "hitl")
    action = args.hitl_action

    if action == "pending":
        if not transport.requests_path.exists():
            console.print("[dim]No approval requests.[/dim]")
            return 0
        decided = transport._read_decisions()
        pending = []
        import json as _json

        for line in transport.requests_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                payload = _json.loads(line)
            except _json.JSONDecodeError:
                continue
            if isinstance(payload, dict) and payload.get("request_id") not in decided:
                pending.append(payload)
        if not pending:
            console.print("[dim]No undecided requests.[/dim]")
            return 0
        for request in pending:
            console.print(
                f"  {request.get('request_id')} — {request.get('tool_name')} "
                f"args={request.get('tool_args_redacted')}"
            )
        return 0

    if action == "decide":
        redirect_args = None
        if args.action == "redirect":
            import json as _json

            try:
                redirect_args = _json.loads(args.redirect_json)
            except _json.JSONDecodeError as exc:
                console.print(f"[red]--redirect-json is not valid json: {exc}[/red]")
                return 1
        import time as _time

        decision = ApprovalDecision(
            request_id=args.request_id, action=args.action,
            operator_note=args.note, redirect_args=redirect_args,
            decided_at=_time.time(),
        )
        transport.post_decision(decision)
        console.print(f"[green]Decision recorded:[/green] {args.action} for {args.request_id}")
        return 0

    return 0


def cmd_plandag(args: argparse.Namespace) -> int:
    """Versioned plan DAG: typed outcomes, prerequisites, fact revocation."""
    import json as _json

    from runtime.plandag import (
        FactPolarity,
        Objective,
        ObjectiveOutcome,
        ObjectiveStatus,
        PlanDAG,
        PlanFact,
    )

    state_file = _project_root(args) / ".task" / "plandag" / "plan.json"

    def load() -> PlanDAG:
        if state_file.exists():
            return PlanDAG.from_dict(_json.loads(state_file.read_text(encoding="utf-8")))
        return PlanDAG()

    def save(dag: PlanDAG) -> None:
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(_json.dumps(dag.to_dict(), indent=2), encoding="utf-8")

    action = args.plandag_action

    if action == "commit":
        payload = _json.loads(Path(args.file).read_text(encoding="utf-8"))
        objectives = [Objective.from_dict(item) for item in payload]
        dag = load()
        dag.commit(objectives, expected_revision=dag.revision)
        save(dag)
        console.print(f"[green]Committed revision {dag.revision}[/green] — {len(objectives)} objective(s)")
        return 0

    if action == "update":
        dag = load()
        outcome = ObjectiveOutcome(args.outcome) if args.outcome else None
        evidence = [item.strip() for item in args.evidence.split(",") if item.strip()]
        updated = dag.update_objective(
            args.objective_id, ObjectiveStatus(args.status),
            outcome=outcome, evidence_refs=evidence, notes=args.notes,
        )
        save(dag)
        console.print(f"[green]{updated.id}:[/green] {updated.status.value}")
        return 0

    if action == "ready":
        dag = load()
        frontier = dag.ready_frontier()
        if not frontier:
            console.print("[dim]Nothing ready — everything is resolved, active, or blocked.[/dim]")
            return 0
        for obj in frontier:
            console.print(f"  [P{obj.priority}] {obj.id} — {obj.title}")
        return 0

    if action == "fact":
        dag = load()
        evidence = [item.strip() for item in args.evidence.split(",") if item.strip()]
        scope: dict[str, str] = {}
        for pair in args.scope:
            if "=" not in pair:
                raise CLIInputError("--scope must use key=value")
            key, value = pair.split("=", 1)
            scope[key.strip()] = value.strip()
        recorded = dag.record_fact(PlanFact(
            id=args.fact_id, producer_id=args.producer,
            statement=args.claim, verified=args.verified, evidence_refs=evidence,
            polarity=FactPolarity(args.polarity), scope=scope,
        ))
        save(dag)
        scope_note = ""
        if recorded.scope:
            rendered = ", ".join(f"{k}={v}" for k, v in sorted(recorded.scope.items()))
            scope_note = f" — scope: {rendered}"
        console.print(f"[green]Fact recorded:[/green] {recorded.id} [{recorded.polarity.value}]{scope_note}")
        return 0

    if action == "revoke":
        dag = load()
        invalidated = dag.revoke_fact(args.fact_id, args.reason)
        save(dag)
        console.print(f"[yellow]Fact revoked.[/yellow] Reopened: {', '.join(invalidated) or 'nothing active'}")
        return 0

    if action == "status":
        dag = load()
        console.print(f"revision {dag.revision} — {len(dag.objectives)} objective(s), {len(dag.facts)} fact(s)")
        for obj in dag.objectives.values():
            outcome_text = f" [{obj.outcome.value}]" if obj.outcome else ""
            console.print(f"  {obj.id}: {obj.status.value}{outcome_text}")
        for fact in dag.facts.values():
            scope_text = ""
            if fact.scope:
                rendered = ", ".join(f"{k}={v}" for k, v in sorted(fact.scope.items()))
                scope_text = f" — scope: {rendered}"
            state = "revoked" if fact.revoked else ("satisfied" if fact.satisfies else "unsatisfied")
            console.print(f"  fact {fact.id}: {fact.polarity.value}, {state}{scope_text}")
        return 0

    return 0


def cmd_outbounds(args: argparse.Namespace) -> int:
    """Bound tool output by lines/bytes, spilling the overflow to the workspace."""
    from runtime.outbounds.core import bound_output

    if args.file:
        text = Path(args.file).read_text(encoding="utf-8", errors="replace")
    elif args.text:
        text = args.text
    else:
        import sys as _sys

        text = _sys.stdin.read()
    spill_dir = _project_root(args) / ".task" / "tool-output"
    result = bound_output(
        text, spill_dir, max_lines=args.max_lines, max_bytes=args.max_bytes,
        tool_name=args.tool,
    )
    print(result.text)
    if result.truncated and result.spill_path:
        import sys as _sys

        print(
            f"spilled {result.original_lines} lines "
            f"({result.original_bytes} bytes) -> {result.spill_path}",
            file=_sys.stderr,
        )
    return 0


def cmd_stepbudget(args: argparse.Namespace) -> int:
    """Step-budget verdict: the phase and reminder for one loop state."""
    from runtime.stepbudget.core import StepBudget

    budget = StepBudget(args.cap, warn_at_pct=args.warn_at)
    verdict = budget.evaluate(args.used, remaining_runway=args.runway)
    console.print(f"phase: {verdict.phase.value} — {verdict.steps_used}/{verdict.total_steps} steps")
    if verdict.note:
        print(verdict.note)
    return 1 if verdict.hard_stop else 0


def cmd_fallback(args: argparse.Namespace) -> int:
    """Model-fallback chain: parse validation and fatal-error classification."""
    from runtime.modelfallback.core import FallbackChain

    action = args.fallback_action

    if action == "parse":
        chain = FallbackChain.parse(args.chain)
        if chain is None:
            console.print("[yellow]empty chain — no fallback configured[/yellow]")
            return 0
        console.print(f"[green]valid chain:[/green] {' → '.join(chain.models)}")
        return 0

    return 0


def cmd_blindeval(args: argparse.Namespace) -> int:
    """Blinded evaluation protocol for skill bake-offs."""
    from runtime.blindeval import BlindEval

    be = BlindEval(Path(args.dir))
    action = args.blind_action

    def report(errors: list[str]) -> int:
        for error in errors:
            console.print(f"[red]{error}[/red]")
        return 1

    if action == "init":
        protocol = Path(args.protocol).read_text(encoding="utf-8") if args.protocol else ""
        out = be.init(args.arms, args.briefs, args.seed, protocol)
        if out["errors"]:
            return report(out["errors"])
        console.print(f"[green]Bake-off set up[/green] — protocol sealed as {out['config']['protocol']}")
        return 0
    if action == "build":
        out = be.build()
        if out["errors"]:
            return report(out["errors"])
        console.print(f"[green]{out['pairs']} pair(s) drawn, key sealed as {out['sealed']}[/green]")
        console.print("[dim]Verdicts must quote this seal. Build the judge folders without arm names.[/dim]")
        return 0
    if action == "seal":
        sealed = be.sealed()
        if sealed is None:
            console.print("[red]No sealed key — build first.[/red]")
            return 1
        print(sealed)
        return 0
    if action == "verdict":
        out = be.record_verdict(args.brief, args.order, args.winner, args.why, args.sealed)
        if out["errors"]:
            return report(out["errors"])
        console.print("[green]Verdict recorded.[/green]")
        return 0
    if action == "tally":
        out = be.tally()
        if out["errors"]:
            for error in out["errors"]:
                console.print(f"[red]{error}[/red]")
        console.print(f"wins: {out['wins']} — ties: {out['ties']}, counted: {out['counted']}, position-A picks: {out['position_picks_a']}")
        return 1 if out["errors"] else 0
    return 0


def _json_input(raw: str, flag: str) -> Any:
    """Parse a JSON payload from an inline string, @file, or '-' stdin."""
    if raw == "-":
        raw = sys.stdin.read()
    elif raw.startswith("@"):
        raw = Path(raw[1:]).read_text(encoding="utf-8")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CLIInputError(f"{flag}: invalid JSON — {exc}") from exc


def cmd_stack(args: argparse.Namespace) -> int:
    k = _kernel(args)
    if args.subcommand == "detect":
        detected = k.detect_tech_stack()
        print(json.dumps(detected, indent=2))
    elif args.subcommand == "show":
        from runtime.tech_stack import load_stack_docs

        docs = load_stack_docs(k.project_root, k.root)
        for name, content in docs.items():
            console.print(f"[cyan]{name}[/cyan]")
            console.print(content[:500])
            console.print("")
    return 0


def cmd_design(args: argparse.Namespace) -> int:
    """Design intelligence: corpus search, system generation, slop/DESIGN.md lint."""
    k = _kernel(args)
    sub = args.design_subcommand

    if sub == "search":
        res = k.design_db.search(
            args.query,
            domain=args.domain or None,
            stack=args.stack or None,
            max_results=args.limit,
        )
        if res.fallback:
            console.print("[yellow]No verified match - generalize the query or pick a domain.[/yellow]")
        for hit in res.hits:
            console.print(f"[cyan]{hit.score:6.2f}[/cyan] {hit.title}")
            print(json.dumps(hit.row, indent=2, ensure_ascii=False))
        return 0

    if sub == "system":
        res = k.design_db.design_system(
            args.query, project=args.project or "",
            variance=args.variance, motion=args.motion, density=args.density,
        )
        if args.json:
            print(json.dumps({"query": res.query, "dials": res.dials,
                              "sections": res.sections}, indent=2, ensure_ascii=False))
        else:
            console.print(res.markdown)
        if args.out:
            Path(args.out).write_text(res.markdown, encoding="utf-8")
            console.print(f"[green]wrote {args.out}[/green]")
        return 0

    if sub == "slop":
        design_cfg = getattr(k, "_settings_design", {}) or {}
        if design_cfg.get("slop_verifier", True) is False:
            console.print("[yellow]Design slop verifier is disabled in settings (design.slop_verifier=false).[/yellow]")
            return 1
        html = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
        verdict = k.design_slop_verifier.verify(html)
        if args.json:
            print(json.dumps({
                "passed": verdict.passed, "score": verdict.score,
                "findings": [f.__dict__ for f in verdict.findings],
                "waived": [f.__dict__ for f in verdict.waived],
            }, indent=2, default=str))
        else:
            console.print(verdict.summary())
        return 0 if verdict.passed else 1

    if sub == "lint":
        design_cfg = getattr(k, "_settings_design", {}) or {}
        if design_cfg.get("library_autoload", True) is False:
            console.print("[yellow]Design library autoload is disabled in settings (design.library_autoload=false).[/yellow]")
            return 1
        if not args.all and not args.brand:
            console.print("[red]Give a brand name or --all.[/red]")
            return 1
        brands = k.design_library.installed_brands if args.all else [args.brand]
        exit_code = 0
        for b in brands:
            lint = k.design_library.validate(b)
            status = "[green]OK[/green]" if lint.ok and not lint.issues else (
                "[yellow]OK[/yellow]" if lint.ok else "[red]FAIL[/red]")
            console.print(f"{status} {lint.brand} "
                          f"(frontmatter={'yes' if lint.has_frontmatter else 'no'}, "
                          f"tokens={lint.token_count})")
            for issue in lint.issues:
                console.print(f"      {issue}")
            if not lint.ok:
                exit_code = 1
        return exit_code

    if sub == "brands":
        installed = set(k.design_library.installed_brands)
        catalog = set(k.design_library.catalog_brands)
        if args.installed:
            print("\n".join(sorted(installed)))
            return 0
        if args.catalog:
            print("\n".join(sorted(catalog)))
            return 0
        console.print(f"[cyan]installed ({len(installed)}):[/cyan] "
                      + ", ".join(sorted(installed)))
        console.print(f"[dim]catalog ({len(catalog)}):[/dim] "
                      + ", ".join(sorted(catalog)))
        return 0

    if sub == "domains":
        print("\n".join(k.design_db.domains()))
        return 0

    if sub == "stacks":
        print("\n".join(k.design_db.stacks()))
        return 0

    console.print(f"[red]Unknown design subcommand: {sub}[/red]")
    return 1


def cmd_linkedin(args: argparse.Namespace) -> int:
    """LinkedIn CLI - proxy to octopus-linkedin MCP server."""
    from runtime.mcp_client import McpClient

    client = McpClient("linkedin", _root(args))
    if not client.is_configured():
        console.print("[red]LinkedIn MCP server not configured. Run the installer.[/red]")
        return 1
    if not client.is_enabled():
        console.print("[red]LinkedIn MCP server is disabled in dashboard settings.[/red]")
        return 1

    action = args.linkedin_action
    tool_map = {
        "profile": ("get_profile", {}),
        "post": ("create_post", {"text": args.text, "visibility": args.visibility or "PUBLIC"}),
        "draft": ("create_draft", {"text": args.text, "kind": "text"}),
        "drafts": ("list_drafts", {"status": args.status} if args.status else {}),
        "approve": ("approve_draft", {"draft_id": args.draft_id}),
        "publish": ("publish_draft", {"draft_id": args.draft_id}),
        "schedule": ("schedule_draft", {"draft_id": args.draft_id, "publish_at": args.when}),
        "stats": ("get_post_stats", {"post_urn": args.urn}),
        "delete": ("delete_post", {"post_urn": args.urn}),
    }

    if action not in tool_map:
        console.print(f"[red]Unknown linkedin action: {action}[/red]")
        return 1

    tool, arguments = tool_map[action]
    result = client.call_tool(tool, arguments)
    print(json.dumps(result, indent=2, default=str))
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    if args.server == "sync":
        root = _root(args)
        cmd = [sys.executable, str(root / "scripts" / "mcp_global_sync.py")]
        if args.check:
            cmd.append("--check")
        return subprocess.call(cmd, cwd=str(root))

    if args.server == "freeze":
        return _cmd_mcp_freeze(args)

    if not args.server or not args.tool:
        console.print("[red]Usage: aizee mcp <server> <tool> [--args '...'][/red]")
        console.print("[cyan]       aizee mcp sync [--check][/cyan]")
        console.print("[cyan]       aizee mcp freeze <server> [--check][/cyan]")
        return 1

    from runtime.mcp_client import McpClient

    client = McpClient(args.server, _root(args))
    if not client.is_configured():
        console.print(f"[red]MCP server '{args.server}' not configured[/red]")
        return 1
    if not client.is_enabled():
        console.print(f"[red]MCP server '{args.server}' is disabled in dashboard settings.[/red]")
        return 1
    arguments = _load_json(args.args, "--args")
    result = client.call_tool(args.tool, arguments)
    print(json.dumps(result, indent=2, default=str))
    return 0 if result.get("ok") else 1


def _cmd_mcp_freeze(args: argparse.Namespace) -> int:
    """Freeze or drift-check an MCP server's tool surface (mcp-to-ai-sdk)."""
    from runtime.mcp_client import McpClient
    from runtime.mcp_freeze import DEFAULT_LOCK, check_surface, write_lock

    server = args.tool
    if not server:
        console.print("[red]Usage: aizee mcp freeze <server> [--check][/red]")
        return 1
    client = McpClient(server, _root(args))
    if not client.is_configured():
        console.print(f"[red]MCP server '{server}' not configured[/red]")
        return 1
    tools_result = client.list_tools()
    if not tools_result.get("ok"):
        console.print(
            f"[red]tools/list failed for '{server}': "
            f"{tools_result.get('error', 'unknown error')}[/red]"
        )
        return 1
    tools = tools_result.get("tools") or []
    lock = _root(args) / DEFAULT_LOCK
    if args.check:
        report = check_surface(server, tools, lock)
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        if report.frozen_count == 0:
            console.print(
                f"[yellow]no frozen baseline for '{server}' — "
                f"run `aizee mcp freeze {server}` first[/yellow]"
            )
            return 1
        if not report.ok:
            console.print(
                f"[red]drift[/red] +{len(report.added)}/-{len(report.removed)} "
                f"changed:{len(report.changed)}"
            )
        return 0 if report.ok else 1
    path = write_lock(lock, server, tools)
    console.print(f"[green]frozen[/green] {len(tools)} tools → {path}")
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    """Validate/run/resume/compile inert JSON plans (callscript-style)."""
    from runtime.call_plan import PlanState, run_plan, validate_plan

    if args.plan_action == "compile":
        return _plan_compile(args)
    plan_path = Path(args.plan_file or args.file)
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        console.print(f"[red]cannot read plan: {exc}[/red]")
        return 1
    if args.plan_action == "validate":
        report = validate_plan(plan)
        if args.json:
            print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
            return 0 if report.ok else 1
        status = "[green]valid[/green]" if report.ok else "[red]invalid[/red]"
        console.print(f"plan {report.plan_hash}: {status}, tools={report.tools_used}")
        for issue in report.issues:
            console.print(f"  [red]s{issue.step}[/red] {issue.code}: {issue.message}")
        return 0 if report.ok else 1
    if args.plan_action == "ghost":
        return _plan_ghost(args, plan)
    # run / resume — mount a conservative builtin tool surface
    tools = _plan_tools(_root(args))
    state = None
    if args.plan_action == "resume":
        try:
            state = PlanState.from_dict(json.loads(Path(args.file).read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as exc:
            console.print(f"[red]cannot read state: {exc}[/red]")
            return 1
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    cache = None
    if getattr(args, "memo", False):
        from runtime.step_cache import StepCache

        cache = StepCache(_root(args) / "state" / "step-cache")
    prefetcher = None
    if getattr(args, "lookahead", 0):
        from runtime.prefetch import Prefetcher

        prefetcher = Prefetcher(tools=tools)
        prefetcher.start()
    events: list[dict[str, Any]] = []
    try:
        result = run_plan(
            plan,
            tools,
            state=state,
            max_calls=args.max_calls,
            cache=cache,
            memo_default=getattr(args, "memo", False),
            prefetch=prefetcher.suggest if prefetcher is not None else None,
            lookahead=getattr(args, "lookahead", 0),
            on_event=events.append,
        )
    finally:
        if prefetcher is not None:
            prefetcher.stop()
    if args.json:
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False, default=str))
    else:
        console.print(
            f"status: {result.status}  calls: {result.calls}  "
            f"cache_hits: {result.state.cache_hits}  value: {result.value!r}"
        )
        if result.error:
            console.print(f"  [red]{result.error.code}[/red] {result.error.message}")
        if result.status == "suspended":
            state_file = plan_path.with_suffix(".state.json")
            state_file.write_text(json.dumps(result.state.to_dict(), indent=2), encoding="utf-8")
            console.print(f"[cyan]state → {state_file} (resume: aizee plan resume {state_file} --plan-file {plan_path})[/cyan]")
    return 0 if result.status == "completed" else 1


def _plan_tools(root: Path) -> dict[str, Any]:
    """Builtin plan tool surface — read-only helpers, no side effects."""
    from runtime.models_catalog import load_catalog

    return {
        "echo": lambda **kw: kw,
        "add": lambda a, b: a + b,
        "mul": lambda a, b: a * b,
        "upper": lambda s: str(s).upper(),
        "skill_count": lambda: len(list((root / "skills").glob("*.md"))),
        "catalog_count": lambda: len(load_catalog(root)),
    }


def _plan_compile(args: argparse.Namespace) -> int:
    """ECR: compile a recorded action trace into an inert plan (model-free replay)."""
    from runtime.trace_compile import compile_trace_file

    try:
        report = compile_trace_file(Path(args.file))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        console.print(f"[red]cannot compile trace: {exc}[/red]")
        return 1
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        out = Path(args.file).with_suffix(".plan.json")
        out.write_text(json.dumps(report.plan, indent=2, ensure_ascii=False), encoding="utf-8")
        status = "[green]valid[/green]" if report.validation_ok else "[red]invalid[/red]"
        console.print(
            f"{status} — compiled {report.steps_emitted} steps from {report.events_seen} "
            f"events ({report.skipped} skipped, {report.deduplicated} deduped) -> {out}"
        )
        for issue in report.issues:
            console.print(f"  [red]{issue}[/red]")
    return 0 if report.validation_ok else 1


def _plan_ghost(args: argparse.Namespace, plan: dict[str, Any]) -> int:
    """Onion-skin preview — what the plan WOULD do, without executing."""
    from runtime.call_plan import PlanState, plan_hash
    from runtime.plan_ghost import ghost_plan, render_ghost
    from runtime.step_cache import StepCache

    state = None
    if getattr(args, "state", ""):
        try:
            state = PlanState.from_dict(json.loads(Path(args.state).read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as exc:
            console.print(f"[red]cannot read state: {exc}[/red]")
            return 1
    ghost = ghost_plan(plan, state=state, cache=StepCache(_root(args) / "state" / "step-cache"))
    ghost["plan_hash"] = plan_hash(plan)
    if args.json:
        print(json.dumps(ghost, indent=2, ensure_ascii=False, default=str))
    else:
        console.print(render_ghost(ghost))
    return 0


def cmd_replay(args: argparse.Namespace) -> int:
    """Scrub the audit log as a dope-sheet timeline (Theatre.js adoption)."""
    from runtime.replay import ReplayTrack, load_frames

    log = _root(args) / "state" / "audit.log"
    frames = load_frames(log, event_type=args.type or None, limit=args.tail or None)
    track = ReplayTrack(frames)
    if args.head is not None:
        track.scrub(args.head)
    if args.json:
        print(json.dumps(track.to_dict(), indent=2, ensure_ascii=False))
    else:
        console.print(track.render(tail=args.show or None))
    return 0


def cmd_events(args: argparse.Namespace) -> int:
    """Inspect the event bus — persisted log tail or topic stats."""
    log = _root(args) / "state" / "events.jsonl"
    rows: list[dict[str, Any]] = []
    if log.exists():
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    if args.events_action == "stats":
        counts: dict[str, int] = {}
        for row in rows:
            topic = str(row.get("topic", "?"))
            counts[topic] = counts.get(topic, 0) + 1
        if args.json:
            print(json.dumps({"total": len(rows), "by_topic": counts}, indent=2))
        else:
            console.print(f"{len(rows)} events — {counts}")
        return 0
    # tail
    tail = rows[-args.tail :] if args.tail else rows[-20:]
    if args.json:
        print(json.dumps(tail, indent=2, ensure_ascii=False))
    else:
        for row in tail:
            topic = row.get("topic", "?")
            rest = {k: v for k, v in row.items() if k not in ("topic", "ts")}
            console.print(f"  [cyan]{topic:14}[/cyan] {rest}")
    return 0


def cmd_farm(args: argparse.Namespace) -> int:
    """Task farm — submit/lease/heartbeat/complete across workers (OpenToonz)."""
    from runtime.task_farm import FarmError, TaskFarm

    farm = TaskFarm(_root(args) / "state" / "farm")
    act = args.farm_action
    try:
        if act == "submit":
            task = farm.submit(
                args.tool,
                _load_json(args.args or "{}", "--args"),
                name=args.name or "",
            )
            console.print(f"[green]task {task.id}[/green] submitted ({task.tool})")
            return 0
        if act == "list":
            tasks = farm.list_tasks(status=args.status or None)
            if args.json:
                print(json.dumps([t.__dict__ for t in tasks], indent=2, default=str))
            else:
                for t in tasks:
                    console.print(f"  {t.id}  {t.status:7} {t.tool}  worker={t.worker or '-'}")
            return 0
        if act == "status":
            print(json.dumps(farm.stats(), indent=2, default=str))
            return 0
        if act == "reap":
            reaped = farm.reap_expired()
            console.print(f"reaped {len(reaped)} expired leases: {reaped}")
            return 0
        if act == "claim":
            claimed = farm.claim(args.worker, lease_seconds=args.lease)
            print(json.dumps(claimed.__dict__ if claimed else None, indent=2, default=str))
            return 0 if claimed else 1
        if act == "heartbeat":
            task = farm.heartbeat(args.worker, args.task, extend=args.lease)
            console.print(f"[green]heartbeat[/green] lease→{task.lease_until:.0f}")
            return 0
        if act == "complete":
            result = _load_json(args.result or "null", "--result")
            farm.complete(args.worker, args.task, result=result)
            console.print(f"[green]task {args.task} done[/green]")
            return 0
        if act == "fail":
            farm.fail(args.worker, args.task, args.error or "worker error")
            console.print(f"[yellow]task {args.task} failed[/yellow]")
            return 0
        if act == "work":
            return _farm_work(farm, args)
    except FarmError as exc:
        console.print(f"[red]{exc.error_code}[/red] {exc.message}")
        return 1
    return 0


def _farm_work(farm: Any, args: argparse.Namespace) -> int:
    """Inline worker loop: claim → run tool → heartbeat/complete."""
    tools = _plan_tools(_root(args))
    ran = 0
    while ran < args.max:
        task = farm.claim(args.worker, lease_seconds=args.lease)
        if task is None:
            break
        tool = tools.get(task.tool)
        try:
            if tool is None:
                farm.fail(args.worker, task.id, f"unknown tool {task.tool}")
                continue
            result = tool(**task.args)
            farm.complete(args.worker, task.id, result=result)
            ran += 1
        except Exception as exc:
            farm.fail(args.worker, task.id, str(exc))
    console.print(f"[green]worker {args.worker}[/green] completed {ran} task(s)")
    return 0


def cmd_ui(args: argparse.Namespace) -> int:
    """Schema-driven UI concepts — data panes any frontend can render."""
    from runtime.ui_concepts import frontmatter_concepts, pane_for

    if args.file:
        pane = frontmatter_concepts(args.file)
    elif args.spec:
        pane = pane_for(args.title or "pane", _load_json(args.spec, "--spec"))
    else:
        console.print("[red]Provide --file <md> or --spec '{json}'[/red]")
        return 1
    print(json.dumps(pane, indent=2, ensure_ascii=False, default=str))
    return 0


def cmd_impact(args: argparse.Namespace) -> int:
    """Diff blast radius over the graphify dependency graph (Understand-Anything)."""
    from runtime.impact import ImpactAnalyzer, ImpactError, changed_files, render_report

    root = _root(args)
    try:
        files = changed_files(root, base=args.base or None, staged=args.staged)
        if args.files:
            files += [f.strip() for f in args.files.split(",") if f.strip()]
        if not files:
            console.print("[yellow]No changed files — nothing to analyze.[/yellow]")
            return 0
        report = ImpactAnalyzer(root).analyze(files, max_depth=args.depth)
    except ImpactError as exc:
        console.print(f"[red]{exc}[/red]")
        return 1
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(render_report(report))
    return 0


def cmd_tour(args: argparse.Namespace) -> int:
    """Dependency-ordered guided architecture tour (Understand-Anything)."""
    from runtime.tour import TourBuilder, TourError, render_tour

    root = _root(args)
    try:
        tour = TourBuilder(root).build(max_stops=args.stops, per_stop=args.per_stop)
    except TourError as exc:
        console.print(f"[red]{exc}[/red]")
        return 1
    if args.json:
        print(json.dumps(tour.to_dict(), indent=2, ensure_ascii=False))
        return 0
    text = render_tour(tour)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
        console.print(f"[green]tour written → {args.out}[/green]")
    else:
        print(text)
    return 0


def cmd_check_docs(args: argparse.Namespace) -> int:
    """Validate [[file#symbol]] links + localized-README parity."""
    from runtime.doc_links import check_links
    from runtime.readme_parity import check_readme_parity

    root = _root(args)
    report = check_links(root)
    parity = check_readme_parity(root)
    if args.json:
        print(json.dumps(
            {"links": report.to_dict(), "readme_parity": parity.to_dict()},
            indent=2, ensure_ascii=False,
        ))
        return 0 if (report.ok and parity.ok) else 1
    console.print(
        f"{report.files} docs, {report.links} links — "
        f"[{'green' if report.ok else 'red'}]{len(report.issues)} broken[/]"
    )
    if report.links == 0:
        console.print(
            "  [yellow]no \\[\\[file#symbol]] links found — "
            "the drift gate has nothing to validate[/yellow]"
        )
    for issue in report.issues[:50]:
        console.print(f"  [red]{issue.source}[/red] → {issue.target}: {issue.reason}")
    console.print(
        f"README parity: {parity.compared} localized file(s) — "
        f"[{'green' if parity.ok else 'red'}]{len(parity.issues)} issue(s)[/]"
    )
    for p_issue in parity.issues[:50]:
        console.print(
            f"  [red]{p_issue.file}[/red] {p_issue.check}: "
            f"expected {p_issue.expected}, found {p_issue.found}"
        )
    return 0 if (report.ok and parity.ok) else 1


def cmd_chat(args: argparse.Namespace) -> int:
    k = _kernel(args)
    if args.message:
        result = k.chat_message(args.message)
        print(json.dumps(result, indent=2, default=str))
        return 0
    console.print("[cyan]aiZee Chat (type 'exit' to quit)[/cyan]")
    while True:
        try:
            msg = input("> ")
        except (EOFError, KeyboardInterrupt):
            break
        if not msg or msg.lower() == "exit":
            break
        result = k.chat_message(msg)
        print(json.dumps(result, indent=2, default=str))
    return 0


def ci_failure_output(output: str, limit: int = 3000) -> str:
    """Return failure output with leading ERROR lines preserved before the tail."""
    if len(output) <= limit:
        return output
    errors = [line for line in output.splitlines() if "ERROR:" in line]
    tail = output[-limit:]
    if not errors or all(line in tail for line in errors):
        return tail
    shown = errors[:80]
    omitted = len(errors) - len(shown)
    header = "\n".join(shown)
    if omitted:
        header += f"\n... ({omitted} more ERROR lines)"
    return f"{header}\n\n--- output tail ---\n{tail}"


def cmd_ci(args: argparse.Namespace) -> int:
    from runtime.ci import CIPipeline

    pipeline = CIPipeline(_root(args))
    rc = pipeline.run(skip_pytest=args.skip_pytest)
    for r in pipeline.results:
        color = "green" if r["ok"] else "red"
        console.print(f"[{color}]{r['name']}: {'PASS' if r['ok'] else 'FAIL'}[/{color}]")
    for r in pipeline.results:
        if not r["ok"]:
            output = str(r.get("output") or "(no output)")
            console.print(f"[red]--- {r['name']} output ---[/]\n{ci_failure_output(output)}")
    return rc


def cmd_agent(args: argparse.Namespace) -> int:
    k = _kernel(args)
    if args.subcommand == "spawn":
        scope = _load_json(args.scope, "--scope", expected_type=list)
        lords = _load_json(getattr(args, "lords", "") or "", "--lords", expected_type=list)
        result = k.spawn_agent(args.agent_id, args.persona, scope, lords=lords)
        print(json.dumps(result, indent=2, default=str))
    elif args.subcommand == "delegate":
        arguments = _load_json(args.args, "--args")
        result = k.delegate(args.agent_id, args.action, **arguments)
        print(json.dumps(result, indent=2, default=str))
    elif args.subcommand == "list":
        print(json.dumps(k.pool.list_agents(), indent=2, default=str))
    elif args.subcommand == "sync":
        print(json.dumps(k.pool.synchronize(), indent=2, default=str))
    elif args.subcommand == "manifest":
        import yaml as _yaml

        from runtime.gitagent import build_manifest, write_manifest

        if args.write or args.out:
            out = Path(args.out) if args.out else None
            written = write_manifest(k.root, out)
            console.print(f"[green]manifest written:[/green] {written}")
        else:
            print(
                _yaml.safe_dump(
                    build_manifest(k.root), sort_keys=False, allow_unicode=True, width=100
                )
            )
    return 0


def cmd_persona(args: argparse.Namespace) -> int:
    k = _kernel(args)
    if args.persona_action == "list":
        print(json.dumps(k.persona.list_personas(), indent=2))
    elif args.persona_action == "catalog":
        catalog = [
            {
                "code": code,
                "name": info.get("name", code),
                "skill": info.get("skill", ""),
                "lords": info.get("lords", []),
                "keywords": info.get("keywords", []),
            }
            for code, info in k.persona.PERSONAS.items()
        ]
        print(json.dumps(catalog, indent=2, ensure_ascii=False))
    elif args.persona_action == "detect":
        text = " ".join(args.text)
        if not text:
            console.print("[red]Provide text as positional arguments.[/red]")
            return 1
        if args.multi:
            result = k.persona.detect_multiple(text, max_personas=args.max_personas, max_lords=args.max_lords)
        else:
            result = k.detect_persona(text)
        for skill_name in result.get("skills", []):
            k.skill_lifecycle.record_view(skill_name)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def cmd_skill(args: argparse.Namespace) -> int:
    k = _kernel(args)
    resolver = k.skill_resolver
    if args.skill_subcommand == "list":
        for name in resolver.list_skills():
            console.print(f"[cyan]{name}[/cyan]")
    elif args.skill_subcommand == "invoke":
        content = resolver.load(args.name)
        if content is None:
            console.print(f"[red]Skill '{args.name}' not found[/red]")
            return 1
        k.skill_lifecycle.record_use(args.name)
        console.print(Panel(f"[cyan]{args.name}[/cyan]\n\n{content}", title="Skill"))
    elif args.skill_subcommand == "search":
        query = args.query.lower()
        for name in resolver.list_skills():
            if query in name.lower():
                console.print(f"[cyan]{name}[/cyan]")
    elif args.skill_subcommand == "eject":
        # Copy a skill's source into the project for deep customization.
        content = resolver.load(args.name)
        if content is None:
            console.print(f"[red]Skill '{args.name}' not found[/red]")
            return 1
        dest_dir = _project_root(args) / ".aizee" / "skills"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{args.name}.md"
        dest.write_text(content, encoding="utf-8")
        console.print(f"[green]Ejected[/green] {args.name} -> {dest}")
    elif args.skill_subcommand == "validate":
        from runtime.skill_validator import validate_skills

        report = validate_skills(k.root / "skills")
        if args.json:
            print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        else:
            for f in report.findings:
                color = "red" if f.level == "error" else "yellow"
                console.print(f"[{color}]{f.level.upper():5}[/{color}] {f.skill}: [{f.rule}] {f.message}")
            verdict = "green]PASS" if report.ok else "red]FAIL"
            console.print(
                f"[{verdict}[/] — {report.skills_checked} skills, "
                f"{len(report.errors)} errors, {len(report.warnings)} warnings"
            )
        return 0 if report.ok else 1
    elif args.skill_subcommand == "install":
        from runtime.harness_exporter import install_auto, install_skill
        from runtime.install_state import InstallState

        if args.harness == "auto":
            result = install_auto(
                k.root / "skills", args.name, force=args.force, dry_run=args.dry_run
            )
            if args.json:
                print(json.dumps(result, indent=2, ensure_ascii=False))
            else:
                verb = "Would install" if args.dry_run else "Auto-installed"
                color = "cyan" if args.dry_run else "green"
                console.print(
                    f"[{color}]{verb}[/{color}] {result['skill']} -> "
                    f"{result['installed']} harnesses (skipped: {', '.join(result['skipped_harnesses']) or 'none'})"
                )
            return 0 if result["ok"] else 1
        r = install_skill(
            k.root / "skills",
            args.name,
            args.harness,
            args.dest,
            args.force,
            dry_run=args.dry_run,
        )
        if r.ok and not args.dry_run:
            InstallState(k.root).record(args.name, args.harness, Path(r.dest), r.files)
        if args.json:
            print(json.dumps(r.to_dict(), indent=2, ensure_ascii=False))
        elif r.ok:
            verb = "Would install" if args.dry_run else "Installed"
            color = "cyan" if args.dry_run else "green"
            console.print(
                f"[{color}]{verb}[/{color}] {r.skill} -> {r.dest} ({len(r.files)} files)"
            )
        else:
            console.print(f"[red]Failed[/red] {r.skill}: {r.error}")
        return 0 if r.ok else 1
    elif args.skill_subcommand == "uninstall":
        from runtime.install_state import InstallState

        state = InstallState(k.root)
        records = state.find(args.name, args.harness or None)
        if not records:
            console.print(
                f"[red]No recorded install of '{args.name}'"
                f"{' on ' + args.harness if args.harness else ''} — "
                f"run 'aizee skill install-status' to see the ledger[/red]"
            )
            return 1
        if not args.yes:
            for rec in records:
                console.print(f"  would remove [{rec.harness}] {rec.dest} ({len(rec.files)} files)")
            console.print("[yellow]Dry run[/yellow] — pass --yes to delete the recorded files")
            return 0
        failures = 0
        for rec in records:
            try:
                dest = Path(rec.dest)
                # dir skills: files are relative to dest; flat skills: dest IS
                # the file and files are relative to its parent dir.
                base = dest if dest.is_dir() else dest.parent
                for rel in rec.files:
                    fp = base / rel
                    if fp.is_file():
                        fp.unlink()
                if dest.is_dir():
                    for d in sorted(
                        (p for p in dest.rglob("*") if p.is_dir()),
                        key=lambda p: len(p.parts),
                        reverse=True,
                    ):
                        with contextlib.suppress(OSError):
                            d.rmdir()
                    dest.rmdir()
                console.print(f"[green]Removed[/green] {rec.harness}: {rec.dest}")
            except OSError as exc:
                failures += 1
                console.print(f"[red]Failed[/red] {rec.dest}: {exc}")
        if not failures:
            state.remove(args.name, args.harness or None)
        return 0 if failures == 0 else 1
    elif args.skill_subcommand == "install-status":
        from runtime.install_state import InstallState

        state = InstallState(k.root)
        entries = state.entries()
        drift = state.check()
        if args.json:
            print(
                json.dumps(
                    {
                        "installs": {kk: v.to_dict() for kk, v in entries.items()},
                        "drift": drift.to_dict(),
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )
            return 0 if drift.ok else 1
        if not entries:
            console.print("[dim]No recorded harness installs[/dim]")
        for key, rec in sorted(entries.items()):
            console.print(f"  [cyan]{key}[/cyan] -> {rec.dest} ({len(rec.files)} files)")
        for m in drift.missing:
            console.print(f"  [red]missing[/red] {m}")
        for c in drift.changed:
            console.print(f"  [yellow]changed[/yellow] {c}")
        if drift.ok and entries:
            console.print(f"[green]{drift.entries} installs verified[/green]")
        return 0 if drift.ok else 1
    elif args.skill_subcommand == "compat":
        from runtime.skill_host_compat import scan_skills

        names = list(args.names) if args.names else None
        compat_report = scan_skills(_root(args), names)
        if args.json:
            print(json.dumps(compat_report.to_dict(), indent=2, ensure_ascii=False))
            return 0 if compat_report.ok else 1
        for finding in compat_report.findings:
            color = "red" if finding.level == "error" else "yellow"
            loc = f":{finding.line}" if finding.line else ""
            console.print(
                f"[{color}]{finding.level}[/{color}] {finding.skill}{loc} "
                f"[{finding.rule}] {finding.message}"
            )
        verdict = "green]PASS" if compat_report.ok else "red]FAIL"
        console.print(
            f"[{verdict}[/] — {compat_report.skills} skills, {compat_report.errors} errors, {compat_report.warnings} warnings"
        )
        return 0 if compat_report.ok else 1
    elif args.skill_subcommand == "emit-openai":
        from runtime.harness_exporter import emit_openai_binding

        r = emit_openai_binding(k.root / "skills", args.name, force=args.force)
        if args.json:
            print(json.dumps(r.to_dict(), indent=2, ensure_ascii=False))
        elif r.ok:
            console.print(f"[green]Wrote[/green] {r.dest}")
        else:
            console.print(f"[red]Failed[/red] {r.skill}: {r.error}")
        return 0 if r.ok else 1
    elif args.skill_subcommand == "link":
        from runtime.harness_exporter import harnesses, resolve_harness_dir

        if args.pack:
            from runtime.plugin_packager import pack_plugin

            pr = pack_plugin(_root(args), Path(args.pack))
            if args.json:
                print(json.dumps(pr.to_dict(), indent=2, ensure_ascii=False))
            elif pr.ok:
                console.print(f"[green]Packed[/green] {pr.dest} ({len(pr.files)} files)")
            else:
                console.print(f"[red]Pack failed[/red] {pr.error}")
            return 0 if pr.ok else 1
        skill_src = _root(args) / "SKILL.md"
        if not skill_src.exists():
            console.print("[red]Root SKILL.md not found — cannot link.[/red]")
            return 1
        targets = [args.harness] if args.harness else sorted(harnesses())
        link_results: list[dict[str, Any]] = []
        for harness in targets:
            try:
                dest_dir = resolve_harness_dir(harness) / "aizee"
                dest_dir.mkdir(parents=True, exist_ok=True)
                (dest_dir / "SKILL.md").write_text(skill_src.read_text(encoding="utf-8"), encoding="utf-8")
                link_results.append({"harness": harness, "ok": True, "dest": str(dest_dir)})
            except (ValueError, OSError) as exc:
                link_results.append({"harness": harness, "ok": False, "error": str(exc)})
        if args.json:
            print(json.dumps(link_results, indent=2, ensure_ascii=False))
        else:
            for lr in link_results:
                mark = "[green]linked[/green]" if lr["ok"] else "[red]failed[/red]"
                detail = lr.get("dest") or lr.get("error", "")
                console.print(f"{mark} {lr['harness']}: {detail}")
        return 0 if all(lr["ok"] for lr in link_results) else 1
    elif args.skill_subcommand == "index":
        from runtime.harness_exporter import build_discovery_index

        index = build_discovery_index(_root(args) / "skills")
        write_index = args.write or bool(args.out)
        if write_index:
            index_path = Path(args.out) if args.out else _root(args) / "skill-index.json"
            if not index_path.is_absolute():
                index_path = _root(args) / index_path
            index_path.write_text(
                json.dumps(index, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        if args.json or not write_index:
            print(json.dumps(index, indent=2, ensure_ascii=False))
        else:
            console.print(
                f"[green]index written:[/green] {index_path} ({index['count']} skills)"
            )
        return 0
    elif args.skill_subcommand == "lint":
        from runtime.skill_lint import run_lint

        lint_report = run_lint(_root(args), write=args.write_index)
        if args.json:
            print(json.dumps(lint_report, indent=2, ensure_ascii=False))
            return 0 if lint_report["ok"] else 1
        console.print(
            f"{lint_report['skills']} skills — "
            f"{len(lint_report['issues'])} with issues, "
            f"{len(lint_report['collisions'])} collisions"
        )
        for name, issues in lint_report["issues"].items():
            console.print(f"  [yellow]{name}[/yellow]: {'; '.join(issues)}")
        for col in lint_report["collisions"]:
            console.print(f"  [red]collision[/red] {col['a']} ↔ {col['b']} ({col['reason']})")
        if lint_report["index"]:
            console.print(f"[green]index written:[/green] {lint_report['index']}")
        return 0 if lint_report["ok"] else 1
    elif args.skill_subcommand == "scan":
        from runtime.skill_scan import scan_tree

        scan_report = scan_tree(_root(args))
        if args.json:
            print(json.dumps(scan_report, indent=2, ensure_ascii=False))
            return 0 if scan_report["ok"] else 1
        console.print(
            f"{scan_report['files_scanned']} files scanned — "
            f"[{'red' if scan_report['high'] else 'green'}]{scan_report['high']} high findings[/]"
        )
        for path, findings in scan_report["findings"].items():
            for f in findings:
                console.print(f"  [{f['severity']}] {path}:{f['line']} {f['rule']} — {f['excerpt'][:80]}")
        return 0 if scan_report["ok"] else 1
    elif args.skill_subcommand == "lifecycle":
        return _cmd_skill_lifecycle(k, args)
    elif args.skill_subcommand == "lock-check":
        from runtime.skill_lock import SkillLock

        lock_rep = SkillLock(_root(args)).check()
        if args.json:
            print(json.dumps(lock_rep.to_dict(), indent=2, ensure_ascii=False))
            return 0 if lock_rep.ok else 1
        console.print(
            f"{lock_rep.locked} locked — "
            f"[{'red' if lock_rep.changed else 'green'}]{len(lock_rep.changed)} changed[/], "
            f"{len(lock_rep.missing)} missing, {len(lock_rep.extra)} unlocked"
        )
        for n in lock_rep.changed:
            console.print(f"  [yellow]changed[/yellow] {n}")
        for n in lock_rep.missing:
            console.print(f"  [red]missing[/red] {n}")
        for n in lock_rep.extra:
            console.print(f"  [dim]unlocked[/dim] {n}")
        return 0 if lock_rep.ok else 1
    elif args.skill_subcommand == "lock-update":
        from runtime.skill_lock import SkillLock

        locked_n = SkillLock(_root(args)).record_all_local()
        console.print(f"[green]skills-lock.json updated[/green] — {locked_n} skills locked")
        return 0
    elif args.skill_subcommand == "media-fetch":
        return _cmd_skill_media_fetch(args)
    elif args.skill_subcommand == "efficacy":
        return _cmd_skill_efficacy(k, args)
    return 0


def cmd_profile(args: argparse.Namespace) -> int:
    """aizee profile — versioned context profiles over the skill index."""
    from runtime.context_profiles import (
        BudgetExceededError,
        ContextProfileError,
        compile_profile,
        explain,
        list_profiles,
        load_profile,
    )

    root = _root(args)
    try:
        if args.profile_action == "show":
            if not args.profile_id:
                for pid in list_profiles(root):
                    console.print(f"[cyan]{pid}[/cyan]")
                return 0
            p = load_profile(root, args.profile_id)
            if args.json:
                print(
                    json.dumps(
                        {
                            "id": p.id,
                            "description": p.description,
                            "required": list(p.required),
                            "select_all": p.select_all,
                            "selection": p.selection,
                            "budget_tokens": p.budget_tokens,
                            "budget_mode": p.budget_mode,
                            "source_digest": p.source_digest,
                        },
                        indent=2,
                        ensure_ascii=False,
                    )
                )
            else:
                console.print(
                    Panel(
                        f"[cyan]{p.id}[/cyan]\n\n{p.description}\n\n"
                        f"required: {', '.join(p.required) or '—'}\n"
                        f"select: {'all' if p.select_all else 'required'}   selection: {p.selection}\n"
                        f"budget: {p.budget_tokens} tokens ({p.budget_mode})\n"
                        f"digest: {p.source_digest[:16]}…",
                        title="Context Profile",
                    )
                )
        elif args.profile_action == "preview":
            plan = compile_profile(
                root,
                args.profile_id,
                selection=args.selection or None,
                include=tuple(args.include or []),
                exclude=tuple(args.exclude or []),
                harness=args.harness,
            )
            _print_plan(plan, args.json)
        elif args.profile_action == "explain":
            info = explain(root, args.entry_id, harness=args.harness)
            if args.json:
                print(json.dumps(info, indent=2, ensure_ascii=False))
            else:
                console.print(
                    Panel(
                        f"[cyan]{info['id']}[/cyan]\n\n{info['description']}\n\n"
                        f"module: {info['module']}   file: {info['file']}\n"
                        f"triggers: {', '.join(info['triggers']) or '—'}\n"
                        f"digest: {info['contentDigest'][:16]}…   ~{info['estimate']['tokens']} tokens",
                        title="Registry Entry",
                    )
                )
        return 0
    except BudgetExceededError as exc:
        _print_plan(exc.plan, args.json, prefix="[red]BUDGET EXCEEDED[/red] ")
        console.print(f"[red]{exc.message}[/red]")
        return 1
    except ContextProfileError as exc:
        console.print(f"[red]{exc.message}[/red]")
        return 1


def _print_plan(plan: dict[str, Any], as_json: bool, prefix: str = "") -> None:
    if as_json:
        print(json.dumps(plan, indent=2, ensure_ascii=False))
        return
    s = plan["summary"]
    est = plan["estimate"]
    status_color = "yellow" if plan["status"] == "warning" else "green"
    console.print(
        f"{prefix}[cyan]{plan['profile']}[/cyan] [{status_color}]{plan['status']}[/{status_color}] "
        f"({plan['disposition']})"
    )
    console.print(
        f"  selected: {s['selected']}/{s['registryEntries']} entries   "
        f"required: {s['required']}   +{s['included']} -{s['excluded']}   "
        f"~{est['usedTokens']} metadata tokens (budget {est['maxTokens']}, {est['mode']})"
    )
    console.print(f"  planDigest: {plan['provenance']['planDigest'][:16]}…")


def cmd_hookify(args: argparse.Namespace) -> int:
    """aizee hookify — natural-language-style hook rules as md+frontmatter."""
    from runtime.hookify import evaluate, load_rules

    root = _root(args)
    rules, errors = load_rules(root)
    if args.hookify_action == "list":
        if args.json:
            print(
                json.dumps(
                    {
                        "rules": [r.to_dict() for r in rules],
                        "errors": errors,
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )
        else:
            for r in rules:
                state = "[green]on[/green]" if r.enabled else "[dim]off[/dim]"
                console.print(
                    f"{state} [cyan]{r.name}[/cyan] ({r.event}/{r.action}) — {r.source}"
                )
            for e in errors:
                console.print(f"  [red]error[/red] {e}")
        return 0 if not errors else 1
    payload = _load_json(args.payload, "--payload")
    verdicts = evaluate(args.event, payload, rules)
    if args.json:
        print(
            json.dumps(
                {"verdicts": [v.to_dict() for v in verdicts], "errors": errors},
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        for v in verdicts:
            color = "red" if v.action == "block" else "yellow"
            console.print(
                f"[{color}]{v.action}[/{color}] [{escape(v.rule)}] {escape(v.message)}"
            )
        for e in errors:
            console.print(f"  [red]error[/red] {e}")
    return 2 if any(v.action == "block" for v in verdicts) else 0


def cmd_shield(args: argparse.Namespace) -> int:
    """aizee shield — semantic-jailbreak (JB-*) detection toggle + ad-hoc scan."""
    from runtime.injection_detector import (
        InjectionDetector,
        InjectionTechnique,
        _jailbreak_shield_default,
    )
    from runtime.settings import get_settings_manager

    if args.shield_action == "scan":
        verdict = InjectionDetector().detect(args.text)
        if args.json:
            print(json.dumps(verdict.to_dict(), indent=2, ensure_ascii=False))
            return 2 if verdict.is_injection else 0
        if verdict.is_injection:
            console.print(f"[red]BLOCKED[/red] {escape(verdict.reason)}")
        elif verdict.is_suspicious:
            console.print(f"[yellow]SUSPICIOUS[/yellow] {escape(verdict.reason)}")
        else:
            console.print(f"[green]CLEAN[/green] {escape(verdict.reason)}")
        for s in verdict.signals:
            console.print(
                f"  [{s.severity.value}] {s.pattern_id}: "
                f"{escape(s.match[:80])} ({s.technique.value})"
            )
        return 2 if verdict.is_injection else 0

    mgr = get_settings_manager(_root(args))
    section = mgr.get_section("injection_defense")

    if args.shield_action in ("on", "off"):
        section["semantic_jailbreak"] = args.shield_action == "on"
        mgr.update_section("injection_defense", section)
        state = "enabled" if section["semantic_jailbreak"] else "disabled"
        console.print(
            f"[green]semantic_jailbreak {state}[/green] — applies on next "
            "kernel load or dashboard 'Restart aiZee'."
        )
        return 0

    # status
    configured = section.get("semantic_jailbreak", True)
    env_on = _jailbreak_shield_default()
    det = InjectionDetector()
    jb_patterns = sum(
        1
        for p in InjectionDetector._patterns
        if p.technique is InjectionTechnique.SEMANTIC_JAILBREAK
    )
    if args.json:
        print(json.dumps({
            "configured": configured,
            "env_default": env_on,
            "effective_for_new_detectors": det.semantic_jailbreak_enabled,
            "jb_patterns": jb_patterns,
            "env_var": "AIZEE_JAILBREAK_SHIELD",
        }, indent=2, ensure_ascii=False))
        return 0
    state = "[green]on[/green]" if configured else "[dim]off[/dim]"
    console.print(
        f"semantic_jailbreak shield: {state} "
        f"({jb_patterns} JB-* patterns; env default "
        f"{'on' if env_on else 'OFF via AIZEE_JAILBREAK_SHIELD'})"
    )
    return 0


def _vault_for_args(args: argparse.Namespace) -> tuple[SessionVault, dict[str, Any]]:
    """Build the settings-gated vault for this invocation."""
    from runtime.session_vault import SessionVault
    from runtime.settings import get_settings_manager

    mgr = get_settings_manager(_root(args))
    section = mgr.get_section("security_testing")
    return SessionVault(_root(args), enabled=bool(section.get("session_vault", False))), section


def cmd_authmatrix(args: argparse.Namespace) -> int:
    """aizee authmatrix — authorization-matrix replay for authorized access-control testing.

    Output is blind by design: labels, fingerprints, statuses, sizes, and
    changed field names — never credential values or response bodies. Classes
    are leads for manual investigation, never vulnerability verdicts.
    """
    from runtime.auth_matrix import AuthMatrixRunner, parse_plan

    vault, section = _vault_for_args(args)

    if args.authmatrix_action == "status":
        payload = {
            "auth_matrix": bool(section.get("auth_matrix", False)),
            "allow_mutating": bool(section.get("allow_mutating", False)),
            "session_vault": bool(section.get("session_vault", False)),
            "authorized_hosts": section.get("authorized_hosts", []),
        }
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            return 0
        state = "[green]enabled[/green]" if payload["auth_matrix"] else "[dim]disabled[/dim]"
        console.print(f"authorization matrix: {state}")
        mut = "[yellow]on[/yellow]" if payload["allow_mutating"] else "[dim]off[/dim]"
        console.print(f"mutating replay: {mut}")
        hosts = payload["authorized_hosts"]
        console.print(f"authorized hosts: {', '.join(hosts) if hosts else '(none declared)'}")
        return 0

    # run
    document = Path(args.file).read_text(encoding="utf-8") if args.file else sys.stdin.read()
    plan = parse_plan(document)
    ledger = _root(args) / "state" / "authmatrix-runs.jsonl"
    runner = AuthMatrixRunner(vault, section, ledger_path=ledger)
    result = runner.run(plan)
    data = result.to_dict()
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        for cell in data["cells"]:
            cls = cell["class"]
            color = {"access_gap": "red", "denied": "green", "public_identical": "yellow", "inconclusive": "dim"}[cls]
            console.print(escape(f"  {cell['endpoint']} [{cell['role']} {cell['fingerprint']}] ") + f"[{color}]{cls}[/{color}]" + escape(f" status={cell['status']} size={cell['size']}"))
            for reason in cell["reasons"]:
                console.print(escape(f"    — {reason}"))
            if cell["changed_fields"]:
                console.print(escape(f"    changed fields: {', '.join(cell['changed_fields'])}"))
        counts = data["class_counts"]
        console.print(escape(f"run complete: {result.requests_made} requests — ") + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())))
        if data["stopped_early"]:
            console.print(escape(f"stopped early: {data['stopped_early']}"))
        console.print("[dim]classes are leads for manual investigation, never vulnerability verdicts[/dim]")
    return 0


def cmd_vault(args: argparse.Namespace) -> int:
    """aizee vault — encrypted, blind-access browser session vault for authorized testing.

    Credential values are never printed: output is labels, hostnames, entry
    names, and counts only. Secrets enter the vault from files, never from
    command-line arguments (argv is visible in process lists and shell logs).
    """
    vault, section = _vault_for_args(args)
    action = args.vault_action

    if action == "status":
        enabled = bool(section.get("session_vault", False))
        payload: dict[str, Any] = {"enabled": enabled}
        if enabled:
            sessions = vault.list_sessions()
            payload["sessions"] = len(sessions)
            payload["hosts"] = len(vault.hosts())
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            return 0
        state = "[green]enabled[/green]" if enabled else "[dim]disabled[/dim]"
        console.print(f"session vault: {state}")
        if not enabled:
            console.print("[dim]Enable in Dashboard → Settings → Security Testing after reading the authorization notice.[/dim]")
        else:
            console.print(f"{payload['sessions']} session(s), {payload['hosts']} host(s)")
        return 0

    if action == "list":
        sessions = vault.list_sessions()
        if args.json:
            print(json.dumps({"sessions": sessions}, indent=2, ensure_ascii=False))
            return 0
        if not sessions:
            console.print("[dim]The vault is empty.[/dim]")
            return 0
        for entry in sessions:
            console.print(escape(f"  {entry['label']} — {entry['cookie_count']} cookie(s), headers: {', '.join(entry['header_names']) or 'none'}"))
            for host in entry["hosts"]:
                console.print(escape(f"    {host['host']}: cookies [{', '.join(host['cookie_names'])}] updated {host['updated']}"))
        return 0

    if action == "put":
        document = Path(args.file).read_text(encoding="utf-8") if args.file else sys.stdin.read()
        try:
            payload = json.loads(document)
        except json.JSONDecodeError as exc:
            raise CLIInputError(f"session document is not valid JSON: {exc}") from exc
        if not isinstance(payload, dict):
            raise CLIInputError("session document must be a JSON object with cookies/headers")
        cookies = payload.get("cookies", {})
        headers = payload.get("headers", {})
        if not isinstance(cookies, dict) or not isinstance(headers, dict):
            raise CLIInputError("cookies and headers must be JSON objects")
        vault.put_session(
            args.label, args.host,
            cookies={str(k): str(v) for k, v in cookies.items()},
            headers={str(k): str(v) for k, v in headers.items()},
            note=str(payload.get("note", "")),
        )
        console.print(f"[green]stored[/green] session material for {args.label} at {args.host}")
        return 0

    if action == "import":
        document = Path(args.file).read_text(encoding="utf-8") if args.file else sys.stdin.read()
        counts = vault.import_cookie_json(args.label, document, note=args.note)
        rendered = ", ".join(f"{host}: {count}" for host, count in sorted(counts.items()))
        console.print(f"[green]imported[/green] {rendered}")
        return 0

    # delete — argparse guarantees one of the five actions, so this is the fallthrough.
    removed = vault.delete_session(args.label, host=args.host or None)
    if removed:
        console.print(f"[yellow]deleted[/yellow] {args.label}" + (f" host {args.host}" if args.host else ""))
        return 0
    console.print("[dim]nothing matched[/dim]")
    return 1


def cmd_trust(args: argparse.Namespace) -> int:
    """aizee trust — trusted-folder registry for project-local instruction files."""
    from runtime.trusted_folders import TrustedFolders

    store = TrustedFolders(_root(args) / "state" / "trusted-folders.json", os_root=_root(args))
    action = args.trust_action
    if action == "enforce":
        store.set_enforce(args.mode == "on")
        console.print(f"[green]trust enforcement {'on' if store.enforced else 'off'}[/green]")
        return 0
    if action == "list":
        if args.json:
            print(json.dumps({"enforce": store.enforced, "folders": store.folders}, indent=2))
        else:
            console.print(f"enforcement: {'on' if store.enforced else '[dim]off[/dim]'}")
            for f in store.folders:
                console.print(f"  {f}")
            if not store.folders:
                console.print("  [dim](no trusted folders)[/dim]")
        return 0
    if action == "add":
        path = Path(args.path).expanduser().resolve()
        added = store.trust(path)
        console.print(f"[green]{'trusted' if added else 'already trusted'}[/green] {path}")
        return 0
    if action == "remove":
        path = Path(args.path).expanduser().resolve()
        removed = store.untrust(path)
        console.print(f"[green]{'removed' if removed else 'not in trust list'}[/green] {path}")
        return 0
    # check
    path = Path(args.path).expanduser().resolve()
    trusted = store.is_trusted(path)
    if args.json:
        print(json.dumps({"path": str(path), "trusted": trusted, "enforce": store.enforced}))
    else:
        color = "green" if trusted else "red"
        console.print(f"[{color}]{'trusted' if trusted else 'UNTRUSTED'}[/{color}] {path}")
    return 0 if trusted else 2


def cmd_meter(args: argparse.Namespace) -> int:
    """aizee meter — FreeHand-style per-turn context/cost/elapsed meter line."""
    from runtime.turn_meter import TurnMeter

    meter = TurnMeter(state_path=_root(args) / "state" / "turn-meter.json")
    if args.meter_action == "reset":
        meter.reset()
        console.print("[green]meter reset[/green]")
        return 0
    if args.meter_action == "tick":
        line = meter.line(
            context_tokens=args.context,
            input_tokens=args.in_tokens,
            output_tokens=args.out_tokens,
            cost_usd=args.cost,
            elapsed_s=args.elapsed,
        )
        print(line) if args.json else console.print(line)
        return 0
    # show
    if args.json:
        print(json.dumps({
            "turn": meter.turn, "total_input": meter.total_input,
            "total_output": meter.total_output, "total_cost": meter.total_cost,
        }, indent=2))
    else:
        console.print(
            f"turn {meter.turn} | in {meter.total_input:,} out {meter.total_output:,} | "
            f"cost ${meter.total_cost:.2f}"
        )
    return 0


def _evidence_input(raw: str) -> tuple[str, Path]:
    if "=" not in raw:
        raise CLIInputError("--input must use role=path")
    role, path = raw.split("=", 1)
    if not role.strip() or not path.strip():
        raise CLIInputError("--input must use non-empty role=path")
    return role.strip(), Path(path.strip())


def _project_file(args: argparse.Namespace, raw: str) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else _project_root(args) / path


def cmd_evidence(args: argparse.Namespace) -> int:
    """aizee evidence — governed text evidence packs with hash verification."""
    from runtime.evidence_pack import EvidenceInput, build_pack, verify_pack

    governed_root = _project_root(args).expanduser().resolve()
    if args.evidence_action == "build":
        inputs = [EvidenceInput(role, path) for role, path in map(_evidence_input, args.input)]
        pack = build_pack(
            governed_root,
            args.task,
            inputs,
            Path(args.out),
            leak_patterns=args.leak_pattern,
            max_files=args.max_files,
            max_bytes=args.max_bytes,
            allow_outside=args.allow_outside,
            sign=not args.no_sign,
        )
        if args.json:
            print(json.dumps(pack.to_dict(), indent=2, ensure_ascii=False))
        else:
            console.print(
                f"[green]built[/green] {pack.root} — {len(pack.files)} files, "
                f"{pack.total_bytes} bytes"
            )
        return 0
    report = verify_pack(
        _project_file(args, args.pack),
        require_signed=args.require_signed,
        public_key_hex=args.pubkey,
    )
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        color = {"verified": "green", "tampered": "red", "inconclusive": "yellow"}[report.verdict]
        console.print(f"[{color}]{report.verdict}[/{color}] {report.root}")
        for label, rows in (("missing", report.missing), ("changed", report.changed), ("extra", report.extra)):
            for row in rows:
                console.print(f"  [red]{label}[/red] {row}")
        if report.signature_detail:
            console.print(f"  [dim]signature: {report.signature_detail}[/dim]")
    if report.verdict == "verified":
        return 0
    return 1 if report.verdict == "tampered" else 2


def cmd_experience(args: argparse.Namespace) -> int:
    """aizee experience — evidence-bound improvement lessons + NO_ENTRY tombstones."""
    from runtime.experience_ledger import ExperienceLedger, make_entry

    ledger = ExperienceLedger(_root(args) / "state" / "experience-ledger.jsonl")
    if args.experience_action == "record":
        entry = make_entry(
            domain=args.domain,
            status=args.status,
            cue=args.cue,
            lesson=args.lesson,
            evidence=args.evidence,
            confidence=args.confidence,
            edits=args.edit,
            evidence_refs=args.evidence_ref,
            reason=args.reason,
            run_id=args.run_id,
        )
        ledger.append(entry)
        if args.json:
            print(json.dumps(entry.to_dict(), indent=2, ensure_ascii=False))
        else:
            console.print(f"[green]recorded[/green] {entry.id} [{entry.status}] {entry.domain}")
        return 0
    if args.experience_action == "export":
        count = ledger.export(_project_file(args, args.out), domain=args.domain)
        console.print(f"[green]exported[/green] {count} entries -> {args.out}")
        return 0
    if args.experience_action == "retract":
        record = ledger.retract(
            args.entry_id, args.evidence_ref, reason=args.reason, run_id=args.run_id
        )
        if args.json:
            print(json.dumps(record, indent=2, ensure_ascii=False))
        else:
            console.print(
                f"[green]retracted[/green] {record['evidence_ref']} from {record['target']}"
            )
        return 0
    if args.experience_action == "select":
        rows = ledger.select(args.cue, domain=args.domain, limit=args.limit)
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
        elif not rows:
            console.print("[dim]no injectable lessons matched[/dim]")
        else:
            for row in rows:
                console.print(f"[cyan]{row.get('id', '')}[/cyan] {row.get('cue', '')}")
        return 0
    if args.experience_action == "render":
        rows = ledger.select(args.cue, domain=args.domain, limit=args.limit)
        print(ledger.render_for_prompt(rows), end="")
        return 0
    rows = ledger.entries(domain=args.domain)
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    elif not rows:
        console.print("[dim]no experience entries[/dim]")
    else:
        for row in rows:
            status = row.get("status", "")
            color = "red" if status == "no_entry" else "green" if status == "adopted" else "yellow"
            label = row.get("reason") or row.get("cue", "")
            console.print(f"[{color}]{status}[/{color}] {row.get('id', '')} {label}")
    return 0


def _cmd_skill_media_fetch(args: argparse.Namespace) -> int:
    """aizee skill media-fetch — on-demand media-light packs from releases."""
    from runtime.skill_media import fetch_many, status_report

    root = _root(args)
    if args.check or (not args.names and not args.all):
        skills = args.names or None
        report = status_report(root, skills)
        if args.json:
            print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        elif not report.ok:
            console.print(f"[red]{report.error}[/red]")
        else:
            for pack in report.packs:
                color = {"installed": "green", "partial": "yellow", "missing": "red"}[pack.status]
                size = f"{pack.bytes / 1024 / 1024:.1f} MiB"
                console.print(
                    f"[{color}]{pack.status}[/{color}] {pack.skill} — "
                    f"{pack.files_present}/{pack.files_expected} files ({size})"
                )
        return 0 if report.ok else 1
    skills = ["__all__"] if args.all else list(args.names)
    results = fetch_many(root, skills, config.VERSION)
    if args.json:
        print(json.dumps([r.to_dict() for r in results], indent=2, ensure_ascii=False))
    else:
        for r in results:
            if r.ok:
                size = f"{r.bytes_written / 1024 / 1024:.1f} MiB"
                console.print(f"[green]fetched[/green] {r.skill} — {r.files} files ({size})")
            else:
                console.print(f"[red]failed[/red] {r.skill}: {r.error}")
                if r.advice:
                    console.print(f"  [dim]{r.advice}[/dim]")
    return 0 if all(r.ok for r in results) else 1


def _cmd_skill_efficacy(k: Any, args: argparse.Namespace) -> int:
    """aizee skill efficacy — before/after evidence ledger and badges."""
    from runtime.skill_efficacy import (
        SkillEfficacyStore,
        current_commit,
        efficacy_report,
        make_record,
    )

    store = SkillEfficacyStore(_root(args) / "state" / "skill-efficacy.jsonl")
    if args.efficacy_action == "record":
        try:
            rec = make_record(
                skill=args.name,
                scenario=args.scenario,
                verdict_with=args.verdict_with,
                verdict_without=args.verdict_without,
                model=args.model,
                commit=args.commit or current_commit(_root(args)),
                notes=args.notes,
            )
        except Exception as exc:
            console.print(f"[red]Invalid record:[/red] {exc}")
            return 1
        store.append(rec)
        if args.json:
            print(json.dumps(rec.to_dict(), indent=2, ensure_ascii=False))
        else:
            console.print(
                f"[green]recorded[/green] {rec.skill}/{rec.scenario} "
                f"delta={rec.delta:+d} rig={rec.rig}"
            )
        return 0
    report = efficacy_report(store, skill=args.name if args.efficacy_action == "report" else "")
    if args.json or args.efficacy_action == "badges":
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    if not report["skills"]:
        console.print("[dim]no efficacy records — every skill is unmeasured until proven[/dim]")
        return 0
    for name, info in report["skills"].items():
        color = {"proven": "green", "flat": "yellow", "harmful": "red"}.get(info["badge"], "dim")
        console.print(
            f"[{color}]{info['badge']:10}[/{color}] {name} "
            f"({info['records']} records, {info['helped']} helped, {info['regressions']} regressions)"
        )
    return 0


def _cmd_skill_lifecycle(k: Any, args: argparse.Namespace) -> int:
    """aizee skill lifecycle — deterministic skill-survival management."""
    mgr = k.skill_lifecycle
    action = args.lifecycle_action
    if action == "status":
        print(json.dumps(mgr.status(), indent=2, ensure_ascii=False))
        return 0
    if action == "evaluate":
        pending = mgr.evaluate(review_suspended=args.review_suspended)
        print(json.dumps({"archive_pending": pending}, indent=2))
        return 0
    if action == "register":
        m = mgr.register(args.name, origin=args.origin, reason=args.reason or "")
        print(json.dumps(m.to_dict(), indent=2))
        return 0
    if action == "use":
        mgr.record_use(args.name)
        return 0
    if action == "view":
        mgr.record_view(args.name)
        return 0
    if action == "archive":
        ok = mgr.archive(args.name, reason="manual" if args.manual else "evaluate")
        if ok:
            console.print(f"[green]Archived[/green] {args.name}")
            return 0
        console.print(f"[yellow]Not archived[/yellow] {args.name} (unmanaged, missing, or not on archive list)")
        return 1
    if action == "fold":
        mgr.fold(args.name, args.loser, reason=args.reason or "")
        console.print(f"[green]Folded[/green] {args.loser} -> {args.name}")
        return 0
    if action == "ledger":
        print(json.dumps(mgr.ledger(args.name), indent=2, ensure_ascii=False))
        return 0
    return 0


def cmd_docs(args: argparse.Namespace) -> int:
    k = _kernel(args)
    if args.docs_subcommand == "c4":
        from runtime.c4_docs import C4Generator

        graph = k.root / args.graph
        if not graph.exists():
            console.print(f"[red]Graph not found:[/red] {graph} — run `graphify` first")
            return 1
        written = C4Generator(graph).generate(k.root / args.out)
        for p in written:
            console.print(f"[green]wrote[/green] {p}")
    elif args.docs_subcommand == "convert":
        return _cmd_docs_convert(args)
    return 0


def _cmd_docs_convert(args: argparse.Namespace) -> int:
    """docs convert — governed local-document conversion (never in-process)."""
    from runtime.document_ingest import convert_document

    result = convert_document(
        args.file,
        root=_root(args),
        timeout_s=args.timeout,
        max_output_chars=args.max_chars,
    )
    if getattr(args, "json", False):
        print(json.dumps(result.to_dict(), ensure_ascii=False))
        return 0 if result.ok else 1
    if not result.ok:
        console.print(f"[red]{result.error}[/red] — {result.detail}")
        if result.needs_ocr:
            console.print("[dim]hint: this looks like a scanned PDF — OCR is opt-in and not installed[/dim]")
        return 1
    for warning in result.warnings:
        print(f"[aizee] warning: {warning}", file=sys.stderr)
    if args.out:
        Path(args.out).write_text(result.markdown, encoding="utf-8")
        console.print(
            f"[green]wrote[/green] {args.out} — {result.output_chars} chars in {result.duration_ms}ms"
        )
    else:
        print(result.markdown)
    return 0


def cmd_security(args: argparse.Namespace) -> int:
    """Security scan: built-in rules + external scanners (bandit/ruff-S/pip-audit/npm audit/composer audit/trivy)."""
    if args.security_subcommand == "scan":
        from runtime.security_scanner import scan_project

        target = Path(args.path).resolve() if args.path else _project_root(args)
        report = scan_project(target, use_tools=not args.no_tools)
        if args.json:
            print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
            return 0 if report.ok else 1
        console.print(
            f"[cyan]Scanned[/cyan] {report.target} — {report.files_scanned} files, "
            f"tools: {', '.join(report.tools_run) or 'none'}"
            + (f" (skipped: {', '.join(report.tools_skipped)})" if report.tools_skipped else "")
        )
        colors = {"blocker": "red", "high": "red", "medium": "yellow", "low": "dim"}
        for f in report.findings[: args.limit]:
            loc = f"{f.file}:{f.line}" if f.file else "-"
            console.print(
                f"[{colors[f.severity.value]}]{f.severity.value.upper():8}[/{colors[f.severity.value]}] "
                f"[{f.category}] {f.message} — {loc} ({f.scanner})"
            )
        if len(report.findings) > args.limit:
            console.print(f"[dim]... and {len(report.findings) - args.limit} more (--limit to raise)[/dim]")
        summary = report.summary()
        verdict = "green]PASS" if report.ok else "red]FAIL"
        console.print(
            f"[{verdict}[/] — {summary['blocker']} blockers, {summary['high']} high, "
            f"{summary['medium']} medium, {summary['low']} low"
            + (f" (+{report.suppressed} suppressed via inline markers)"
               if report.suppressed else "")
        )
        return 0 if report.ok else 1
    if args.security_subcommand == "mcp":
        return _cmd_security_mcp(args)
    return 0


_MCP_CONFIG_NAMES = (
    ".cursor/mcp.json", ".vscode/mcp.json", ".mcp.json",
    "mcp.json", ".devin/mcp_config.json",
)


def _jsonc_loads(text: str) -> dict[str, Any]:
    """Parse JSONC: strict JSON plus // and /* */ comments and trailing commas.

    IDE MCP configs (Cursor/VSCode) are commonly JSONC. Single pass with a
    string-state tracker so ``//`` inside URLs/strings is never mangled.
    """
    out: list[str] = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        elif ch == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1
                continue
            out.append(ch)
        else:
            out.append(ch)
        i += 1
    parsed: Any = json.loads("".join(out))
    return parsed if isinstance(parsed, dict) else {}
_MCP_HOME_CONFIGS = (
    ".cursor/mcp.json", ".claude.json", ".devin/mcp_config.json",
    ".codeium/windsurf/mcp_config.json",
)


def _mcp_config_files(args: argparse.Namespace) -> list[Path]:
    """Resolve MCP config files: explicit path, else well-known locations."""
    if args.path:
        return [Path(args.path).resolve()]
    base = _project_root(args)
    candidates = [*(base / n for n in _MCP_CONFIG_NAMES)]
    home = Path.home()
    if home != base:
        candidates.extend(home / n for n in _MCP_HOME_CONFIGS)
    return [p for p in candidates if p.is_file()]


def _cmd_security_mcp(args: argparse.Namespace) -> int:
    """Audit MCP server configs via mcp_auditor's 14 detectors + rug-pull baselines."""
    servers: dict[str, dict[str, Any]] = {}
    files = _mcp_config_files(args)
    for cfg_file in files:
        try:
            data = _jsonc_loads(cfg_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            console.print(f"[yellow]skipping unreadable config {cfg_file}: {exc}[/yellow]")
            continue
        raw = data.get("mcpServers") or data.get("mcp_servers") or {}
        if isinstance(raw, dict):
            for name, cfg in raw.items():
                if isinstance(cfg, dict):
                    servers.setdefault(str(name), cfg)
    if not servers:
        console.print("[yellow]No mcpServers found in discovered config files.[/yellow]")
        return 0
    auditor = _kernel(args).mcp_auditor
    findings = auditor.scan_config(servers)
    for name, cfg in servers.items():
        command = str(cfg.get("command", ""))
        cargs = [str(a) for a in (cfg.get("args") or [])]
        findings.extend(auditor.check_rugpull(name, command, cargs, {}))
        if args.lock:
            auditor.lock_server(name, command, cargs, {})
    if args.json:
        print(json.dumps([f.to_dict() for f in findings], indent=2, ensure_ascii=False))
    else:
        colors = {"critical": "red", "high": "red", "medium": "yellow", "low": "dim"}
        console.print(
            f"[cyan]Audited[/cyan] {len(servers)} MCP server(s) from {len(files)} config file(s)"
        )
        for f in findings:
            console.print(
                f"[{colors[f.severity.value]}]{f.severity.value.upper():8}[/{colors[f.severity.value]}] "
                f"[{f.detector}] {f.server_name}: {f.reason} ({f.path})"
            )
        verdict = "red]FAIL" if any(
            f.severity.value in ("critical", "high") for f in findings
        ) else "green]PASS"
        console.print(f"[{verdict}[/] — {len(findings)} finding(s)")
    return 1 if any(f.severity.value in ("critical", "high") for f in findings) else 0


def cmd_hook(args: argparse.Namespace) -> int:
    """IDE lifecycle hook entry point.

    Reads the hook event JSON on stdin and delegates to
    ``memory.observations.handle_hook``. Hooks must never block the editor,
    so every failure path is swallowed and the command always exits 0.
    """
    try:
        raw = "" if sys.stdin.isatty() else sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except (json.JSONDecodeError, OSError, ValueError):
        payload = {}
    from memory.observations import handle_hook

    out = handle_hook(args.action, _project_root(args), payload, kind=args.kind, event=args.event)
    if args.action == "inject":
        try:
            from runtime.skill_lifecycle import SkillLifecycleManager

            SkillLifecycleManager(Path(config.discover_root())).record_request()
        except Exception:  # hooks must never block the editor
            pass
    if out:
        print(out)
    return 0


def cmd_agents(args: argparse.Namespace) -> int:
    """Discover local AI agent configurations (read-only)."""
    from runtime.agent_discovery import AgentDiscovery

    discovery = AgentDiscovery(project_root=_project_root(args))
    if args.agents_subcommand == "discover":
        console.print(discovery.report())
    return 0


def cmd_drivers(args: argparse.Namespace) -> int:
    """Driver patches — show the machine profile and which patches apply.

    Adopted from ApkStart's driver system: JSON files under ``drivers/``
    declaratively adapt config to the machine fingerprint.
    """
    from runtime.drivers import active_effects, load_drivers, matches
    from runtime.machine_profile import detect

    root = _root(args)
    profile = detect()
    patches = load_drivers(root / "drivers")
    if args.json:
        print(json.dumps({
            "profile": profile.to_dict(),
            "effects": active_effects(root / "drivers", profile),
            "patches": [
                {
                    "id": d.id,
                    "enabled": d.enabled,
                    "matches": d.enabled and matches(d, profile),
                    "match": d.match,
                    "effect": d.effect,
                    "path": d.path,
                }
                for d in patches
            ],
        }, indent=2, ensure_ascii=False))
        return 0
    console.print(
        f"[cyan]profile[/cyan] {profile.platform} · "
        f"{profile.ram_gb} GB RAM · {profile.cpu_count} cores · "
        f"gpu={profile.gpu} · py{profile.python}"
    )
    if not patches:
        console.print("[dim]no driver patches under drivers/[/dim]")
        return 0
    for d in patches:
        hit = d.enabled and matches(d, profile)
        state = "[green]active[/green]" if hit else (
            "[dim]disabled[/dim]" if not d.enabled else "[dim]no match[/dim]"
        )
        console.print(f"  {state} {d.id} (prio {d.priority}) → {d.effect}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    os_root = _root(args)
    project_root = _project_root(args)

    from runtime.doctor import run_doctor

    report = run_doctor(os_root, project_root)

    # Notify-once findings store (ApkStart autodebug doctrine): a failed
    # check pings the first time it is seen, stays silent on repeats, and
    # is marked resolved when it recovers. State: state/doctor-findings.json.
    # Records on every output mode (human, --json) so monitoring loops
    # running --json still feed the store.
    from runtime.doctor_findings import FindingsDiff, diff_and_record, open_store

    try:
        _factory, _backend = open_store(os_root / "state")
        _diff = diff_and_record(_backend, report.checks)
        _factory.shutdown_all()
    except OSError:
        _diff = FindingsDiff(new=[], persisting=[], resolved=[])

    if getattr(args, "json", False):
        payload = report.to_dict()
        payload["findings"] = _diff.to_dict()
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0 if report.verdict != "blocked" else 1

    table = Table(title=f"aiZee Doctor [{report.verdict.upper()}]")
    table.add_column("Check", style="cyan")
    table.add_column("Status", style="green")
    for c in report.checks:
        status = "ok" if c.ok else ("missing" if c.severity == "required" else c.severity)
        table.add_row(c.name, status)
    console.print(table)

    if _diff.new:
        console.print(
            f"[yellow]{len(_diff.new)} new finding(s)[/yellow] — "
            + ", ".join(f.check for f in _diff.new[:8])
        )
    if _diff.resolved:
        console.print(
            f"[green]{len(_diff.resolved)} resolved[/green] — "
            + ", ".join(f.check for f in _diff.resolved[:8])
        )

    if report.next_steps:
        console.print("[cyan]Next steps:[/cyan]")
        for step in report.next_steps:
            if step["kind"] == "run":
                console.print(f"  Run: {step['command']}  [dim]# {step['reason']}[/dim]")
            else:
                console.print(f"  Guidance: {step['text']}  [dim]# {step['reason']}[/dim]")

    # Kernel needed below for degraded-defense + quarantined-state signals.
    k = None
    try:
        from runtime.kernel import Kernel
        k = Kernel(os_root, project_root)
    except Exception:
        pass

    # --- Wiring truth table (H5): file existence is not a health signal.
    # Reports which governance modules actually have production callers
    # versus which are constructed-but-dead or orphans. Informational —
    # does not affect the exit code.
    from runtime.kernel import CONSTRUCTED_ONLY_SERVICES, ORPHAN_MODULES

    wiring = Table(title="Module wiring (call-site truth)")
    wiring.add_column("Module", style="cyan")
    wiring.add_column("Wiring", style="green")
    for name in sorted(ORPHAN_MODULES):
        present = (os_root / "runtime" / f"{name}.py").exists()
        wiring.add_row(name, "orphan (no callers)" if present else "[dim]absent[/dim]")
    for name in sorted(CONSTRUCTED_ONLY_SERVICES):
        wiring.add_row(name, "lazy/on-demand (no callers)")
    console.print(wiring)

    # Degraded defenses (H3) and quarantined budget state (H4) are loud
    # operator signals — surface them here, not only in status()/logs.
    degraded = getattr(k, "disabled_defenses", []) if k is not None else []
    if degraded:
        console.print(
            f"[red]DEGRADED: {len(degraded)} defense stack(s) disabled: "
            f"{', '.join(degraded)}. Set AIZEE_SECURITY_STRICT=1 to fail closed.[/red]"
        )
    if k is not None and getattr(k.budget, "state_quarantined", False):
        console.print(
            "[red]WARNING: budget state was quarantined (unreadable/corrupt) — "
            "limits reset to defaults. Check AIOS_ENCRYPTION_KEY and "
            "state/.encryption_key (docs/audit/AUDIT_REPORT.md H4).[/red]"
        )

    # Root-source note: a dev checkout whose AIZEE_ROOT points at the
    # deployment mirror is the C2 footgun — surface it, don't hide it.
    # type(os_root) keeps the concrete Path flavour — a bare Path() here
    # crashes under tests that patch os.name (PosixPath on Windows).
    code_root = type(os_root)(__file__).resolve().parent
    if code_root != os_root.resolve():
        src = "env AIZEE_ROOT" if os.environ.get("AIZEE_ROOT") else "script dir"
        console.print(
            f"[yellow]Note: os root ({os_root}, via {src}) diverges from code "
            f"root ({code_root}) — dev/deploy boundary, see docs/audit/AUDIT_REPORT.md C2[/yellow]"
        )

    return 0 if report.verdict == "ready" else 1


def _dep_status_dict(status: Any) -> dict[str, Any]:
    return {
        "id": status.spec.id,
        "name": status.spec.name,
        "kind": status.spec.kind.value,
        "severity": status.spec.severity,
        "ok": status.ok,
        "state": status.state.value,
        "version": status.version,
        "detail": status.detail,
        "required_by": list(status.spec.required_by),
        "can_install": status.can_install,
        "fix": status.fix_cmd or status.spec.guidance,
    }


def _deps_exit_code(statuses: list[Any]) -> int:
    return 1 if any(not s.ok and s.spec.severity == "required" for s in statuses) else 0


def cmd_deps(args: argparse.Namespace) -> int:
    """Check/install external dependencies declared in deps.yaml."""
    from runtime.deps import check_all

    os_root = _root(args)
    deps_sub = getattr(args, "deps_subcommand", None)
    if deps_sub == "install":
        return _deps_install(args, os_root, check_all)
    if deps_sub == "ensure":
        return _deps_ensure(args, os_root, check_all)

    tags = {args.tag} if getattr(args, "tag", "") else None
    statuses = check_all(os_root, tags=tags)
    if getattr(args, "json", False) or getattr(args, "deps_json", False):
        print(json.dumps([_dep_status_dict(s) for s in statuses], indent=2, ensure_ascii=False))
        return _deps_exit_code(statuses)

    table = Table(title="aiZee external deps (deps.yaml)")
    table.add_column("Dep", style="cyan")
    table.add_column("Status")
    table.add_column("Version", style="dim")
    table.add_column("Needed by", style="dim")
    table.add_column("Fix", style="dim")
    for s in statuses:
        if s.ok:
            state = "[green]ok[/green]"
        elif s.spec.severity == "required":
            state = f"[red]{s.state.value}[/red]"
        else:
            state = f"[yellow]{s.state.value}[/yellow]"
        fix = "-" if s.ok else (s.fix_cmd or s.spec.guidance or "manual — see deps.yaml")
        table.add_row(s.spec.id, state, s.version or "-", ", ".join(s.spec.required_by) or "-", fix)
    console.print(table)

    failed = [s for s in statuses if not s.ok]
    if failed:
        installable = sum(1 for s in failed if s.can_install)
        console.print(
            f"[yellow]{len(failed)} dep(s) not satisfied[/yellow] — "
            f"{installable} auto-installable. Run: aizee deps install"
        )
    return _deps_exit_code(statuses)


def _deps_install(args: argparse.Namespace, os_root: Path, check_all: Any) -> int:
    from runtime.deps import install_statuses

    ids = set(args.ids or [])
    statuses = check_all(os_root, ids=ids or None)
    targets = [s for s in statuses if not s.ok]
    if not targets:
        console.print("[green]All requested deps satisfied.[/green]")
        return 0

    actionable = [s for s in targets if s.can_install]
    for s in targets:
        if not s.can_install:
            console.print(f"[yellow]{s.spec.id}[/yellow]: manual — {s.spec.guidance or s.detail}")
    if not actionable:
        return 1
    if not args.yes and not args.dry_run:
        names = ", ".join(s.spec.id for s in actionable)
        try:
            answer = console.input(f"Install {len(actionable)} dep(s): {names}? [y/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return 1
        if answer != "y":
            console.print("Cancelled.")
            return 1

    results = install_statuses(os_root, actionable, dry_run=args.dry_run)
    if getattr(args, "json", False):
        print(json.dumps([r.__dict__ for r in results], indent=2, ensure_ascii=False))
    else:
        for r in results:
            color = "green" if r.ok else "red"
            console.print(f"[{color}]{r.dep_id}[/{color}] {r.detail} [dim]{r.command}[/dim]")
    return 0 if all(r.ok for r in results) else 1


def _deps_ensure(args: argparse.Namespace, os_root: Path, check_all: Any) -> int:
    """Ensure deps are satisfied — start/install only what's down, then verify.

    On-demand convergence for agents and users: services (e.g. nim-proxy,
    llama-swap-server) boot asynchronously, so the post-install recheck polls
    until each dep verifies or the grace window ends.
    """
    import dataclasses
    import time

    from runtime.deps import _Ctx, check_dep, install_statuses, load_manifest, media_dir

    ids = set(args.ids or [])
    statuses = check_all(os_root, ids=ids or None)
    targets = [s for s in statuses if not s.ok]
    if not targets:
        console.print("[green]All requested deps already satisfied.[/green]")
        return 0
    actionable = [s for s in targets if s.can_install]
    for s in targets:
        if not s.can_install:
            console.print(f"[yellow]{s.spec.id}[/yellow]: manual — {s.spec.guidance or s.detail}")
    if not actionable:
        return 1

    results = install_statuses(os_root, actionable, dry_run=args.dry_run)
    _, meta = load_manifest(os_root)
    ctx = _Ctx(root=os_root, media=media_dir(meta))
    spec_by_id = {s.spec.id: s.spec for s in actionable}
    deadline = time.monotonic() + args.wait
    for i, r in enumerate(results):
        if r.ok or args.dry_run:
            continue
        spec = spec_by_id[r.dep_id]
        while time.monotonic() < deadline:
            if check_dep(spec, ctx).ok:
                results[i] = dataclasses.replace(r, ok=True, detail="verified after start")
                break
            time.sleep(2)
    if getattr(args, "json", False):
        print(json.dumps([r.__dict__ for r in results], indent=2, ensure_ascii=False))
    else:
        for r in results:
            color = "green" if r.ok else "red"
            console.print(f"[{color}]{r.dep_id}[/{color}] {r.detail} [dim]{r.command}[/dim]")
    return 0 if all(r.ok for r in results) else 1


def cmd_heal(args: argparse.Namespace) -> int:
    """Diagnose the install; with --apply, run safe auto-fixes (else dry-run)."""
    from runtime.heal import Healer, HealStatus, Severity

    healer = Healer(_root(args), _project_root(args))
    findings = healer.scan()
    if not args.apply:
        table = Table(title="aiZee Heal (dry-run)")
        table.add_column("ID", style="cyan")
        table.add_column("Severity")
        table.add_column("Finding")
        table.add_column("Auto-fix")
        for f in findings:
            if f.severity == Severity.INFO:
                continue
            sev = {"warn": "yellow", "error": "red"}.get(f.severity.value, "white")
            table.add_row(f.id, f"[{sev}]{f.severity.value}[/{sev}]", f.description, f.fix_hint or "-")
        console.print(table)
        actionable = [f for f in findings if f.severity != Severity.INFO]
        if actionable:
            console.print("[dim]Dry-run only — re-run with --apply to fix auto-fixable items.[/dim]")
            return 1
        console.print("[green]No findings — install is healthy.[/green]")
        return 0

    results = healer.apply(findings, assume_yes=args.yes)
    table = Table(title="aiZee Heal — applied")
    table.add_column("ID", style="cyan")
    table.add_column("Status")
    table.add_column("Detail")
    for r in results:
        color = {
            HealStatus.APPLIED: "green",
            HealStatus.SKIPPED: "dim",
            HealStatus.FAILED: "red",
            HealStatus.MANUAL: "yellow",
        }[r.status]
        table.add_row(r.finding.id, f"[{color}]{r.status.value}[/{color}]", r.detail or r.finding.fix_hint)
    console.print(table)
    return 1 if any(r.status == HealStatus.FAILED for r in results) else 0


def cmd_codemode(args: argparse.Namespace) -> int:
    """Run a sandboxed Code Mode snippet that calls MCP tools."""
    from runtime.codemode import CodeModeExecutor

    if getattr(args, "adapters", False):
        from runtime.codemode.adapters import generate

        gen = generate(_root(args), server=getattr(args, "server", "aizee") or "aizee")
        print(json.dumps(gen, indent=2, default=str))
        return 0 if gen.get("ok") or gen.get("written") else 1

    source = args.code
    if args.file:
        source = Path(args.file).read_text(encoding="utf-8")
    if not source:
        console.print("[red]Provide --code or --file[/red]")
        return 1
    executor = CodeModeExecutor(_root(args), timeout_s=args.timeout)
    result = executor.execute(source)
    print(json.dumps(result.to_dict(), indent=2, default=str))
    return 0 if result.ok else 1


def cmd_tunnel(args: argparse.Namespace) -> int:
    """Governed tunnel lifecycle: start/status/list/stop."""
    from runtime import tunnel_manager

    action = getattr(args, "tunnel_action", "list")
    if action == "start":
        result = tunnel_manager.start(
            _root(args), args.provider, args.port, ttl_s=args.ttl,
        )
    elif action == "stop":
        result = tunnel_manager.stop(_root(args), args.id)
    elif action == "status":
        result = tunnel_manager.status(_root(args), args.id)
    else:
        result = tunnel_manager.list_tunnels(_root(args))
    print(json.dumps(result, indent=2, default=str))
    return 0 if result.get("ok") else 1


def cmd_bootstrap(args: argparse.Namespace) -> int:
    """Materialize a minimal working aiZee OS root (post-`pip install aizee`)."""
    from runtime.bootstrap import bootstrap

    if args.target:
        target = Path(args.target).expanduser().resolve()
    elif args.root:
        target = Path(args.root).expanduser().resolve()
    else:
        target = config.default_os_root()
    res = bootstrap(
        target,
        source_root=_root(args),
        force=args.force,
        mcp_sync=not args.no_mcp,
        dry_run=not args.yes,
    )
    console.print_json(json.dumps(res.to_dict(), indent=2))
    if not args.yes:
        console.print("[dim]Dry-run — re-run with --yes to write.[/dim]")
    return 0 if res.ok else 1


def cmd_uninstall(args: argparse.Namespace) -> int:
    """Interactive uninstaller with selective keep/backup.

    Modes:
      aizee uninstall          -> console interactive (default)
      aizee uninstall --gui    -> tkinter GUI
      aizee uninstall --yes    -> non-interactive (defaults: delete OS, keep learned)
    """
    root = _root(args)
    if not root.exists():
        console.print(f"[red]aiZee root not found: {root}[/red]")
        return 1

    if args.gui:
        from runtime.uninstaller_gui import main as gui_main
        return gui_main([str(root)])

    from runtime.uninstaller import interactive_uninstall
    return interactive_uninstall(root, assume_yes=args.yes)


def cmd_daemon(args: argparse.Namespace) -> int:
    """Background daemon - ensures settings persist when dashboard is closed.

    Subcommands:
      aizee daemon start [--foreground]  -> start daemon (background by default)
      aizee daemon stop                  -> stop running daemon
      aizee daemon status                -> print daemon status
      aizee daemon enable-autostart      -> enable auto-start on boot
      aizee daemon disable-autostart     -> disable auto-start on boot
    """
    root = _root(args)
    from runtime.daemon import AizeeDaemon

    action = args.daemon_action
    if action == "status":
        status = AizeeDaemon.status(root)
        console.print_json(data=status)
        return 0 if status["running"] else 1
    elif action == "start":
        if args.foreground:
            console.print("[cyan]Starting daemon in foreground...[/]")
            daemon = AizeeDaemon(root, foreground=True)
            return daemon.start()
        # Background: spawn a detached process
        import subprocess
        cmd = [sys.executable, str(root / "runtime" / "daemon.py"), "--root", str(root)]
        creationflags = 0
        if sys.platform == "win32":
            creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
        proc = subprocess.Popen(cmd, cwd=str(root), creationflags=creationflags, shell=False)
        console.print(f"[green]Daemon started (PID {proc.pid})[/]")
        return 0
    elif action == "stop":
        daemon = AizeeDaemon(root)
        stopped = daemon.stop()
        if stopped:
            console.print("[green]Stop signal sent.[/]")
            return 0
        console.print("[yellow]No running daemon found.[/]")
        return 1
    elif action == "enable-autostart":
        result = AizeeDaemon.enable_autostart(root)
        console.print_json(data=result)
        return 0 if result.get("enabled") else 1
    elif action == "disable-autostart":
        result = AizeeDaemon.disable_autostart()
        console.print_json(data=result)
        return 0 if result.get("disabled") else 1
    return 1


def cmd_test(args: argparse.Namespace) -> int:
    """Run pytest with configurable speed tiers.

    Tiers:
      aizee test           -> fast (default): skip slow/mcp/dashboard/vector, no coverage
      aizee test --full    -> full: all tests + coverage
      aizee test --verbose -> verbose output
      aizee test --xdist   -> parallel (default for fast AND full tiers)
      aizee test --no-xdist-> force sequential run (either tier)
    """
    # The tree under test is the one containing this aizee_cli.py — never the
    # AIZEE_ROOT env root. With AIZEE_ROOT pointed at a deployed copy, running
    # `aizee test` from a dev checkout would otherwise execute the deployment's
    # suite (the C2 footgun, observed live). An explicit --root still wins;
    # installs without a tests/ dir (pip site-packages) fall back to the
    # discovered root.
    invoked_tree = Path(__file__).resolve().parent
    if args.root:
        test_cwd = Path(args.root)
    elif (invoked_tree / "tests").is_dir():
        test_cwd = invoked_tree
    else:
        test_cwd = _root(args)

    if args.full:
        pytest_args = [
            sys.executable, "-m", "pytest",
            "--tb=short", "-p", "no:warnings",
            # Path-form sources: dotted names make coverage resolve them via
            # importlib.find_spec, which imports runtime/__init__ during plugin
            # init and breaks PyO3 extensions (cryptography) with a
            # double-initialization error.
            "--cov=runtime/", "--cov=memory/", "--cov=aizee_mcp/",
            "--cov-report=term-missing",
            "--cov-fail-under=100",
        ]
        console.print("[cyan]Running FULL test suite (all tests + coverage)...[/]")
    else:
        # Default / --fast: skip slow tests, no coverage.
        # --ignore keeps these modules out of collection entirely; -m deselect
        # still pays their import cost during collection.
        pytest_args = [
            sys.executable, "-m", "pytest",
            "-m", "not slow and not mcp and not dashboard and not vector",
            "--ignore=tests/mcp",
            "--ignore=tests/dashboard",
            "--ignore=tests/e2e",
            "--ignore=tests/memory/test_vector.py",
            "--no-cov", "--tb=short", "-p", "no:warnings",
        ]
        console.print("[cyan]Running FAST tests (unit only, no slow/coverage)...[/]")

    if args.verbose:
        pytest_args.append("-v")

    # Both tiers parallelize by default when pytest-xdist is installed — each
    # worker is a spawned process, so this only pays off now that module
    # imports are cheap (see tech-stack/pytest-8.md rules 30/34). FULL tier
    # measured: 7,633 tests + 100% cov in ~127s at -n 12 vs ~10min sequential.
    # --no-xdist is the opt-out escape hatch for either tier.
    import importlib.util

    parallel = importlib.util.find_spec("xdist") is not None and not getattr(
        args, "no_xdist", False
    )
    if parallel:
        import os
        # Use every core except two — leave the machine just enough to breathe
        # (per user policy: full-test runs max out the box). Floor at 2.
        workers = max(2, (os.cpu_count() or 4) - 2)
        # Declarative driver patches may cap workers on constrained boxes.
        from runtime.drivers import xdist_workers_cap

        cap = xdist_workers_cap(_root(args) / "drivers")
        if cap is not None:
            workers = min(workers, cap)
        pytest_args.extend(["-n", str(workers)])

    result = subprocess.run(pytest_args, cwd=str(test_cwd))
    return result.returncode


def cmd_find(args: argparse.Namespace) -> int:
    """Natural-language discovery over skills/workflows/tech-stack."""
    from runtime.find import find

    results = find(args.query, _root(args), limit=args.limit)
    if args.json:
        print(json.dumps([r.to_dict() for r in results], indent=2, ensure_ascii=False))
        return 0
    if not results:
        console.print(f"[yellow]No matches for:[/yellow] {args.query}")
        return 1
    table = Table(title=f"Find: {args.query}")
    table.add_column("Name", style="cyan")
    table.add_column("Kind", style="magenta")
    table.add_column("Score", style="green")
    table.add_column("Matched", style="dim")
    for r in results:
        table.add_row(r.name, r.kind, f"{r.score:.2f}", ", ".join(r.matched_tokens))
    console.print(table)
    return 0


def cmd_pipeline(args: argparse.Namespace) -> int:
    """Artifact-aware pipeline status over cataloged workflows."""
    from runtime.pipeline_catalog import list_catalogs, pipeline_status

    if args.pipeline_subcommand == "list":
        for wf in list_catalogs(_root(args)):
            console.print(f"[cyan]{wf}[/cyan]")
        return 0
    status = pipeline_status(
        _root(args), _project_root(args), args.workflow, path=args.path or None
    )
    if status is None:
        console.print(
            f"[yellow]No pipeline catalog in workflow '{args.workflow}'.[/yellow]"
        )
        return 1
    if args.json:
        print(json.dumps(status.to_dict(), indent=2, ensure_ascii=False))
        return 0
    console.print(
        f"[green]{status.label}[/green] route={status.route} "
        f"current={status.current_phase or '-'} next={status.next_step or '-'}"
    )
    for phase in status.phases:
        mark = "[green]✓[/green]" if phase.done else (
            "[cyan]▶[/cyan]" if phase.current else "[dim]·[/dim]"
        )
        console.print(f"{mark} {phase.id} — {phase.label}")
        for step in phase.steps:
            icon = {"done": "[green]✓[/green]", "missing": "[red]✗[/red]"}.get(
                step.status, "[dim]?[/dim]"
            )
            req = "" if step.required else " (optional)"
            console.print(f"    {icon} {step.name}{req} — {step.detail}")
    return 0


def cmd_inventory(args: argparse.Namespace) -> int:
    """Plain-fact inventory of the install (DeepTutor manifest pattern)."""
    from runtime.inventory_note import (
        collect_inventory,
        render_inventory_note,
        render_inventory_report,
    )

    result = collect_inventory(_root(args))
    if args.json:
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
        return 0
    text = render_inventory_report(result) if args.report else render_inventory_note(result)
    console.print(text)
    return 0


def cmd_plugin(args: argparse.Namespace) -> int:
    """Enable/disable plugins in plugins.yaml under a serialized transaction."""
    from runtime.plugin_transactions import PluginStateError, set_plugin_enabled

    enabled = args.plugin_action == "enable"
    try:
        prior = set_plugin_enabled(_root(args), args.name, enabled)
    except PluginStateError as exc:
        console.print(f"[red]{exc.message}[/red]")
        return 1
    state = "enabled" if enabled else "disabled"
    suffix = " (no change)" if prior == enabled else ""
    console.print(f"[green]{args.name}:[/green] {state}{suffix}")
    return 0


def cmd_goal(args: argparse.Namespace) -> int:
    """Map a free-text objective to the best workflow + its steps."""
    from runtime.find import goal

    result = goal(args.objective, _root(args), _project_root(args))
    if args.json:
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
        return 0 if result.workflow else 1
    if not result.workflow:
        console.print(f"[yellow]No workflow matches:[/yellow] {result.objective}")
        return 1
    console.print(f"[green]Workflow:[/green] {result.workflow} (score {result.match_score:.2f})")
    if result.steps:
        console.print("[cyan]Steps:[/cyan]")
        for i, step in enumerate(result.steps, 1):
            console.print(f"  {i}. {step}")
    else:
        console.print("[dim]No step list in workflow file.[/dim]")
    return 0


def cmd_routine(args: argparse.Namespace) -> int:
    """Recurring routines: named dossiers + durable cross-session state."""
    from runtime import routines as rt

    root = _root(args)
    action = args.routine_action
    if action == "list":
        rows = rt.discover(root)
        if args.json:
            print(json.dumps([rt.status(r) for r in rows], indent=2, ensure_ascii=False))
            return 0
        if not rows:
            console.print("[yellow]No routines found.[/yellow] Create one: aizee routine new <name>")
            return 0
        table = Table(title="Routines")
        table.add_column("Name", style="cyan")
        table.add_column("Scope", style="magenta")
        table.add_column("Triggers", style="dim")
        table.add_column("Last run", style="green")
        table.add_column("Seen", style="green")
        for r in rows:
            st = rt.status(r)
            table.add_row(r.name, r.scope, ", ".join(r.triggers)[:48], st["last_run"] or "-", str(st["seen"]))
        console.print(table)
        return 0
    if action == "due":
        due_rows = rt.due_routines(root)
        if not args.all:
            due_rows = [dr for dr in due_rows if dr["due"]]
        if args.json:
            print(json.dumps(due_rows, indent=2, ensure_ascii=False))
            return 0 if due_rows else 1
        if not due_rows:
            console.print("[green]No scheduled routines due.[/green]")
            return 0
        table = Table(title="Scheduled routines")
        table.add_column("Routine", style="cyan")
        table.add_column("Schedule", style="magenta")
        table.add_column("Due", style="green")
        table.add_column("Next fire", style="dim")
        table.add_column("Last run", style="dim")
        for dr in due_rows:
            table.add_row(
                dr["routine"], dr["schedule"], "yes" if dr["due"] else "-",
                dr["next_fire"] or "-", dr.get("last_run") or "never",
            )
        console.print(table)
        return 0
    if action == "match":
        matches = rt.match_routines(args.query, rt.discover(root), limit=args.limit)
        if args.json:
            print(json.dumps([m.to_dict() for m in matches], indent=2, ensure_ascii=False))
            return 0 if matches else 1
        if not matches:
            console.print(f"[yellow]No routine matches:[/yellow] {args.query}")
            return 1
        table = Table(title=f"Routine match: {args.query}")
        table.add_column("Name", style="cyan")
        table.add_column("Scope", style="magenta")
        table.add_column("Score", style="green")
        table.add_column("Matched", style="dim")
        for m in matches:
            table.add_row(m.routine.name, m.routine.scope, f"{m.score:.0f}", ", ".join(m.matched))
        console.print(table)
        return 0
    if action == "new":
        try:
            result = rt.scaffold(
                args.name, root, scope=args.scope,
                description=args.description, triggers=args.trigger or None,
            )
        except ValueError as exc:
            console.print(f"[red]{exc}[/red]")
            return 1
        console.print(f"[green]Routine created:[/green] {result['name']} (scope={result['scope']})")
        console.print(f"  dossier: {result['dossier']}")
        console.print(f"  state:   {result['state']}")
        return 0

    routine = rt.resolve(root, args.name)
    if routine is None:
        console.print(
            f"[red]No routine matches '{args.name}'.[/red] "
            "Try: aizee routine list | aizee routine match <text>"
        )
        return 2
    if action == "show":
        console.print(f"[cyan]{routine.name}[/cyan] (scope={routine.scope})")
        console.print(f"  dossier: {routine.path}")
        console.print(f"  state:   {routine.state_path}")
        if routine.triggers:
            console.print(f"  triggers: {', '.join(routine.triggers)}")
        if args.body:
            console.print(routine.path.read_text(encoding="utf-8"))
        return 0
    if action == "status":
        st = rt.status(routine)
        if args.json:
            print(json.dumps(st, indent=2, ensure_ascii=False))
            return 0
        console.print(
            f"[cyan]{routine.name}[/cyan] last_run={st['last_run'] or 'never'} "
            f"ran_today={st['ran_today']} runs={st['runs']} seen={st['seen']}"
        )
        if st["in_progress"]:
            console.print(f"  [yellow]in_progress:[/yellow] {st['in_progress']['run_id']}")
        return 0
    if action == "begin":
        rep = rt.begin(routine, force=args.force)
        if args.json:
            rep = {k: v for k, v in rep.items() if k != "state"}
            print(json.dumps(rep, indent=2, ensure_ascii=False))
        elif rep["already_ran"]:
            msg = "Run already in progress" if rep.get("in_progress") else "Already ran today"
            console.print(f"[yellow]{msg}:[/yellow] {rep['run_id']} — use --force to restart")
        else:
            console.print(f"[green]Run started:[/green] {rep['run_id']}")
        return 1 if rep["already_ran"] and not args.force else 0
    if action == "done":
        if not args.summary.strip():
            console.print("[red]done requires --summary[/red]")
            return 1
        rep = rt.complete(routine, summary=args.summary, artifact=args.artifact, notes=args.notes or None)
        console.print(f"[green]Run closed:[/green] {rep['run_id']} (total runs={rep['runs']})")
        return 0
    if action == "seen":
        if args.check:
            result = rt.seen_check(routine, args.ids)
            for i, known in result.items():
                console.print(f"{'[dim]seen[/dim]' if known else '[green]new[/green]'}  {i}")
            return 0 if all(result.values()) else 1
        rep = rt.seen_add(routine, args.ids)
        console.print(f"[green]Seen updated:[/green] +{rep['added']} new (total={rep['total']})")
        return 0
    return 1


def cmd_config(args: argparse.Namespace) -> int:
    """Settings: masked show + apply with --check dry-run."""
    from runtime.config_ops import apply_config, show_config
    from runtime.settings import get_settings_manager

    mgr = get_settings_manager(_root(args))
    if args.config_action == "show":
        data = show_config(mgr, args.section or None)
        print(json.dumps(data, indent=2, ensure_ascii=False, default=str))
        return 0
    if args.config_action == "apply":
        if not args.file:
            console.print("[red]config apply requires a file path[/red]")
            return 1
        result = apply_config(mgr, Path(args.file), check=args.check)
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
        if not result["ok"]:
            return 1
        if args.check:
            console.print("[cyan]Dry-run: no changes written.[/cyan]")
        else:
            console.print(f"[green]Applied sections:[/green] {', '.join(result.get('applied', []))}")
        return 0
    return 1


def cmd_models(args: argparse.Namespace) -> int:
    """List the model routing catalog with tiers and costs."""
    from runtime.model_router import _MODELS

    if getattr(args, "catalog", False):
        from runtime.models_catalog import catalog_summary, find_model, load_catalog

        entries = load_catalog(_root(args))
        if getattr(args, "query", None):
            entries = find_model(entries, args.query)
        if args.json:
            print(json.dumps(
                {"summary": catalog_summary(entries),
                 "models": [e.to_dict() for e in entries]},
                indent=2, ensure_ascii=False))
            return 0
        table = Table(title=f"models.dev catalog ({len(entries)} models)")
        table.add_column("Model", style="cyan")
        table.add_column("Provider", style="green")
        table.add_column("Ctx", justify="right")
        table.add_column("$/1M in", justify="right")
        table.add_column("$/1M out", justify="right")
        table.add_column("Tools")
        table.add_column("Reasoning")
        for e in entries[:200]:
            table.add_row(
                e.model_id, e.provider,
                str(e.context or "-"),
                f"{e.input_cost:.3f}" if e.input_cost is not None else "-",
                f"{e.output_cost:.3f}" if e.output_cost is not None else "-",
                "yes" if e.tools else "-",
                "yes" if e.reasoning else "-",
            )
        console.print(table)
        return 0

    if args.json:
        print(json.dumps([m.to_dict() for m in _MODELS], indent=2, ensure_ascii=False))
        return 0
    table = Table(title="Model Catalog")
    table.add_column("Model", style="cyan")
    table.add_column("Provider", style="green")
    table.add_column("Tier", style="magenta")
    table.add_column("$/1M in", justify="right")
    table.add_column("$/1M out", justify="right")
    table.add_column("Ctx", justify="right")
    for m in _MODELS:
        table.add_row(
            m.name, m.provider, m.tier.value,
            f"{m.cost_per_1m_input:.3f}", f"{m.cost_per_1m_output:.3f}",
            str(m.max_context),
        )
    console.print(table)
    return 0


def cmd_gateway(args: argparse.Namespace) -> int:
    """Governed LLM proxy: failover chain + kernel enforcement on the path."""
    if args.gateway_action == "init":
        target = Path(args.file) if args.file else _root(args) / "gateway.yaml"
        if target.exists() and not args.force:
            console.print(f"[yellow]{target} exists — use --force to overwrite[/yellow]")
            return 1
        target.write_text(
            "# aiZee governed gateway — provider failover chain\n"
            "verify: final  # off | final | checkpoints | strict\n"
            "providers:\n"
            "  - name: anthropic\n"
            "    kind: anthropic\n"
            "    base_url: https://api.anthropic.com\n"
            "    api_key_env: ANTHROPIC_API_KEY\n"
            "  - name: openai\n"
            "    kind: openai\n"
            "    base_url: https://api.openai.com\n"
            "    api_key_env: OPENAI_API_KEY\n"
            "  # - name: cheap-flash  # tier routing: flash/extraction requests land here first\n"
            "  #   kind: openai\n"
            "  #   base_url: https://api.groq.com/openai\n"
            "  #   api_key_env: GROQ_API_KEY\n"
            "  #   tiers: [flash, extraction]\n",
            encoding="utf-8",
        )
        console.print(f"[green]Wrote gateway config:[/green] {target}")
        return 0
    if args.gateway_action == "serve":
        from runtime.gateway_proxy import serve

        config_path = Path(args.file) if args.file else _root(args) / "gateway.yaml"
        if not config_path.exists():
            console.print(f"[red]No gateway config at {config_path} — run 'aizee gateway init'[/red]")
            return 1
        return serve(config_path, args.port, _kernel(args))
    if args.gateway_action == "race":
        # Evaluation-only benchmark: races the tier's providers in parallel
        # and reports latency/error taxonomy. Never a serving path — racing
        # multiplies cost per prompt by the number of providers engaged.
        from runtime.gateway_proxy import GatewayConfig
        from runtime.gateway_race import RaceConfig, race

        config_path = Path(args.file) if args.file else _root(args) / "gateway.yaml"
        if not config_path.exists():
            console.print(f"[red]No gateway config at {config_path} — run 'aizee gateway init'[/red]")
            return 1
        if not args.prompt:
            console.print("[red]race needs --prompt 'text'[/red]")
            return 1
        payload = json.dumps({
            "model": args.model or "race-eval",
            "messages": [{"role": "user", "content": args.prompt}],
        }).encode("utf-8")
        cfg = GatewayConfig.load(config_path)
        rc = RaceConfig(min_results=max(1, args.min_results))
        console.print(
            f"[yellow]racing {len(cfg.providers_for(args.tier))} providers "
            f"(evaluation only — cost multiplies per provider)[/yellow]"
        )
        report = race(cfg, "/v1/chat/completions", payload, tier=args.tier, race_config=rc)
        for r in sorted(report.results, key=lambda x: x.latency_ms):
            mark = "ok" if r.ok else (r.error_class.value if r.error_class else "?")
            console.print(
                f"  {r.provider:<24} {r.status!s:<5} {r.latency_ms:>8.0f} ms  "
                f"{mark}  attempts={r.attempts}"
            )
        console.print(
            f"[bold]winner:[/bold] {report.winner or '-'}  "
            f"duration={report.duration_ms:.0f} ms  successes={len(report.successes)}"
        )
        if report.diagnosis:
            console.print(f"[red]{report.diagnosis}[/red]")
        return 0 if report.successes else 1
    return 1


def cmd_work(args: argparse.Namespace) -> int:
    """Poll GitHub for assigned/labelled work via the gh CLI (read-only)."""
    import shutil as _shutil
    import subprocess as _sp

    if not _shutil.which("gh"):
        console.print("[red]gh CLI not found — install https://cli.github.com[/red]")
        return 1
    repo = args.repo or ""
    base = ["gh", "issue", "list", "--state", "open", "--json",
            "number,title,labels,assignees,createdAt", "--limit", str(args.limit)]
    if repo:
        base += ["--repo", repo]
    proc = _sp.run(base, capture_output=True, text=True)
    if proc.returncode != 0:
        console.print(f"[red]gh failed:[/red] {proc.stderr.strip()}")
        return 1
    issues = json.loads(proc.stdout or "[]")
    unassigned = [i for i in issues if not i.get("assignees")]
    help_wanted = [i for i in unassigned
                   if any(lb.get("name", "").lower() in ("help wanted", "good first issue")
                          for lb in i.get("labels", []))]
    ranked = help_wanted or unassigned or issues
    if args.json:
        print(json.dumps(ranked, indent=2, ensure_ascii=False))
        return 0
    if not ranked:
        console.print("[yellow]No open issues found.[/yellow]")
        return 0
    table = Table(title="Work poll (GitHub issues)")
    table.add_column("#", style="cyan", justify="right")
    table.add_column("Title", style="green")
    table.add_column("Labels", style="magenta")
    for i in ranked:
        labels = ", ".join(lb.get("name", "") for lb in i.get("labels", []))
        table.add_row(str(i.get("number", "?")), str(i.get("title", "")), labels)
    console.print(table)
    return 0


def cmd_hooks(args: argparse.Namespace) -> int:
    """Agent-harness hooks: install/status/fire."""
    from runtime import hooks as hook_mod

    root = _root(args)
    if args.hooks_action == "install":
        result = hook_mod.install(root, harness=args.harness)
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0 if result["ok"] else 1
        if not result["ok"]:
            console.print(f"[red]{result['error']}[/red]")
            return 1
        for path in result["written"]:
            console.print(f"[green]wrote[/green] {path}")
        return 0
    if args.hooks_action == "status":
        result = hook_mod.status(root)
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            wired = ", ".join(result["wired"]) or "none"
            console.print(f"Wired: {wired}  (supported: {', '.join(result['supported'])})")
        return 0
    if args.hooks_action == "fire":
        stdin_text = sys.stdin.read() if not sys.stdin.isatty() else ""
        return hook_mod.fire(args.event, root, stdin_text=stdin_text)
    return 1


def cmd_abstract(args: argparse.Namespace) -> int:
    """Generate L0 .abstract.md files (tiered context loading)."""
    from runtime.abstracts import generate_all

    result = generate_all(_root(args), force=args.force)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    console.print(
        f"[green]{result['written']}[/green] abstracts written "
        f"({result['scanned']} files scanned)"
    )
    return 0


def cmd_session(args: argparse.Namespace) -> int:
    """Governed API session from a captured request (mimic adoption)."""
    from runtime.api_session import GovernedApiSession

    kernel = _kernel(args) if args.gated else None
    try:
        if args.session_action == "from-curl":
            # Positional arg is a file path OR inline curl text (detected by
            # the "curl" prefix) — passing a command directly is common.
            if args.file and args.file.strip().lower().startswith("curl"):
                text = args.file
            elif args.file:
                text = Path(args.file).read_text(encoding="utf-8")
            else:
                text = sys.stdin.read()
            session = GovernedApiSession.from_curl(text, kernel=kernel)
        else:
            session = GovernedApiSession.from_har(Path(args.file), host=args.host or None, kernel=kernel)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        console.print(f"[red]{exc}[/red]")
        return 1
    info = {
        "base_url": session.base_url,
        "bundle_headers": sorted(session.headers),
        "dropped_noise": "headers not in auth-bundle rules are discarded",
    }
    print(json.dumps(info, indent=2, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aizee", description="aiZee CLI")
    parser.add_argument("--version", action="version", version=f"aiZee v{config.VERSION}")
    parser.add_argument("--root", type=Path, default=None, help="aiZee root (default: AIZEE_ROOT or install dir)")
    parser.add_argument("--project", type=Path, default=None, help="Active project root (default: AGENT_PROJECT_ROOT, CWD/.ai, or OS root)")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("status", help="Show system status")
    sub.add_parser("sync", help="Sync agent configs")
    sub.add_parser("graphify", help="Update graphify graph")
    sub.add_parser("version", help="Show version")
    p_doctor = sub.add_parser("doctor", help="Check environment health")
    p_drivers = sub.add_parser("drivers", help="Driver patches: machine profile + matching config effects")
    p_drivers.add_argument("--json", action="store_true", help="Machine-readable output")
    p_doctor.add_argument("--json", action="store_true", help="Machine-readable report (verdict + next_steps)")

    p_check = sub.add_parser("check", help="Check policy for action")
    p_check.add_argument("action")
    p_check.add_argument("--args", default="", help="JSON action args")
    p_check.add_argument("--approve", action="store_true", help="Approve ask decisions")

    p_run = sub.add_parser("run", help="Run workflow")
    p_run.add_argument("workflow")
    p_run.add_argument("--context", default="", help="JSON workflow context")

    p_query = sub.add_parser("query", help="Hybrid search across memory")
    p_query.add_argument("query")
    p_query.add_argument("--kind", default=None)
    p_query.add_argument("--limit", type=int, default=10)
    p_query.add_argument("--explain", action="store_true")

    p_mem = sub.add_parser("memory", help="Memory commands")
    p_mem.add_argument("subcommand", choices=["search", "vector", "add", "ingest", "compact", "banks", "reflect", "handoff", "handoffs", "instinct-add", "instinct-reinforce", "instincts", "snapshot"])
    p_mem.add_argument("--query", default="")
    p_mem.add_argument("--bank", default=None, help="Memory bank namespace (default: all/global)")
    p_mem.add_argument("--apply", action="store_true", help="compact: apply (default is dry-run)")
    p_mem.add_argument("--max-lines", type=int, default=500, help="compact: target line budget (default 500)")
    p_mem.add_argument("--kind", default=None)
    p_mem.add_argument("--content", default="")
    p_mem.add_argument("--source", default="")
    p_mem.add_argument("--limit", type=int, default=10)
    p_mem.add_argument("--watch", action="store_true", help="Auto re-ingest on tech-stack/rules/workflows changes")
    p_mem.add_argument("--scope", default="project", choices=["project", "user"], help="Vault scope (project=repo brain/, user=~/.aizee)")
    p_mem.add_argument("--from-harness", default="devin", dest="from_harness", help="handoff: source harness")
    p_mem.add_argument("--to-harness", default="", dest="to_harness", help="handoff: target harness (required)")
    p_mem.add_argument("--title", default="", help="handoff: title")
    p_mem.add_argument("--body", default="", help="handoff: inline markdown body")
    p_mem.add_argument("--body-file", default="", dest="body_file", help="handoff: read body from file")
    p_mem.add_argument("--trigger", default="", help="instinct: trigger condition")
    p_mem.add_argument("--action", default="", help="instinct: action to take")
    p_mem.add_argument("--instinct-id", default="", dest="instinct_id", help="instinct: id to reinforce")
    p_mem.add_argument("--min-confidence", type=float, default=0.0, dest="min_confidence", help="instincts: min confidence filter")
    p_mem.add_argument("--out", default="", help="snapshot: output dir (default <root>/state/snapshots/latest)")

    p_routine = sub.add_parser("routine", help="Recurring routines: named dossiers + durable cross-session state")
    sp_routine = p_routine.add_subparsers(dest="routine_action", required=True)
    p_r_list = sp_routine.add_parser("list", help="List all routines (all scopes)")
    p_r_list.add_argument("--json", action="store_true")
    p_r_match = sp_routine.add_parser("match", help="Match a free-text message to candidate routines")
    p_r_match.add_argument("query")
    p_r_match.add_argument("--limit", type=int, default=5)
    p_r_match.add_argument("--json", action="store_true")
    p_r_show = sp_routine.add_parser("show", help="Show a routine's dossier path + metadata")
    p_r_show.add_argument("name")
    p_r_show.add_argument("--body", action="store_true", help="Print the full dossier markdown")
    p_r_new = sp_routine.add_parser("new", help="Scaffold a new routine dossier + state")
    p_r_new.add_argument("name")
    p_r_new.add_argument("--scope", default="user", choices=["user", "project", "shipped"], help="user=~/.aizee, project=refs/, shipped=routines/")
    p_r_new.add_argument("--description", default="")
    p_r_new.add_argument("--trigger", action="append", default=[], help="Trigger phrase (repeatable)")
    p_r_status = sp_routine.add_parser("status", help="Run state summary")
    p_r_status.add_argument("name")
    p_r_status.add_argument("--json", action="store_true")
    p_r_begin = sp_routine.add_parser("begin", help="Claim today's run (idempotent; --force to re-run)")
    p_r_begin.add_argument("name")
    p_r_begin.add_argument("--force", action="store_true")
    p_r_begin.add_argument("--json", action="store_true")
    p_r_done = sp_routine.add_parser("done", help="Close the run: record summary + artifact")
    p_r_done.add_argument("name")
    p_r_done.add_argument("--summary", required=True)
    p_r_done.add_argument("--artifact", default="", help="Path to the run artifact (dated report)")
    p_r_done.add_argument("--notes", default="", help="Replace the free-text notes field")
    p_r_seen = sp_routine.add_parser("seen", help="Dedup store: record/check item ids")
    p_r_seen.add_argument("name")
    p_r_seen.add_argument("ids", nargs="*", help="Item ids to record (or check with --check)")
    p_r_seen.add_argument("--check", action="store_true", help="Check instead of record")
    p_r_due = sp_routine.add_parser("due", help="List scheduled routines past their fire time (every:/cron:/at:)")
    p_r_due.add_argument("--all", action="store_true", help="Include not-yet-due scheduled routines")
    p_r_due.add_argument("--json", action="store_true")

    p_policy = sub.add_parser("policy", help="Policy commands")
    p_policy.add_argument("subcommand", choices=["test", "lint"])
    p_policy.add_argument("action", nargs="?", default="", help="Action type (for 'test')")
    p_policy.add_argument("--args", default="", help="JSON action args")
    p_policy.add_argument("--path", default="", help="Policy file or directory (for 'lint')")

    p_budget = sub.add_parser("budget", help="Budget commands")
    p_budget.add_argument("subcommand", choices=["list", "usage", "set", "quote", "approve", "charge", "report"])
    p_budget.add_argument("--scope", default="global")
    p_budget.add_argument("--max-tokens", type=int, default=None)
    p_budget.add_argument("--max-cost", type=float, default=None)
    p_budget.add_argument("--period", default="session", choices=["session", "hourly", "daily", "weekly", "monthly"])
    p_budget.add_argument("--on-exceed", default="block", choices=["warn", "fallback", "block"])
    p_budget.add_argument("--provider", default="", help="Spend-ledger billing provider")
    p_budget.add_argument("--account", default="", help="Spend-ledger billing account/workspace")
    p_budget.add_argument("--estimate", type=float, default=None, help="Quoted cost for `budget quote`")
    p_budget.add_argument("--actual", type=float, default=None, help="Actual cost for `budget charge`")
    p_budget.add_argument("--key", default="", help="Spend quote key (dedupe/single-use)")

    p_project = sub.add_parser("project", help="Project commands")
    p_project.add_argument("subcommand", choices=["init"])
    p_project.add_argument("--path", default=".")

    p_saga = sub.add_parser("saga", help="Run a saga with compensations")
    p_saga.add_argument("saga_id")
    p_saga.add_argument("--steps", default="", help='JSON saga steps, e.g. [{"action":"Read","args":{}},{"action":"Bash","args":{"command":"x"},"compensation":{"action":"Bash","args":{"command":"undo x"}}}]')
    p_saga.add_argument("--context", default="", help="JSON saga context")

    p_telemetry = sub.add_parser("telemetry", help="Telemetry and observability")
    p_telemetry.add_argument("subcommand", choices=["summary", "events", "system", "context", "context-purge"])
    p_telemetry.add_argument("--type", default=None, help="Filter events by type")
    p_telemetry.add_argument("--limit", type=int, default=20)
    p_telemetry.add_argument("--days", type=int, default=30, help="Aggregation/retention window in days")
    p_telemetry.add_argument("--top", type=int, default=20, help="Max provider/model groups in context summary")

    p_stack = sub.add_parser("stack", help="Tech-stack detection")
    p_stack.add_argument("subcommand", choices=["detect", "show"])

    # --- design ---
    p_design = sub.add_parser("design", help="Design intelligence (corpus search, system gen, slop/DESIGN.md lint)")
    sp_design = p_design.add_subparsers(dest="design_subcommand", required=True)
    p_d_search = sp_design.add_parser("search", help="Search the design corpus")
    p_d_search.add_argument("query")
    p_d_search.add_argument("--domain", default="", help="Domain (style|product|color|typography|google-fonts|icons|ux|landing|chart|gsap|react|app|reasoning); empty=auto")
    p_d_search.add_argument("--stack", default="", help="Stack guideline file (react|nextjs|flutter|laravel|...)")
    p_d_search.add_argument("--limit", type=int, default=3)
    p_d_system = sp_design.add_parser("system", help="Generate a design system for a product query")
    p_d_system.add_argument("query")
    p_d_system.add_argument("--project", default="", help="Project name for the MASTER.md heading")
    p_d_system.add_argument("--variance", type=int, default=5, help="Uniqueness dial 1-10")
    p_d_system.add_argument("--motion", type=int, default=5, help="Motion intensity dial 1-10")
    p_d_system.add_argument("--density", type=int, default=5, help="Spacing density dial 1-10")
    p_d_system.add_argument("--out", default="", help="Write markdown to this path")
    p_d_system.add_argument("--json", action="store_true")
    p_d_slop = sp_design.add_parser("slop", help="Lint an HTML file for AI slop (use - for stdin)")
    p_d_slop.add_argument("file")
    p_d_slop.add_argument("--json", action="store_true")
    p_d_lint = sp_design.add_parser("lint", help="Validate DESIGN.md files (structured spec)")
    p_d_lint.add_argument("brand", nargs="?", default="")
    p_d_lint.add_argument("--all", action="store_true", help="Lint all installed brands")
    p_d_brands = sp_design.add_parser("brands", help="List design-library brands")
    p_d_brands.add_argument("--installed", action="store_true", help="Only on-disk brands")
    p_d_brands.add_argument("--catalog", action="store_true", help="Only advertised-not-installed")
    sp_design.add_parser("domains", help="List searchable design domains")
    sp_design.add_parser("stacks", help="List available stack guideline files")

    p_task = sub.add_parser("task", help="Task contract: decompose/verify/review enforced work plans")
    sp_task = p_task.add_subparsers(dest="task_action", required=True)

    p_task_classify = sp_task.add_parser("classify", help="Classify a prompt (trivial/standard/complex)")
    p_task_classify.add_argument("--prompt", required=True, help="The work prompt to classify")
    p_task_classify.add_argument("--level", default="", choices=["trivial", "standard", "complex"], help="Record this level (agent's call)")
    p_task_classify.add_argument("--reason", default="", help="Justification for the recorded level")

    p_task_decompose = sp_task.add_parser("decompose", help="Create the active plan from a task list")
    p_task_decompose.add_argument("--title", required=True, help="Plan title")
    p_task_decompose.add_argument("--prompt", default="", help="Original work prompt")
    p_task_decompose.add_argument("--classification", required=True, choices=["trivial", "standard", "complex"])
    p_task_decompose.add_argument("--reason", required=True, help="Classification justification")
    p_task_decompose.add_argument("--tasks", required=True, help="Task list JSON, @file, or - for stdin")

    p_task_status = sp_task.add_parser("status", help="Show active plan status")
    p_task_status.add_argument("--json", action="store_true", help="Machine-readable output")

    p_task_start = sp_task.add_parser("start", help="Start a pending task (deps must be done)")
    p_task_start.add_argument("task_id", help="Task id")

    p_task_verify = sp_task.add_parser("verify", help="Record verification evidence for the active task")
    p_task_verify.add_argument("task_id", help="Task id")
    p_task_verify.add_argument("--evidence", default="", help="Test output, diff summary, or proof text")
    p_task_verify.add_argument("--run", action="store_true", help="Execute the task's verify_cmd (must exit 0)")

    p_task_complete = sp_task.add_parser("complete", help="Mark a verified task done")
    p_task_complete.add_argument("task_id", help="Task id")
    p_task_complete.add_argument("--note", default="", help="Review note")

    p_task_block = sp_task.add_parser("block", help="Mark a task blocked with a reason")
    p_task_block.add_argument("task_id", help="Task id")
    p_task_block.add_argument("--reason", required=True, help="Blocker reason")

    p_task_amend = sp_task.add_parser("amend", help="Logged plan amendment (add/update/remove tasks)")
    p_task_amend.add_argument("--ops", required=True, help="Amend ops JSON, @file, or - for stdin")
    p_task_amend.add_argument("--reason", required=True, help="Amendment reason — no silent drift")

    p_task_finish = sp_task.add_parser("finish", help="Close plan and emit final-review report")
    p_task_finish.add_argument("--note", default="", help="Final review note")
    p_task_finish.add_argument(
        "--not-checked",
        action="append",
        default=[],
        help="What was not verified — repeat per gap, or once with 'nothing'",
    )

    p_task_abandon = sp_task.add_parser("abandon", help="Abandon the active plan")
    p_task_abandon.add_argument("--reason", required=True, help="Abandon reason")

    p_task_scope = sp_task.add_parser("scope", help="Check a path against the active task's declared scope")
    p_task_scope.add_argument("path", help="Relative path to check")

    sp_task.add_parser("overcheck", help="Advisory over-engineering audit of the active plan")

    p_task_curr = sp_task.add_parser("curriculum", help="Synthesize a staged curriculum from tech-stack refs")
    p_task_curr.add_argument("--stack", required=True, help="Comma-separated stack names (e.g. laravel-11,react-19)")
    p_task_curr.add_argument("--plan", action="store_true", help="Emit a task-contract --tasks JSON fragment")


    p_proof = sub.add_parser("proof", help="Proof receipts: before/after evidence for fixes and features")
    sp_proof = p_proof.add_subparsers(dest="proof_action", required=True)

    p_proof_start = sp_proof.add_parser("start", help="Open a proof for one fix or feature")
    p_proof_start.add_argument("kind", choices=["fix", "feature"])
    p_proof_start.add_argument("ask", help="What the owner asked, in their words")

    p_proof_try = sp_proof.add_parser("try", help="Record one try — a command the tool runs, or a screenshot")
    p_proof_try.add_argument("what", help="What you tried, in words the owner would use")
    p_proof_try.add_argument("--run", default="", help="Command to run as the owner would")
    p_proof_try.add_argument("--shot", default="", help="PNG screenshot path")
    p_proof_try.add_argument("--expect", default="", help="Text the output has to hold")
    p_proof_try.add_argument("--before", action="store_true", help="Record on the old (broken) side")
    p_proof_try.add_argument("--check", action="store_true", help="Project's own check — never counts as using it")
    p_proof_try.add_argument("--wired", action="store_true", help="End-to-end through the real runtime surface — compiling is not wired")
    p_proof_try.add_argument("--cwd", default=".", help="Working directory inside the project")
    p_proof_try.add_argument("--timeout", type=int, default=600, help="Seconds before the process tree is stopped")
    p_proof_try.add_argument("--inconclusive", default="", help="Declare the run verdictless, with the reason — neither pass nor fail evidence")
    p_proof_try.add_argument("--id", default="", help="Proof id (needed when more than one is open)")

    p_proof_again = sp_proof.add_parser("again", help="Re-run every command on the code as it is now")
    p_proof_again.add_argument("--id", default="", help="Proof id")

    p_proof_finish = sp_proof.add_parser("finish", help="Close the proof and write the receipt")
    p_proof_finish.add_argument("--id", default="", help="Proof id")
    p_proof_finish.add_argument("--not-checked", action="append", default=[], help="What was not verified — repeat per gap, or once with 'nothing'")
    p_proof_finish.add_argument("--review", default="", help="What a second looker found (features)")
    p_proof_finish.add_argument("--reviewed-by", default="", help="Who took the second look")
    p_proof_finish.add_argument("--no-review", default="", help="Why no second look could happen")
    p_proof_finish.add_argument("--failure-path", default="", help="What failure mode was verified and how")
    p_proof_finish.add_argument("--no-failure-path", default="", help="Why no failure mode applies")
    p_proof_finish.add_argument("--no-wire", default="", help="Why no end-to-end wire-through applies")

    p_proof_drop = sp_proof.add_parser("drop", help="Drop a proof with a reason")
    p_proof_drop.add_argument("--why", required=True, help="Why the proof is dropped")
    p_proof_drop.add_argument("--id", default="", help="Proof id")

    sp_proof.add_parser("list", help="List proofs in this project")

    p_proof_receipt = sp_proof.add_parser("receipt", help="Print the receipt markdown")
    p_proof_receipt.add_argument("--id", default="", help="Proof id")

    p_verify = sub.add_parser("verify", help="Verification ledger: properties that prove themselves by failing")
    sp_verify = p_verify.add_subparsers(dest="verify_action", required=True)

    p_verify_add = sp_verify.add_parser("add", help="Add one property row")
    p_verify_add.add_argument("id", help="lowercase-words-with-hyphens")
    p_verify_add.add_argument("kind", choices=["state", "transition", "precondition", "postcondition", "invariant", "liveness"])
    p_verify_add.add_argument("property", help="One plain sentence: what always holds")
    p_verify_add.add_argument("--covers", required=True, help="Files/folders the property is about, comma-separated")
    p_verify_add.add_argument("--command", dest="check_cmd", required=True, help="Runs from project root, exits 0 when the property holds")
    p_verify_add.add_argument("--level", required=True, choices=["exhaustive", "bounded", "sampled"])

    p_verify_run = sp_verify.add_parser("run", help="Run one property's check and record the outcome")
    p_verify_run.add_argument("id")
    p_verify_run.add_argument("--timeout", type=int, default=600)

    p_verify_sync = sp_verify.add_parser("sync", help="Move the sync forward — proof someone read the change")
    p_verify_sync.add_argument("id")
    p_verify_sync.add_argument("--note", required=True, help="What you read and why the property still describes the code")

    p_verify_amend = sp_verify.add_parser("amend", help="Amend a property — with evidence of why")
    p_verify_amend.add_argument("id")
    p_verify_amend.add_argument("--property", default="")
    p_verify_amend.add_argument("--covers", default="")
    p_verify_amend.add_argument("--command", dest="check_cmd", default="")
    p_verify_amend.add_argument("--level", default="", choices=["", "exhaustive", "bounded", "sampled"])
    p_verify_amend.add_argument("--evidence", required=True, help="Why the promise changed on purpose")

    p_verify_retire = sp_verify.add_parser("retire", help="Retire a property — with a reason")
    p_verify_retire.add_argument("id")
    p_verify_retire.add_argument("--why", required=True)

    p_verify_waive = sp_verify.add_parser("waive", help="Record why no property can be written for paths")
    p_verify_waive.add_argument("paths", nargs="+")
    p_verify_waive.add_argument("--why", required=True)

    p_verify_mutate = sp_verify.add_parser("mutate", help="Plant defects, count what the check catches, keep the red run")
    p_verify_mutate.add_argument("id")
    p_verify_mutate.add_argument("--max", type=int, default=300, help="Most defects to plant")
    p_verify_mutate.add_argument("--seed", type=int, default=1, help="Sampling seed — same seed, same defects")
    p_verify_mutate.add_argument("--timeout", type=int, default=600)
    p_verify_mutate.add_argument("--min", type=float, default=None, help="Exit 1 when the score without timeouts is under this percent")

    sp_verify.add_parser("audit", help="Every row with its honest state")
    sp_verify.add_parser("gaps", help="Code files no property or waiver covers")

    p_verify_gate = sp_verify.add_parser("gate", help="What the ledger says when a finish is claimed — exit 1 blocks it")
    p_verify_gate.add_argument("--required", default="any", choices=["any", "properties", "off"],
                               help="properties: rows must exist and hold; any: rows or waivers; off: only audit what is there")

    p_review = sub.add_parser("review", help="Independent judge rounds with lenses, triage, convergence")
    sp_review = p_review.add_subparsers(dest="review_action", required=True)
    for name, helptext in (("status", "Where the review stands"), ("start", "Start the next round"), ("triage", "Check triage and close the round")):
        review_sub = sp_review.add_parser(name, help=helptext)
        review_sub.add_argument("--rounds", type=int, default=2, help="Planned rounds (<=2: every round judges everything)")

    p_handoff = sub.add_parser("handoff", help="Context-reset handoff: clean-tree validated notes between sessions")
    sp_handoff = p_handoff.add_subparsers(dest="handoff_action", required=True)
    p_ho_req = sp_handoff.add_parser("request", help="Ask for a handoff at the next boundary")
    p_ho_req.add_argument("--note", default="")
    p_ho_check = sp_handoff.add_parser("check", help="Record a boundary reading — exit 1 means HANDOFF")
    p_ho_check.add_argument("--used", type=int, default=None, help="Tokens this thread has used")
    p_ho_check.add_argument("--window", type=int, default=None, help="Context window size")
    p_ho_check.add_argument("--at", type=int, default=None, dest="at", help="Token limit that triggers handoff")
    p_ho_check.add_argument("--after", type=int, default=None, help="Boundary count that triggers handoff")
    p_ho_check.add_argument("--unattended", action="store_true", help="Log thresholds without acting — nobody would open the fresh session")
    sp_handoff.add_parser("cancel", help="Cancel a pending handoff request")
    sp_handoff.add_parser("done", help="Write the pending handoff — gated on note, clean tree, boundary at HEAD")
    sp_handoff.add_parser("resume", help="A fresh session picks up the note")

    p_visual = sub.add_parser("visual", help="Web visual verification: viewport matrix + in-page checks")
    p_visual.add_argument("url", help="The page to verify")
    p_visual.add_argument("--matrix", default="standard", choices=["standard", "phone", "tablet", "desktop", "all"])
    p_visual.add_argument("--viewports", default="", help="Comma-separated viewport names, overrides --matrix")
    p_visual.add_argument("--shots", default="", help="Directory for the screenshots")

    p_blind = sub.add_parser("blindeval", help="Blinded bake-off protocol: sealed keys, order flips, leak scans")
    sp_blind = p_blind.add_subparsers(dest="blind_action", required=True)

    def blind_parser(name: str) -> argparse.ArgumentParser:
        parser = sp_blind.add_parser(name)
        parser.add_argument("--dir", default=".task/blindeval", help="Bake-off directory")
        return parser

    p_blind_init = blind_parser("init")
    p_blind_init.add_argument("--arms", nargs=2, default=["skill-off", "skill-on"], help="The two arm names")
    p_blind_init.add_argument("--briefs", nargs="+", required=True, help="Brief ids")
    p_blind_init.add_argument("--seed", type=int, default=1)
    p_blind_init.add_argument("--protocol", default="", help="Protocol file — frozen before the draw")
    blind_parser("build")
    blind_parser("seal")
    p_blind_verdict = blind_parser("verdict")
    p_blind_verdict.add_argument("--brief", required=True)
    p_blind_verdict.add_argument("--order", default="o1", choices=["o1", "o2"])
    p_blind_verdict.add_argument("--winner", required=True, choices=["A", "B", "tie"])
    p_blind_verdict.add_argument("--why", required=True)
    p_blind_verdict.add_argument("--sealed", required=True, help="The key seal the verdict quotes")
    blind_parser("tally")


    sp_task.add_parser("context", help="Print the hook-injected contract block")

    p_slop = sub.add_parser("slop", help="AI-slop scan: comment/prose slop, defensive coding, vague tests")
    sp_slop = p_slop.add_subparsers(dest="slop_action", required=True)
    p_slop_scan = sp_slop.add_parser("scan", help="Scan a file or tree for AI slop")
    p_slop_scan.add_argument("path", nargs="?", default="", help="File or directory (default: project root)")

    p_guard = sub.add_parser("guard", help="Banned-pattern enforcement: shell=True, blanket ignores, weak hashes")
    sp_guard = p_guard.add_subparsers(dest="guard_action", required=True)
    p_guard_scan = sp_guard.add_parser("scan", help="Scan a file or tree for banned patterns")
    p_guard_scan.add_argument("path", nargs="?", default="", help="File or directory (default: project root)")

    p_steer = sub.add_parser("steer", help="Operator steering inbox: mid-run guidance without killing the run")
    sp_steer = p_steer.add_subparsers(dest="steer_action", required=True)
    p_steer_post = sp_steer.add_parser("post", help="Post one guidance message")
    p_steer_post.add_argument("text", help="The guidance, in plain words")
    p_steer_post.add_argument("--kind", default="guidance", help="guidance | reprioritize | exclude | credential | hint | abort-objective")
    p_steer_post.add_argument("--priority", default="normal", choices=["low", "normal", "high", "urgent"])
    sp_steer.add_parser("drain", help="Consume every pending message (archive-first, nothing lost)")
    sp_steer.add_parser("pending", help="Count pending messages")

    p_hitl = sub.add_parser("hitl", help="Human-in-the-loop approvals: operator decision surface")
    sp_hitl = p_hitl.add_subparsers(dest="hitl_action", required=True)
    sp_hitl.add_parser("pending", help="List undecided approval requests")
    p_hitl_decide = sp_hitl.add_parser("decide", help="Record the operator's decision for one request")
    p_hitl_decide.add_argument("request_id")
    p_hitl_decide.add_argument("--action", required=True, choices=["allow", "deny", "redirect"])
    p_hitl_decide.add_argument("--note", default="", help="Operator note, on the record")
    p_hitl_decide.add_argument("--redirect-json", default="{}", help="Replacement args json for redirect")

    p_plandag = sub.add_parser("plandag", help="Versioned plan DAG: typed outcomes, prerequisites, fact revocation")
    sp_plandag = p_plandag.add_subparsers(dest="plandag_action", required=True)
    p_pd_commit = sp_plandag.add_parser("commit", help="Commit objectives from a json file at the current revision")
    p_pd_commit.add_argument("file", help="Json array of objectives")
    p_pd_update = sp_plandag.add_parser("update", help="Transition one objective")
    p_pd_update.add_argument("objective_id")
    p_pd_update.add_argument("--status", required=True, choices=["pending", "in-progress", "completed", "blocked", "cancelled"])
    p_pd_update.add_argument("--outcome", default="", choices=["", "finding", "no-finding", "objective-met", "inconclusive", "infrastructure-error", "scope-refused", "invalidated"])
    p_pd_update.add_argument("--evidence", default="", help="Comma-separated evidence paths")
    p_pd_update.add_argument("--notes", default="")
    sp_plandag.add_parser("ready", help="The ready frontier: pending leaf objectives with met prerequisites")
    p_pd_fact = sp_plandag.add_parser("fact", help="Record a fact produced by a completed objective")
    p_pd_fact.add_argument("fact_id")
    p_pd_fact.add_argument("--producer", required=True)
    p_pd_fact.add_argument("--claim", default="", help="The fact statement")
    p_pd_fact.add_argument("--verified", action="store_true")
    p_pd_fact.add_argument("--evidence", default="", help="Comma-separated evidence paths")
    p_pd_fact.add_argument("--polarity", default="positive", choices=["positive", "negative"], help="Negative claims assert absence and require --scope")
    p_pd_fact.add_argument("--scope", action="append", default=[], help="Observation envelope as key=value — surface/method required for negative facts; repeatable")
    p_pd_revoke = sp_plandag.add_parser("revoke", help="Revoke a fact — dependent work reopens transitively")
    p_pd_revoke.add_argument("fact_id")
    p_pd_revoke.add_argument("--reason", required=True)
    sp_plandag.add_parser("status", help="Revision, objectives, facts")

    p_outbounds = sub.add_parser("outbounds", help="Bound tool output by lines/bytes with workspace spill")
    sp_outbounds = p_outbounds.add_subparsers(dest="outbounds_action", required=True)
    p_ob_cap = sp_outbounds.add_parser("cap", help="Cap text from --file, --text, or stdin")
    p_ob_cap.add_argument("--file", default="", help="Read text from this file")
    p_ob_cap.add_argument("--text", default="", help="Text to cap")
    p_ob_cap.add_argument("--tool", default="", help="Tool name for the spill record")
    p_ob_cap.add_argument("--max-lines", type=int, default=500)
    p_ob_cap.add_argument("--max-bytes", type=int, default=30000)

    p_stepbudget = sub.add_parser("stepbudget", help="Visible step budget: verdict, warnings, graceful hard stop")
    sp_stepbudget = p_stepbudget.add_subparsers(dest="stepbudget_action", required=True)
    p_sb_status = sp_stepbudget.add_parser("status", help="The verdict for one loop state")
    p_sb_status.add_argument("--used", type=int, required=True, help="Steps consumed")
    p_sb_status.add_argument("--cap", type=int, required=True, help="Total step budget")
    p_sb_status.add_argument("--runway", type=int, default=None, help="Distance to the runtime hard cap, when known")
    p_sb_status.add_argument("--warn-at", type=float, default=0.7, help="Warning threshold fraction")

    p_fallback = sub.add_parser("fallback", help="Model fallback chain: validation and classification")
    sp_fallback = p_fallback.add_subparsers(dest="fallback_action", required=True)
    p_fb_parse = sp_fallback.add_parser("parse", help="Validate a chain declaration")
    p_fb_parse.add_argument("chain", help="Comma-separated ids, json array, 'auto', or 'none'")

    p_spec = sub.add_parser("spec", help="Spec-driven development commands")
    p_spec.add_argument("subcommand", choices=["list", "analyze", "converge", "scaffold", "advance", "propose", "changes", "archive", "review", "derive-checklist"])
    p_spec.add_argument("spec_id", nargs="?", default="", help="Spec ID")
    p_spec.add_argument("--codebase", default="", help="Codebase dir for converge")
    p_spec.add_argument("--template", default="", help="Template type for scaffold (spec/plan/tasks)")
    p_spec.add_argument("--title", default="", help="Title for scaffold")
    p_spec.add_argument("--file", default="", help="Design doc path for review (default: <spec_id>.plan.md)")
    p_spec.add_argument("--preset", default="", help="Review preset (interactive/uninterrupted/feature_spec/implementation)")

    p_eval = sub.add_parser("eval", help="Run skill behavioral scenarios (EGM-style evals)")
    p_eval.add_argument("path", nargs="?", default="", help="Scenario yaml file or dir (default: eval/scenarios)")
    p_eval.add_argument("--live", action="store_true", help="Force live mode (LLM endpoint)")
    p_eval.add_argument("--endpoint", default="", help="OpenAI-compatible endpoint (or AIZEE_EVAL_ENDPOINT)")
    p_eval.add_argument("--model", default="", help="Model name (or AIZEE_EVAL_MODEL)")
    p_eval.add_argument("--timeout", type=float, default=60.0, help="Live request timeout seconds")

    p_intel = sub.add_parser("intel", help="Domain intelligence (DNS/WHOIS/certs/subdomains/IP)")
    p_intel.add_argument("intel_action", choices=["resolve", "walk", "whois", "certs", "subdomains", "ip", "summary"])
    p_intel.add_argument("domain", help="Domain name (or IP for the ip action)")
    p_intel.add_argument("--type", default="A", help="Record type for resolve/walk")
    p_intel.add_argument("--provider", default="google", help="DoH provider: google|cloudflare|alibaba")
    p_intel.add_argument("--timeout", type=float, default=5.0, help="Network timeout seconds")

    p_audit = sub.add_parser("audit", help="Audit log commands")
    p_audit.add_argument("subcommand", choices=["show", "verify"])
    p_audit.add_argument("--type", default="", help="Filter by event type")
    p_audit.add_argument("--limit", type=int, default=50, help="Max entries to show")

    p_mcp = sub.add_parser("mcp", help="Call an external MCP tool or sync global config")
    p_mcp.add_argument("server", nargs="?", help="MCP server name (or 'sync' to write global config)")
    p_mcp.add_argument("tool", nargs="?", help="Tool name to call")
    p_mcp.add_argument("--args", default="", help="JSON tool arguments")
    p_mcp.add_argument("--check", action="store_true", help="Dry-run: print config without writing (sync only)")

    p_chat = sub.add_parser("chat", help="Persistent chat REPL")
    p_chat.add_argument("message", nargs="?", default=None, help="Single message (omit for REPL)")

    p_ci = sub.add_parser("ci", help="Run CI quality gates")
    p_ci.add_argument("--skip-pytest", action="store_true", help="Skip pytest to save time")

    p_heal = sub.add_parser("heal", help="Diagnose + safe auto-fix (dry-run default)")
    p_heal.add_argument("--apply", action="store_true", help="Apply auto-fixable repairs (prompts per fix in TTY)")
    p_heal.add_argument("--yes", "-y", action="store_true", help="Skip per-fix confirmation (non-interactive apply)")

    p_codemode = sub.add_parser("codemode", help="Run a sandboxed Code Mode snippet over MCP tools")
    p_codemode.add_argument("--code", default="", help="Inline Python snippet")
    p_codemode.add_argument("--file", default="", help="Path to a snippet file")
    p_codemode.add_argument("--timeout", type=float, default=15.0, help="Wall-clock timeout (seconds)")
    p_codemode.add_argument("--adapters", action="store_true", help="Generate progressive tool adapters instead of running a snippet")
    p_codemode.add_argument("--server", default="aizee", help="Server to generate adapters for (with --adapters)")

    p_tunnel = sub.add_parser("tunnel", help="Governed localhost tunnel lifecycle (cloudflared/tunnelto/ngrok)")
    p_tunnel.add_argument("tunnel_action", nargs="?", default="list", choices=["start", "stop", "status", "list"])
    p_tunnel.add_argument("--provider", default="cloudflared", help="Tunnel provider for start")
    p_tunnel.add_argument("--port", type=int, default=8080, help="Local port to expose")
    p_tunnel.add_argument("--ttl", type=int, default=1800, help="Time-to-live in seconds (60..14400)")
    p_tunnel.add_argument("--id", default="", help="Tunnel id for stop/status")

    # --- find / goal (natural-language discovery) ---
    p_find = sub.add_parser("find", help="Find skills/workflows/tech-stack by natural language")
    p_find.add_argument("query", help="What you need, e.g. 'review a react component'")
    p_find.add_argument("--limit", type=int, default=10)
    p_find.add_argument("--json", action="store_true", help="Machine-readable output")

    p_goal = sub.add_parser("goal", help="Map an objective to the best workflow + steps")
    p_goal.add_argument("objective", help="Goal text, e.g. 'add oauth login'")
    p_goal.add_argument("--json", action="store_true", help="Machine-readable output")

    p_pipeline = sub.add_parser("pipeline", help="Artifact-aware pipeline status (cataloged workflows)")
    sp_pipeline = p_pipeline.add_subparsers(dest="pipeline_subcommand", required=True)
    p_pipe_status = sp_pipeline.add_parser("status", help="Detect pipeline position from files on disk")
    p_pipe_status.add_argument("workflow", help="Workflow id, e.g. 63-game-studio-pipeline")
    p_pipe_status.add_argument("--path", default="", help="Alternate route name (e.g. minimal)")
    p_pipe_status.add_argument("--json", action="store_true", help="Machine-readable output")
    sp_pipeline.add_parser("list", help="List workflows that embed a pipeline catalog")

    p_inventory = sub.add_parser("inventory", help="Plain-fact inventory: skills, workflows, memory banks, plugins")
    p_inventory.add_argument("--report", action="store_true", help="Full report (bank names included)")
    p_inventory.add_argument("--json", action="store_true", help="Machine-readable output")

    p_profile = sub.add_parser("profile", help="Context profiles: versioned skill-selection plans over the skill index")
    sp_profile = p_profile.add_subparsers(dest="profile_action", required=True)
    p_profile_show = sp_profile.add_parser("show", help="List profiles or show one manifest")
    p_profile_show.add_argument("profile_id", nargs="?", default="", help="Profile id (e.g. lean@1); omit to list all")
    p_profile_show.add_argument("--json", action="store_true", help="Machine-readable output")
    p_profile_preview = sp_profile.add_parser("preview", help="Compile a profile into a deterministic read-only plan")
    p_profile_preview.add_argument("profile_id", help="Profile id (e.g. lean@1, full@1)")
    p_profile_preview.add_argument("--selection", default="", choices=["", "manual", "suggest", "auto"], help="Selection intent recorded on the plan")
    p_profile_preview.add_argument("--include", action="append", default=[], help="Add an entry id (skill:<name>); repeatable")
    p_profile_preview.add_argument("--exclude", action="append", default=[], help="Drop an entry id; repeatable")
    p_profile_preview.add_argument("--harness", default="generic", help="Harness label baked into estimate lines")
    p_profile_preview.add_argument("--json", action="store_true", help="Machine-readable output")
    p_profile_explain = sp_profile.add_parser("explain", help="Explain one registry entry (module, digest, triggers)")
    p_profile_explain.add_argument("entry_id", help="Entry id, e.g. skill:context-compressor")
    p_profile_explain.add_argument("--harness", default="generic")
    p_profile_explain.add_argument("--json", action="store_true", help="Machine-readable output")

    p_evidence = sub.add_parser("evidence", help="Governed evidence packs: build + verify hash-manifested context")
    sp_evidence = p_evidence.add_subparsers(dest="evidence_action", required=True)
    p_ev_build = sp_evidence.add_parser("build", help="Build a governed text evidence pack")
    p_ev_build.add_argument("--task", required=True, help="Trusted task/mission text")
    p_ev_build.add_argument("--input", action="append", required=True, help="role=path; roles: source/reference/trajectory/deliverable/decision/library")
    p_ev_build.add_argument("--out", required=True, help="Empty output directory inside the governed root")
    p_ev_build.add_argument("--leak-pattern", action="append", default=[], help="Extra forbidden-content regex; repeatable")
    p_ev_build.add_argument("--max-files", type=int, default=64)
    p_ev_build.add_argument("--max-bytes", type=int, default=1_000_000)
    p_ev_build.add_argument("--allow-outside", action="store_true", help="Allow input files outside the governed root")
    p_ev_build.add_argument("--no-sign", action="store_true", help="Skip the detached Ed25519 manifest signature")
    p_ev_build.add_argument("--json", action="store_true")
    p_ev_verify = sp_evidence.add_parser("verify", help="Verify manifest paths, sizes, hashes, extras, and the detached signature")
    p_ev_verify.add_argument("pack", help="Evidence pack directory")
    p_ev_verify.add_argument("--require-signed", action="store_true", help="Unsigned packs are inconclusive, never verified")
    p_ev_verify.add_argument("--pubkey", default="", help="Signer Ed25519 public key hex — verifies foreign-key signatures")
    p_ev_verify.add_argument("--json", action="store_true")

    p_experience = sub.add_parser("experience", help="Evidence-bound harness-improvement lessons and NO_ENTRY tombstones")
    sp_experience = p_experience.add_subparsers(dest="experience_action", required=True)
    p_exp_record = sp_experience.add_parser("record", help="Append a validated experience entry")
    p_exp_record.add_argument("--domain", required=True)
    p_exp_record.add_argument("--status", required=True, choices=["candidate", "adopted", "rejected", "no_entry", "shadow"])
    p_exp_record.add_argument("--cue", default="")
    p_exp_record.add_argument("--lesson", default="")
    p_exp_record.add_argument("--evidence", default="")
    p_exp_record.add_argument("--confidence", default="medium", choices=["low", "medium", "high"])
    p_exp_record.add_argument("--edit", action="append", default=[], help="Harness/skill edit made; repeatable")
    p_exp_record.add_argument("--evidence-ref", action="append", default=[], help="Evidence pack/path/reference; repeatable")
    p_exp_record.add_argument("--reason", default="", help="Required for no_entry")
    p_exp_record.add_argument("--run-id", default="")
    p_exp_record.add_argument("--json", action="store_true")
    p_exp_list = sp_experience.add_parser("list", help="List experience entries")
    p_exp_list.add_argument("--domain", default="")
    p_exp_list.add_argument("--json", action="store_true")
    p_exp_export = sp_experience.add_parser("export", help="Export EXPERIENCE.md-style markdown")
    p_exp_export.add_argument("--out", required=True)
    p_exp_export.add_argument("--domain", default="")
    p_exp_retract = sp_experience.add_parser("retract", help="Withdraw an evidence ref from an entry (reversal)")
    p_exp_retract.add_argument("entry_id", help="Entry id, e.g. exp-abc123")
    p_exp_retract.add_argument("evidence_ref", help="The evidence reference to withdraw")
    p_exp_retract.add_argument("--reason", default="")
    p_exp_retract.add_argument("--run-id", default="")
    p_exp_retract.add_argument("--json", action="store_true")
    p_exp_select = sp_experience.add_parser("select", help="Rank injectable lessons for a cue (scoped ranking)")
    p_exp_select.add_argument("cue", help="Current task cue text")
    p_exp_select.add_argument("--domain", default="")
    p_exp_select.add_argument("--limit", type=int, default=3)
    p_exp_select.add_argument("--json", action="store_true")
    p_exp_render = sp_experience.add_parser("render", help="Render selected lessons as a prompt-safe block")
    p_exp_render.add_argument("cue", help="Current task cue text")
    p_exp_render.add_argument("--domain", default="")
    p_exp_render.add_argument("--limit", type=int, default=3)

    p_hookify = sub.add_parser("hookify", help="Hookify rules: md-frontmatter guardrails evaluated at hook time")
    sp_hookify = p_hookify.add_subparsers(dest="hookify_action", required=True)
    p_hookify_list = sp_hookify.add_parser("list", help="List loaded rules from .aizee/hookify + .claude + ~/.aizee/hookify")
    p_hookify_list.add_argument("--json", action="store_true", help="Machine-readable output")
    p_hookify_eval = sp_hookify.add_parser("eval", help="Evaluate rules against a hook event + JSON payload")
    p_hookify_eval.add_argument("--event", required=True, help="bash|file|prompt|stop|tool")
    p_hookify_eval.add_argument("--payload", default="{}", help="JSON payload fields, e.g. '{\"command\": \"rm -rf /\"}'")
    p_hookify_eval.add_argument("--json", action="store_true", help="Machine-readable output")

    p_shield = sub.add_parser("shield", help="Semantic-jailbreak (JB-*) detection: status/on/off/scan")
    sp_shield = p_shield.add_subparsers(dest="shield_action", required=True)
    p_shield_status = sp_shield.add_parser("status", help="Show semantic-jailbreak shield state")
    p_shield_status.add_argument("--json", action="store_true", help="Machine-readable output")
    sp_shield.add_parser("on", help="Enable semantic-jailbreak detection (persists to settings)")
    sp_shield.add_parser("off", help="Disable semantic-jailbreak detection (persists to settings)")
    p_shield_scan = sp_shield.add_parser("scan", help="Scan text through the injection detector")
    p_shield_scan.add_argument("text", help="Text to scan")
    p_shield_scan.add_argument("--json", action="store_true", help="Machine-readable verdict")

    p_vault = sub.add_parser("vault", help="Encrypted blind-access browser session vault for authorized testing")
    sp_vault = p_vault.add_subparsers(dest="vault_action", required=True)
    p_vault_status = sp_vault.add_parser("status", help="Vault enablement state and counts")
    p_vault_status.add_argument("--json", action="store_true")
    p_vault_list = sp_vault.add_parser("list", help="List session metadata — never credential values")
    p_vault_list.add_argument("--json", action="store_true")
    p_vault_put = sp_vault.add_parser("put", help="Store session material from a JSON file or stdin — never argv")
    p_vault_put.add_argument("label")
    p_vault_put.add_argument("--host", required=True)
    p_vault_put.add_argument("--file", default="", help="JSON file with cookies/headers/note; stdin when omitted")
    p_vault_import = sp_vault.add_parser("import", help="Import a browser cookie-export JSON array")
    p_vault_import.add_argument("label")
    p_vault_import.add_argument("--file", default="", help="Cookie export file; stdin when omitted")
    p_vault_import.add_argument("--note", default="")
    p_vault_delete = sp_vault.add_parser("delete", help="Delete a session or one host within it")
    p_vault_delete.add_argument("label")
    p_vault_delete.add_argument("--host", default="")

    p_authmatrix = sub.add_parser("authmatrix", help="Authorization-matrix replay for authorized access-control testing")
    sp_authmatrix = p_authmatrix.add_subparsers(dest="authmatrix_action", required=True)
    p_am_status = sp_authmatrix.add_parser("status", help="Gate states and the authorized-host boundary")
    p_am_status.add_argument("--json", action="store_true")
    p_am_run = sp_authmatrix.add_parser("run", help="Run a replay plan — blind output, leads not verdicts")
    p_am_run.add_argument("--file", default="", help="Plan JSON file; stdin when omitted")
    p_am_run.add_argument("--json", action="store_true")

    p_trust = sub.add_parser("trust", help="Trusted-folder registry: gate project-local instruction files (FreeHand)")
    sp_trust = p_trust.add_subparsers(dest="trust_action", required=True)
    p_trust_list = sp_trust.add_parser("list", help="List trusted folders + enforcement state")
    p_trust_list.add_argument("--json", action="store_true")
    p_trust_add = sp_trust.add_parser("add", help="Trust a folder (and its subtree)")
    p_trust_add.add_argument("path")
    p_trust_rm = sp_trust.add_parser("remove", help="Remove a folder from the trust list")
    p_trust_rm.add_argument("path")
    p_trust_check = sp_trust.add_parser("check", help="Check whether a path is trusted (exit 2 if not)")
    p_trust_check.add_argument("path")
    p_trust_check.add_argument("--json", action="store_true")
    p_trust_enf = sp_trust.add_parser("enforce", help="Turn trust enforcement on/off (default off)")
    p_trust_enf.add_argument("mode", choices=["on", "off"])

    p_meter = sub.add_parser("meter", help="Per-turn context/cost/elapsed meter (FreeHand)")
    sp_meter = p_meter.add_subparsers(dest="meter_action", required=True)
    p_meter_tick = sp_meter.add_parser("tick", help="Emit the meter line for one turn")
    p_meter_tick.add_argument("--context", type=int, default=0)
    p_meter_tick.add_argument("--in-tokens", type=int, default=0)
    p_meter_tick.add_argument("--out-tokens", type=int, default=0)
    p_meter_tick.add_argument("--cost", type=float, default=0.0)
    p_meter_tick.add_argument("--elapsed", type=float, default=0.0)
    p_meter_tick.add_argument("--json", action="store_true")
    p_meter_show = sp_meter.add_parser("show", help="Show accumulated meter state")
    p_meter_show.add_argument("--json", action="store_true")
    sp_meter.add_parser("reset", help="Reset accumulated meter state")

    p_plugin = sub.add_parser("plugin", help="Enable/disable plugins in plugins.yaml (serialized transaction)")
    p_plugin.add_argument("plugin_action", choices=["enable", "disable"])
    p_plugin.add_argument("name", help="Plugin name as declared in plugins.yaml")

    # --- config ---
    p_config = sub.add_parser("config", help="Settings: show (masked) + apply (--check dry-run)")
    p_config.add_argument("config_action", choices=["show", "apply"])
    p_config.add_argument("file", nargs="?", default="", help="Settings file for apply")
    p_config.add_argument("--section", default="", help="Limit show to one section")
    p_config.add_argument("--check", action="store_true", help="apply: validate only, no write")

    # --- models ---
    p_models = sub.add_parser("models", help="List the model routing catalog")
    p_models.add_argument("--json", action="store_true", help="Machine-readable output")
    p_models.add_argument("--catalog", action="store_true", help="Show the offline models.dev catalog instead of the routing table")
    p_models.add_argument("--query", default="", help="Filter catalog by model id/name (with --catalog)")

    # --- plan (callscript-style inert JSON plans) ---
    p_plan = sub.add_parser("plan", help="Validate/run an inert JSON plan (callscript-style)")
    p_plan.add_argument("plan_action", choices=["validate", "run", "resume", "ghost", "compile"], help="validate a plan file, run it, resume a suspended state, preview without executing, or compile a recorded trace into a plan")
    p_plan.add_argument("file", help="Plan JSON file (or state JSON for resume)")
    p_plan.add_argument("--plan-file", dest="plan_file", default="", help="Plan JSON file for resume")
    p_plan.add_argument("--json", action="store_true", help="Machine-readable output")
    p_plan.add_argument("--max-calls", type=int, default=200, help="Tool-call budget")
    p_plan.add_argument("--memo", action="store_true", help="Memoize call steps by content hash (Natron-style)")
    p_plan.add_argument("--lookahead", type=int, default=0, help="Speculatively prefetch resources for the next N call steps")
    p_plan.add_argument("--state", default="", help="Prior state JSON for ghost preview")

    # --- replay (audit timeline — Theatre.js dope sheet) ---
    p_replay = sub.add_parser("replay", help="Scrub the audit log as a timeline")
    p_replay.add_argument("--tail", type=int, default=0, help="Only the last N frames")
    p_replay.add_argument("--type", default="", help="Filter by audit event type")
    p_replay.add_argument("--head", type=float, default=None, help="Playhead position 0.0-1.0")
    p_replay.add_argument("--show", type=int, default=0, help="Render only the last N rows")
    p_replay.add_argument("--json", action="store_true", help="Machine-readable output")

    # --- events (event bus) ---
    p_events = sub.add_parser("events", help="Event bus log tail/stats (FreeMoCap pubsub)")
    p_events.add_argument("events_action", choices=["tail", "stats"], nargs="?", default="tail")
    p_events.add_argument("--tail", type=int, default=20, help="Rows for tail")
    p_events.add_argument("--json", action="store_true", help="Machine-readable output")

    # --- farm (task leases/heartbeats — OpenToonz TFarm) ---
    p_farm = sub.add_parser("farm", help="Task farm: submit/lease/heartbeat/complete work")
    p_farm.add_argument("farm_action", choices=["submit", "list", "status", "claim", "heartbeat", "complete", "fail", "reap", "work"])
    p_farm.add_argument("--tool", default="", help="Tool name for submit")
    p_farm.add_argument("--args", default="", help="JSON args for submit")
    p_farm.add_argument("--name", default="", help="Task name")
    p_farm.add_argument("--worker", default="cli-worker", help="Worker id")
    p_farm.add_argument("--task", default="", help="Task id")
    p_farm.add_argument("--lease", type=float, default=60.0, help="Lease seconds")
    p_farm.add_argument("--result", default="", help="JSON result for complete")
    p_farm.add_argument("--error", default="", help="Error text for fail")
    p_farm.add_argument("--status", default="", help="Filter list by status")
    p_farm.add_argument("--max", type=int, default=10, help="Max tasks for work")
    p_farm.add_argument("--json", action="store_true", help="Machine-readable output")

    # --- ui (schema-driven concepts — Theatre.js prop types) ---
    p_ui = sub.add_parser("ui", help="Schema-driven UI concepts -> control pane JSON")
    p_ui.add_argument("--file", default="", help="Markdown file with YAML frontmatter")
    p_ui.add_argument("--spec", default="", help="Inline JSON schema {key: {type, range, options}}")
    p_ui.add_argument("--title", default="", help="Pane title")

    # --- impact (diff blast radius — Understand-Anything /understand-diff) ---
    p_impact = sub.add_parser("impact", help="Blast radius of pending changes over the code graph")
    p_impact.add_argument("--base", default="", help="Diff against ref (e.g. main); default: worktree+index")
    p_impact.add_argument("--staged", action="store_true", help="Only staged changes")
    p_impact.add_argument("--files", default="", help="Extra comma-separated file list")
    p_impact.add_argument("--depth", type=int, default=6, help="Max reverse-BFS depth (default 6)")
    p_impact.add_argument("--json", action="store_true", help="Machine-readable output")

    # --- tour (dependency-ordered walkthrough — Understand-Anything tour-builder) ---
    p_tour = sub.add_parser("tour", help="Guided architecture tour from the code graph")
    p_tour.add_argument("--stops", type=int, default=12, help="Max communities to visit (default 12)")
    p_tour.add_argument("--per-stop", type=int, default=6, help="Highlight nodes per stop (default 6)")
    p_tour.add_argument("--out", default="", help="Write markdown tour to a file instead of stdout")
    p_tour.add_argument("--json", action="store_true", help="Machine-readable output")

    # --- check-docs (lat.md-style [[file#symbol]] drift) ---
    p_docs = sub.add_parser("check-docs", help="Validate [[path#symbol]] doc→code links (lat.md-style)")
    p_docs.add_argument("--json", action="store_true", help="Machine-readable output")

    # --- gateway ---
    p_gateway = sub.add_parser("gateway", help="Governed LLM proxy (failover + enforcement on path)")
    p_gateway.add_argument("gateway_action", choices=["init", "serve", "race"])
    p_gateway.add_argument("--file", default="", help="Config path (default: <root>/gateway.yaml)")
    p_gateway.add_argument("--port", type=int, default=8787)
    p_gateway.add_argument("--force", action="store_true", help="init: overwrite existing config")
    p_gateway.add_argument("--prompt", default="", help="race: prompt text for the eval request")
    p_gateway.add_argument("--model", default="", help="race: model name in the eval payload")
    p_gateway.add_argument("--tier", default="default", help="race: provider tier to race")
    p_gateway.add_argument("--min-results", type=int, default=2,
                           help="race: successes needed before early-exit grace")

    # --- work ---
    p_work = sub.add_parser("work", help="Poll GitHub for open work via gh CLI")
    p_work.add_argument("work_action", choices=["poll"])
    p_work.add_argument("--repo", default="", help="owner/name (default: current repo)")
    p_work.add_argument("--limit", type=int, default=20)
    p_work.add_argument("--json", action="store_true", help="Machine-readable output")

    p_bootstrap = sub.add_parser("bootstrap", help="Materialize a minimal aiZee OS root (dry-run default)")
    p_bootstrap.add_argument("--target", default="", help="Target dir (default: current AIZEE_ROOT)")
    p_bootstrap.add_argument("--yes", "-y", action="store_true", help="Apply (default: dry-run report)")
    p_bootstrap.add_argument("--force", action="store_true", help="Overwrite existing files")
    p_bootstrap.add_argument("--no-mcp", action="store_true", help="Skip global MCP config sync")

    p_uninstall = sub.add_parser("uninstall", help="Interactive uninstall with selective keep/backup")
    p_uninstall.add_argument("--yes", "-y", action="store_true", help="Skip confirmation (use defaults: keep learned, delete OS)")
    p_uninstall.add_argument("--gui", action="store_true", help="Launch tkinter GUI uninstaller")

    p_test = sub.add_parser("test", help="Run tests (fast tier, parallel by default; --full: all tests with coverage)")
    p_test.add_argument("--full", action="store_true", help="Full tier: all tests + coverage")
    p_test.add_argument("--verbose", "-v", action="store_true", help="Verbose output")
    p_test.add_argument("--xdist", action="store_true", help="Parallel via pytest-xdist (default for both tiers; kept for explicitness)")
    p_test.add_argument("--no-xdist", action="store_true", help="Force sequential run (either tier)")

    # --- daemon ---
    p_daemon = sub.add_parser("daemon", help="Background settings-sync daemon")
    sp_daemon = p_daemon.add_subparsers(dest="daemon_action", required=True)
    sp_daemon.add_parser("status", help="Show daemon status")
    p_daemon_start = sp_daemon.add_parser("start", help="Start daemon")
    p_daemon_start.add_argument("--foreground", action="store_true", help="Run in foreground")
    sp_daemon.add_parser("stop", help="Stop running daemon")
    sp_daemon.add_parser("enable-autostart", help="Enable auto-start on boot")
    sp_daemon.add_parser("disable-autostart", help="Disable auto-start on boot")

    p_agent = sub.add_parser("agent", help="Sub-agent orchestration")
    p_agent.add_argument("subcommand", choices=["spawn", "delegate", "list", "sync", "manifest"])
    p_agent.add_argument("--write", action="store_true", help="manifest: write agent.yaml at the aiZee root")
    p_agent.add_argument("--out", default="", help="manifest: write to a specific path")
    p_agent.add_argument("--agent-id", default=None)
    p_agent.add_argument("--persona", default="auto", help="Persona code(s) or 'auto' to detect")
    p_agent.add_argument("--lords", default="", help="JSON list of additional skill names")
    p_agent.add_argument("--scope", default="", help="JSON list of allowed actions")
    p_agent.add_argument("--action", default=None)
    p_agent.add_argument("--args", default="", help="JSON arguments for delegate")

    p_persona = sub.add_parser("persona", help="Persona detection")
    sp_persona = p_persona.add_subparsers(dest="persona_action", required=True)

    sp_persona.add_parser("list", help="List available personas")

    sp_persona.add_parser(
        "catalog",
        help="Dump the persona catalog (code, name, skill, lords, keywords) as JSON — "
        "the semantic-selection surface for low-confidence overrides",
    )

    p_persona_detect = sp_persona.add_parser("detect", help="Detect persona(s) from text")
    p_persona_detect.add_argument("text", nargs="+", help="Text to analyze")
    p_persona_detect.add_argument("--multi", action="store_true", default=True, help="Return top-N personas + skills (default)")
    p_persona_detect.add_argument("--single", dest="multi", action="store_false", help="Return a single persona only")
    p_persona_detect.add_argument("--max-personas", type=int, default=3, help="Max personas when --multi is used")
    p_persona_detect.add_argument("--max-lords", type=int, default=5, help="Max additional lord skills to load")

    p_skill = sub.add_parser("skill", help="Skill commands")
    sp_skill = p_skill.add_subparsers(dest="skill_subcommand", required=True)
    sp_skill.add_parser("list", help="List available skills")
    p_skill_invoke = sp_skill.add_parser("invoke", help="Show a skill's markdown content")
    p_skill_invoke.add_argument("name", help="Skill name")
    p_skill_search = sp_skill.add_parser("search", help="Search skills by name keyword")
    p_skill_search.add_argument("query", help="Search keyword")
    p_skill_eject = sp_skill.add_parser("eject", help="Copy a skill into the project for customization")
    p_skill_eject.add_argument("name", help="Skill name to eject")
    p_skill_validate = sp_skill.add_parser("validate", help="Validate SKILL.md contracts (frontmatter, naming, structure)")
    p_skill_validate.add_argument("--json", action="store_true", help="Machine-readable output")
    p_skill_install = sp_skill.add_parser("install", help="Install a skill into an agent harness (cursor/claude/codex/opencode/project/path)")
    p_skill_life = sp_skill.add_parser("lifecycle", help="Skill lifecycle: status/evaluate/archive/register/use/view/fold/ledger")
    p_skill_life.add_argument("lifecycle_action", choices=["status", "evaluate", "archive", "register", "use", "view", "fold", "ledger"])
    p_skill_life.add_argument("--name", default="")
    p_skill_life.add_argument("--loser", default="")
    p_skill_life.add_argument("--origin", default="learned")
    p_skill_life.add_argument("--reason", default="")
    p_skill_life.add_argument("--manual", action="store_true")
    p_skill_life.add_argument("--review-suspended", action="store_true", dest="review_suspended")
    p_skill_install.add_argument("name", help="Skill name to install")
    p_skill_install.add_argument("--harness", default="project", help="Target harness (default: project)")
    p_skill_install.add_argument("--dest", default="", help="Target dir when --harness=path")
    p_skill_install.add_argument("--force", action="store_true", help="Overwrite existing install")
    p_skill_install.add_argument("--dry-run", action="store_true", help="Preflight: compute dest/files without writing")
    p_skill_install.add_argument("--json", action="store_true", help="Machine-readable output")
    p_skill_uninstall = sp_skill.add_parser("uninstall", help="Remove files recorded in the harness-install ledger")
    p_skill_uninstall.add_argument("name", help="Skill name to uninstall")
    p_skill_uninstall.add_argument("--harness", default="", help="Limit to one harness (default: all recorded)")
    p_skill_uninstall.add_argument("--yes", "-y", action="store_true", help="Actually delete (default: dry run)")
    p_skill_status = sp_skill.add_parser("install-status", help="Recorded harness installs + drift check")
    p_skill_status.add_argument("--json", action="store_true", help="Machine-readable output")
    p_skill_compat = sp_skill.add_parser("compat", help="Host-compat lint: flag harness-specific constructs in skills")
    p_skill_compat.add_argument("names", nargs="*", help="Skill names (default: all)")
    p_skill_compat.add_argument("--json", action="store_true", help="Machine-readable output")
    p_skill_link = sp_skill.add_parser("link", help="Install the root SKILL.md into agent harnesses (all or one)")
    p_skill_link.add_argument("--harness", default="", help="cursor|claude|codex|opencode (default: all)")
    p_skill_link.add_argument("--pack", default="", help="Write an EGM-style multi-harness plugin bundle to this dir instead of linking")
    p_skill_link.add_argument("--json", action="store_true", help="Machine-readable output")
    p_skill_oa = sp_skill.add_parser("emit-openai", help="Write agents/openai.yaml manifest inside a skill dir")
    p_skill_oa.add_argument("name", help="Skill name (directory skills only)")
    p_skill_oa.add_argument("--force", action="store_true", help="Overwrite existing manifest")
    p_skill_oa.add_argument("--json", action="store_true", help="Machine-readable output")
    p_skill_index = sp_skill.add_parser("index", help="Content-addressed skill discovery index (sha256 = release identity)")
    p_skill_index.add_argument("--write", action="store_true", help="Write <root>/skill-index.json")
    p_skill_index.add_argument("--out", default="", help="Write the index to a specific file (relative paths resolve under the aiZee root)")
    p_skill_index.add_argument("--json", action="store_true", help="Machine-readable output")
    p_skill_lint = sp_skill.add_parser("lint", help="Description lint + trigger-collision detection over all skills")
    p_skill_lint.add_argument("--write-index", action="store_true", help="Regenerate skills/index.json")
    p_skill_lint.add_argument("--json", action="store_true", help="Machine-readable output")
    p_skill_scan = sp_skill.add_parser("scan", help="Security-scan skills for prompt-injection/exfil patterns")
    p_skill_scan.add_argument("--json", action="store_true", help="Machine-readable output")
    p_skill_lcheck = sp_skill.add_parser("lock-check", help="Verify installed skills against skills-lock.json hashes")
    p_skill_lcheck.add_argument("--json", action="store_true", help="Machine-readable output")
    sp_skill.add_parser("lock-update", help="Rebuild skills-lock.json from on-disk skills")
    p_skill_media = sp_skill.add_parser("media-fetch", help="Download media-light skill media packs from GitHub releases on demand")
    p_skill_media.add_argument("names", nargs="*", help="Skill name(s) to fetch media for")
    p_skill_media.add_argument("--all", action="store_true", help="Fetch every media pack in the manifest")
    p_skill_media.add_argument("--check", action="store_true", help="Offline status only — no download")
    p_skill_media.add_argument("--json", action="store_true", help="Machine-readable output")
    p_skill_eff = sp_skill.add_parser("efficacy", help="Skill-efficacy evidence: record/report before/after A/B verdicts")
    p_skill_eff.add_argument("efficacy_action", choices=["record", "report", "badges"], help="record a receipt or report badges")
    p_skill_eff.add_argument("--name", default="", help="Skill name")
    p_skill_eff.add_argument("--scenario", default="", help="Scenario/task identifier")
    p_skill_eff.add_argument("--verdict-with", default="pass", choices=["pass", "fail", "skip"], help="Verdict with the skill loaded")
    p_skill_eff.add_argument("--verdict-without", default="fail", choices=["pass", "fail", "skip"], help="Verdict without the skill")
    p_skill_eff.add_argument("--model", default="", help="Model used for the A/B run")
    p_skill_eff.add_argument("--commit", default="", help="Commit hash (default: current git HEAD)")
    p_skill_eff.add_argument("--notes", default="", help="Free-form evidence notes")
    p_skill_eff.add_argument("--json", action="store_true", help="Machine-readable output")

    # --- deps ---
    p_deps = sub.add_parser("deps", help="External dependencies: check/install software features need (deps.yaml)")
    p_deps.add_argument("--json", action="store_true", dest="deps_json", help="Machine-readable output")
    sp_deps = p_deps.add_subparsers(dest="deps_subcommand")
    p_deps_check = sp_deps.add_parser("check", help="Check declared deps (default)")
    p_deps_check.add_argument("--json", action="store_true", help="Machine-readable output")
    p_deps_check.add_argument("--tag", default="", help="Only deps carrying this tag (e.g. video)")
    p_deps_install = sp_deps.add_parser("install", help="Install missing/outdated deps")
    p_deps_install.add_argument("ids", nargs="*", help="Dep ids (default: all unsatisfied)")
    p_deps_install.add_argument("--yes", "-y", action="store_true", help="Skip confirmation")
    p_deps_install.add_argument("--dry-run", action="store_true", help="Print commands without running")
    p_deps_install.add_argument("--json", action="store_true", help="Machine-readable output")
    p_deps_ensure = sp_deps.add_parser("ensure", help="Ensure deps are up: start/install only what's down, verify it came up (on-demand services)")
    p_deps_ensure.add_argument("ids", nargs="*", help="Dep ids (default: all unsatisfied)")
    p_deps_ensure.add_argument("--wait", type=int, default=60, help="Seconds to wait for a started dep to verify (default: 60)")
    p_deps_ensure.add_argument("--dry-run", action="store_true", help="Print commands without running")
    p_deps_ensure.add_argument("--json", action="store_true", help="Machine-readable output")

    # --- hooks ---
    p_hooks = sub.add_parser("hooks", help="Agent-harness hooks: install | status | fire")
    p_hooks.add_argument("hooks_action", choices=["install", "status", "fire"])
    p_hooks.add_argument("--harness", default="claude-code", help="claude-code | generic")
    p_hooks.add_argument("--event", default="", help="Event name for fire")
    p_hooks.add_argument("--json", action="store_true", help="Machine-readable output")

    # --- abstract ---
    p_abstract = sub.add_parser("abstract", help="Generate L0 .abstract.md files (tiered context loading)")
    p_abstract.add_argument("--force", action="store_true", help="Regenerate existing abstracts")
    p_abstract.add_argument("--json", action="store_true", help="Machine-readable output")

    # --- session ---
    p_session = sub.add_parser("session", help="Governed API session from a captured request")
    p_session.add_argument("session_action", choices=["from-curl", "from-har"])
    p_session.add_argument("file", nargs="?", default="", help="curl command file or HAR path (default: stdin for curl)")
    p_session.add_argument("--host", default="", help="HAR: pick a specific host (default: most-requested)")
    p_session.add_argument("--gated", action="store_true", help="Build with kernel gate attached (requests go through kernel.act)")

    # --- docs ---
    p_docs = sub.add_parser("docs", help="Documentation generation")
    sp_docs = p_docs.add_subparsers(dest="docs_subcommand", required=True)
    p_docs_c4 = sp_docs.add_parser("c4", help="Generate C4 docs from graphify-out/graph.json")
    p_docs_c4.add_argument("--graph", default="graphify-out/graph.json", help="Path to graph JSON")
    p_docs_c4.add_argument("--out", default="docs/c4", help="Output directory")
    p_docs_convert = sp_docs.add_parser(
        "convert",
        help="Convert a local document (PDF/DOCX/PPTX/XLSX/EPUB/...) to Markdown via the isolated markitdown venv",
    )
    p_docs_convert.add_argument("file", help="local document path (no URIs — local files only)")
    p_docs_convert.add_argument("--out", default="", help="write markdown to this file instead of stdout")
    p_docs_convert.add_argument("--timeout", type=float, default=120.0, help="conversion timeout in seconds (default 120, max 600)")
    p_docs_convert.add_argument("--max-chars", type=int, default=2_000_000, help="output character cap (default 2M)")
    p_docs_convert.add_argument("--json", action="store_true", help="machine-readable result envelope (no raw markdown on stdout)")

    # --- security ---
    p_sec = sub.add_parser("security", help="Security scanning commands")
    sp_sec = p_sec.add_subparsers(dest="security_subcommand", required=True)
    p_sec_scan = sp_sec.add_parser("scan", help="Scan a project for vulnerabilities (built-in rules + bandit/ruff-S/pip-audit/npm/composer/trivy)")
    p_sec_scan.add_argument("path", nargs="?", default="", help="Path to scan (default: project root)")
    p_sec_scan.add_argument("--no-tools", action="store_true", help="Built-in rules only (skip external scanners)")
    p_sec_scan.add_argument("--limit", type=int, default=50, help="Max findings shown (default: 50)")
    p_sec_scan.add_argument("--json", action="store_true", help="Machine-readable output")
    p_sec_mcp = sp_sec.add_parser("mcp", help="Audit MCP server configs (14 detectors + rug-pull baselines)")
    p_sec_mcp.add_argument("path", nargs="?", default="", help="Config file (default: discover .cursor/.vscode/.mcp.json etc.)")
    p_sec_mcp.add_argument("--lock", action="store_true", help="Persist rug-pull baselines for discovered servers")
    p_sec_mcp.add_argument("--json", action="store_true", help="Machine-readable output")

    # --- hook ---
    p_hook = sub.add_parser("hook", help="IDE lifecycle hook entry point (reads event JSON on stdin)")
    p_hook.add_argument("action", choices=["inject", "observe", "summary"], help="Hook action")
    p_hook.add_argument("--kind", default="", help="Observation kind for 'observe'")
    p_hook.add_argument("--event", default="", help="Raw IDE event name for 'observe'")

    # --- agents ---
    p_agents = sub.add_parser("agents", help="Discover local AI agent configurations")
    sp_agents = p_agents.add_subparsers(dest="agents_subcommand", required=True)
    sp_agents.add_parser("discover", help="Scan for installed AI agents (read-only)")

    # --- linkedin ---
    p_linkedin = sub.add_parser("linkedin", help="LinkedIn content automation")
    sp_linkedin = p_linkedin.add_subparsers(dest="linkedin_action", required=True)

    sp_linkedin.add_parser("profile", help="Get your LinkedIn profile")

    p_li_post = sp_linkedin.add_parser("post", help="Publish a text post directly")
    p_li_post.add_argument("text", help="Post text")
    p_li_post.add_argument("--visibility", default="PUBLIC", choices=["PUBLIC", "CONNECTIONS"])

    p_li_draft = sp_linkedin.add_parser("draft", help="Save a draft locally")
    p_li_draft.add_argument("text", help="Draft text")

    p_li_drafts = sp_linkedin.add_parser("drafts", help="List drafts")
    p_li_drafts.add_argument("--status", default="", choices=["", "draft", "approved", "scheduled", "published"])

    p_li_approve = sp_linkedin.add_parser("approve", help="Approve a draft")
    p_li_approve.add_argument("draft_id", help="Draft ID")

    p_li_publish = sp_linkedin.add_parser("publish", help="Publish an approved draft")
    p_li_publish.add_argument("draft_id", help="Draft ID")

    p_li_schedule = sp_linkedin.add_parser("schedule", help="Schedule an approved draft")
    p_li_schedule.add_argument("draft_id", help="Draft ID")
    p_li_schedule.add_argument("when", help="ISO 8601 datetime (e.g. 2026-07-02T09:00:00Z)")

    p_li_stats = sp_linkedin.add_parser("stats", help="Get post stats (likes, comments)")
    p_li_stats.add_argument("urn", help="Post URN")

    p_li_delete = sp_linkedin.add_parser("delete", help="Delete a post")
    p_li_delete.add_argument("urn", help="Post URN")

    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 1

    commands = {
        "status": cmd_status,
        "check": cmd_check,
        "policy": cmd_policy,
        "run": cmd_run,
        "query": cmd_query,
        "memory": cmd_memory,
        "budget": cmd_budget,
        "project": cmd_project,
        "saga": cmd_saga,
        "telemetry": cmd_telemetry,
        "stack": cmd_stack,
        "design": cmd_design,
        "spec": cmd_spec,
        "eval": cmd_eval,
        "intel": cmd_intel,
        "plan": cmd_plan,
        "replay": cmd_replay,
        "events": cmd_events,
        "farm": cmd_farm,
        "ui": cmd_ui,
        "impact": cmd_impact,
        "tour": cmd_tour,
        "check-docs": cmd_check_docs,
        "audit": cmd_audit,
        "mcp": cmd_mcp,
        "chat": cmd_chat,
        "ci": cmd_ci,
        "test": cmd_test,
        "agent": cmd_agent,
        "persona": cmd_persona,
        "skill": cmd_skill,
        "docs": cmd_docs,
        "security": cmd_security,
        "hook": cmd_hook,
        "agents": cmd_agents,
        "linkedin": cmd_linkedin,
        "task": cmd_task,
        "proof": cmd_proof,
        "verify": cmd_verify,
        "review": cmd_review,
        "handoff": cmd_handoff,
        "visual": cmd_visual,
        "blindeval": cmd_blindeval,
        "slop": cmd_slop,
        "guard": cmd_guard,
        "steer": cmd_steer,
        "hitl": cmd_hitl,
        "plandag": cmd_plandag,
        "outbounds": cmd_outbounds,
        "stepbudget": cmd_stepbudget,
        "fallback": cmd_fallback,
        "sync": cmd_sync,
        "graphify": cmd_graphify,
        "tunnel": cmd_tunnel,
        "version": cmd_version,
        "doctor": cmd_doctor,
        "drivers": cmd_drivers,
        "deps": cmd_deps,
        "heal": cmd_heal,
        "codemode": cmd_codemode,
        "hooks": cmd_hooks,
        "abstract": cmd_abstract,
        "session": cmd_session,
        "bootstrap": cmd_bootstrap,
        "uninstall": cmd_uninstall,
        "daemon": cmd_daemon,
        "find": cmd_find,
        "goal": cmd_goal,
        "pipeline": cmd_pipeline,
        "inventory": cmd_inventory,
        "profile": cmd_profile,
        "hookify": cmd_hookify,
        "shield": cmd_shield,
        "vault": cmd_vault,
        "authmatrix": cmd_authmatrix,
        "trust": cmd_trust,
        "meter": cmd_meter,
        "evidence": cmd_evidence,
        "experience": cmd_experience,
        "plugin": cmd_plugin,
        "config": cmd_config,
        "models": cmd_models,
        "gateway": cmd_gateway,
        "work": cmd_work,
        "routine": cmd_routine,
    }
    try:
        return commands[args.command](args)
    except CLIInputError as exc:
        console.print(f"[red]{exc}[/red]")
        return 1
    except KeyboardInterrupt:
        console.print("[yellow]Interrupted.[/yellow]")
        return 130
    except AizeeError as exc:
        # Structured handling for AizeeError (carries error_code, severity, context).
        error_code = exc.error_code
        severity = exc.severity
        console.print(f"[red]Error [{error_code}][/red] (severity: {severity}): {exc}")
        if exc.context:
            console.print(f"[dim]Context: {exc.context}[/dim]")
        console.print("[dim]Run 'aizee doctor' to diagnose, or use --verbose for full traceback.[/dim]")
        if getattr(args, "verbose", False) or "--verbose" in sys.argv:
            raise
        return 2
    except Exception as exc:
        console.print(f"[red]Error:[/red] {exc}")
        console.print("[dim]Run 'aizee doctor' to diagnose, or use --verbose for full traceback.[/dim]")
        if getattr(args, "verbose", False) or "--verbose" in sys.argv:
            raise
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
