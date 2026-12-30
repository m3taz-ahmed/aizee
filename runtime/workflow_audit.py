#!/usr/bin/env python3
"""GitHub Actions workflow auditing (zizmor adoption).

zizmor's core architectural lesson: CI supply-chain risk decomposes into
many small, independent audits behind ONE uniform interface, so a new
anti-pattern is one new module — never a rewrite of the scanner. This
module implements that registry with the deterministic high-value subset
(no network calls): unpinned actions, template injection, excessive
permissions, dangerous triggers, secrets inheritance, self-hosted runners,
and hardcoded container credentials.

Usage::

    from runtime.workflow_audit import audit_workflows
    findings = audit_workflows(Path("."))
    for f in findings:
        print(f.severity, f.audit, f.message)
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import yaml


@dataclass
class Finding:
    """One audit observation in one workflow file."""

    audit: str
    severity: str  # "high" | "medium" | "low"
    workflow: str
    message: str
    location: str = ""


@dataclass
class WorkflowAudit:
    """Uniform audit interface — zizmor's one-module-per-anti-pattern shape."""

    name: str
    severity: str
    description: str

    def audit(self, wf: dict[str, Any], workflow_name: str) -> list[Finding]:
        raise NotImplementedError  # pragma: no cover - abstract contract

    def _finding(self, workflow_name: str, message: str, location: str = "") -> Finding:
        return Finding(
            audit=self.name,
            severity=self.severity,
            workflow=workflow_name,
            message=message,
            location=location,
        )


def _iter_steps(wf: dict[str, Any]) -> Iterator[tuple[str, int, dict[str, Any]]]:
    """Yield (job_name, step_index, step_dict) for every step in the workflow."""
    jobs = wf.get("jobs")
    if not isinstance(jobs, dict):
        return
    for job_name, job in jobs.items():
        if not isinstance(job, dict):
            continue
        for idx, step in enumerate(job.get("steps") or []):
            if isinstance(step, dict):
                yield str(job_name), idx, step


def _iter_uses(wf: dict[str, Any]) -> Iterator[tuple[str, str]]:
    """Yield (location, uses-string) for every action reference."""
    for job_name, idx, step in _iter_steps(wf):
        uses = step.get("uses")
        if isinstance(uses, str):
            yield f"{job_name}[{idx}]", uses


_SHA_PIN_RE = re.compile(r"^[0-9a-f]{40}$")


class UnpinnedUses(WorkflowAudit):
    """Actions must pin to a full commit SHA — tags and branches move."""

    def __init__(self) -> None:
        super().__init__(
            "unpinned-uses", "high",
            "action reference not pinned to a commit SHA",
        )

    def audit(self, wf: dict[str, Any], workflow_name: str) -> list[Finding]:
        findings: list[Finding] = []
        for location, uses in _iter_uses(wf):
            if uses.startswith("./") or uses.startswith("docker://"):
                continue  # local actions and docker images follow other rules
            ref = uses.partition("@")[2]
            if not ref or not _SHA_PIN_RE.match(ref):
                findings.append(self._finding(
                    workflow_name,
                    f"{uses!r} is not pinned to a full commit SHA — a moved tag "
                    "or branch silently swaps the executed code",
                    location,
                ))
        return findings


# Untrusted contexts that must never reach a shell unescaped (zizmor's list).
_UNTRUSTED_CONTEXT_RE = re.compile(
    r"\$\{\{\s*github\.(?:event\.(?:issue|pull_request|comment|review|head_commit)"
    r"[\w.]*|head_ref|ref\b)[^}]*\}\}"
)


class TemplateInjection(WorkflowAudit):
    """Untrusted ${{ github.* }} interpolation inside run: blocks."""

    def __init__(self) -> None:
        super().__init__(
            "template-injection", "high",
            "untrusted GitHub context interpolated into a shell script",
        )

    def audit(self, wf: dict[str, Any], workflow_name: str) -> list[Finding]:
        findings: list[Finding] = []
        for job_name, idx, step in _iter_steps(wf):
            run = step.get("run")
            if isinstance(run, str) and _UNTRUSTED_CONTEXT_RE.search(run):
                findings.append(self._finding(
                    workflow_name,
                    "github.event/head_ref context reaches a run: shell — attacker-controlled "
                    "PR titles/branches become shell code; pass through env: instead",
                    f"{job_name}[{idx}]",
                ))
        return findings


class ExcessivePermissions(WorkflowAudit):
    """write-all or absent permissions blocks over-privilege the token."""

    def __init__(self) -> None:
        super().__init__(
            "excessive-permissions", "medium",
            "GITHUB_TOKEN permissions not minimized",
        )

    def audit(self, wf: dict[str, Any], workflow_name: str) -> list[Finding]:
        findings: list[Finding] = []
        top = wf.get("permissions")
        if top is None:
            findings.append(self._finding(
                workflow_name,
                "no top-level permissions block — the token defaults to the "
                "repository's broadest setting",
            ))
        elif isinstance(top, str) and top == "write-all":
            findings.append(self._finding(
                workflow_name, "permissions: write-all grants every scope to every job"
            ))
        # Note: per-scope write permissions (id-token for OIDC signing,
        # packages for publishing) are legitimate when enumerated explicitly
        # — flagging them would punish exactly the minimization this audit
        # exists to encourage. Only blanket grants and absence are findings.
        return findings


class DangerousTriggers(WorkflowAudit):
    """pull_request_target / workflow_run run attacker-controlled code with secrets."""

    def __init__(self) -> None:
        super().__init__(
            "dangerous-triggers", "high",
            "trigger runs untrusted code in a privileged context",
        )

    def audit(self, wf: dict[str, Any], workflow_name: str) -> list[Finding]:
        # YAML parses the bare key `on` as boolean True (YAML 1.1) — the
        # cast reflects what the parser actually produces, not the nominal
        # str-keyed type the rest of the module assumes.
        loose = cast(dict[Any, Any], wf)
        triggers = loose.get("on") if "on" in loose else loose.get(True)
        findings: list[Finding] = []
        names: list[str] = []
        if isinstance(triggers, str):
            names = [triggers]
        elif isinstance(triggers, list):
            names = [str(t) for t in triggers]
        elif isinstance(triggers, dict):
            names = [str(k) for k in triggers]
        for dangerous in ("pull_request_target", "workflow_run"):
            if dangerous in names:
                findings.append(self._finding(
                    workflow_name,
                    f"{dangerous} trigger executes in a privileged context — "
                    "never check out or run untrusted PR code without gating",
                ))
        return findings


class SecretsInherit(WorkflowAudit):
    """secrets: inherit passes every secret to reusable workflows/callees."""

    def __init__(self) -> None:
        super().__init__(
            "secrets-inherit", "medium",
            "all secrets forwarded wholesale",
        )

    def audit(self, wf: dict[str, Any], workflow_name: str) -> list[Finding]:
        findings: list[Finding] = []
        jobs = wf.get("jobs")
        if not isinstance(jobs, dict):
            return findings
        for job_name, job in jobs.items():
            if isinstance(job, dict) and job.get("secrets") == "inherit":
                findings.append(self._finding(
                    workflow_name,
                    f"job {job_name!r} uses secrets: inherit — enumerate the "
                    "secrets actually needed instead",
                    str(job_name),
                ))
        return findings


class SelfHostedRunner(WorkflowAudit):
    """self-hosted runners persist state and network position between jobs."""

    def __init__(self) -> None:
        super().__init__(
            "self-hosted-runner", "medium",
            "job runs on a self-hosted runner",
        )

    def audit(self, wf: dict[str, Any], workflow_name: str) -> list[Finding]:
        findings: list[Finding] = []
        jobs = wf.get("jobs")
        if not isinstance(jobs, dict):
            return findings
        for job_name, job in jobs.items():
            if not isinstance(job, dict):
                continue
            runs_on = job.get("runs-on")
            values = runs_on if isinstance(runs_on, list) else [runs_on]
            if any(isinstance(v, str) and "self-hosted" in v for v in values):
                findings.append(self._finding(
                    workflow_name,
                    f"job {job_name!r} runs self-hosted — ephemeral runners do not "
                    "carry cache/process/network residue across builds",
                    str(job_name),
                ))
        return findings


class HardcodedContainerCredentials(WorkflowAudit):
    """Literal container registry credentials in the workflow file."""

    def __init__(self) -> None:
        super().__init__(
            "hardcoded-container-credentials", "high",
            "container credentials written as literals",
        )

    def audit(self, wf: dict[str, Any], workflow_name: str) -> list[Finding]:
        findings: list[Finding] = []
        jobs = wf.get("jobs")
        if not isinstance(jobs, dict):
            return findings
        for job_name, job in jobs.items():
            if not isinstance(job, dict):
                continue
            for section in ("container", "services"):
                containers: list[Any] = []
                value = job.get(section)
                if section == "container" and isinstance(value, dict):
                    containers = [value]
                elif section == "services" and isinstance(value, dict):
                    containers = [v for v in value.values() if isinstance(v, dict)]
                for container in containers:
                    creds = container.get("credentials")
                    if isinstance(creds, dict):
                        for key in ("username", "password"):
                            literal = creds.get(key)
                            if isinstance(literal, str) and not literal.startswith("${{"):
                                findings.append(self._finding(
                                    workflow_name,
                                    f"job {job_name!r} {section} has a literal {key} — "
                                    "use secrets, never inline credentials",
                                    str(job_name),
                                ))
        return findings


DEFAULT_AUDITS: list[WorkflowAudit] = [
    UnpinnedUses(),
    TemplateInjection(),
    ExcessivePermissions(),
    DangerousTriggers(),
    SecretsInherit(),
    SelfHostedRunner(),
    HardcodedContainerCredentials(),
]


@dataclass
class AuditReport:
    """Aggregated audit outcome over a workflows directory."""

    findings: list[Finding] = field(default_factory=list)
    files_scanned: int = 0
    files_failed: list[str] = field(default_factory=list)

    @property
    def high_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "high")

    def by_audit(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for f in self.findings:
            counts[f.audit] = counts.get(f.audit, 0) + 1
        return counts


def audit_workflow_file(path: Path, audits: list[WorkflowAudit] | None = None) -> list[Finding]:
    """Audit one workflow YAML file. Parse errors yield no findings — the
    caller records the file as failed separately."""
    audits = audits or DEFAULT_AUDITS
    data = yaml.safe_load(path.read_text(encoding="utf-8", errors="replace"))
    if not isinstance(data, dict):
        return []
    findings: list[Finding] = []
    for audit in audits:
        findings.extend(audit.audit(data, path.name))
    return findings


def audit_workflows(root: Path, audits: list[WorkflowAudit] | None = None) -> AuditReport:
    """Audit every workflow under ``root/.github/workflows``."""
    workflows_dir = Path(root) / ".github" / "workflows"
    report = AuditReport()
    if not workflows_dir.is_dir():
        return report
    for path in sorted(workflows_dir.glob("*.yml")) + sorted(workflows_dir.glob("*.yaml")):
        try:
            report.findings.extend(audit_workflow_file(path, audits))
            report.files_scanned += 1
        except (yaml.YAMLError, OSError, UnicodeDecodeError):
            report.files_failed.append(path.name)
    return report
