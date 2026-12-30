"""Tests for zizmor-style GitHub Actions workflow auditing."""

from __future__ import annotations

from pathlib import Path

from runtime.workflow_audit import (
    DEFAULT_AUDITS,
    DangerousTriggers,
    ExcessivePermissions,
    HardcodedContainerCredentials,
    SecretsInherit,
    SelfHostedRunner,
    TemplateInjection,
    UnpinnedUses,
    audit_workflow_file,
    audit_workflows,
)

_SHA = "a" * 40


def _write_workflow(root: Path, name: str, body: str) -> Path:
    wf_dir = root / ".github" / "workflows"
    wf_dir.mkdir(parents=True, exist_ok=True)
    path = wf_dir / name
    path.write_text(body, encoding="utf-8")
    return path


def test_unpinned_uses_flagged(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "ci.yml", f"""
jobs:
  build:
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@{_SHA}
""")
    findings = audit_workflow_file(path, [UnpinnedUses()])
    assert len(findings) == 1
    assert "checkout" in findings[0].message
    assert findings[0].audit == "unpinned-uses"


def test_sha_pinned_and_local_actions_clean(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "ci.yml", f"""
jobs:
  build:
    steps:
      - uses: actions/checkout@{_SHA}
      - uses: ./local/action
      - uses: docker://alpine:3
""")
    assert audit_workflow_file(path, [UnpinnedUses()]) == []


def test_template_injection_in_run(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "pr.yml", """
jobs:
  triage:
    steps:
      - run: echo "${{ github.event.pull_request.title }}"
      - run: echo "safe static string"
""")
    findings = audit_workflow_file(path, [TemplateInjection()])
    assert len(findings) == 1
    assert "env:" in findings[0].message


def test_template_injection_head_ref(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "pr.yml", """
jobs:
  triage:
    steps:
      - run: git checkout ${{github.head_ref}}
""")
    assert len(audit_workflow_file(path, [TemplateInjection()])) == 1


def test_excessive_permissions_write_all(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "ci.yml", """
permissions: write-all
jobs: {}
""")
    findings = audit_workflow_file(path, [ExcessivePermissions()])
    assert any("write-all" in f.message for f in findings)


def test_excessive_permissions_absent(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "ci.yml", """
jobs: {}
""")
    findings = audit_workflow_file(path, [ExcessivePermissions()])
    assert any("no top-level permissions" in f.message for f in findings)


def test_minimal_permissions_clean(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "ci.yml", """
permissions:
  contents: read
jobs: {}
""")
    assert audit_workflow_file(path, [ExcessivePermissions()]) == []


def test_dangerous_triggers(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "target.yml", """
on: pull_request_target
jobs: {}
""")
    findings = audit_workflow_file(path, [DangerousTriggers()])
    assert len(findings) == 1
    assert "privileged" in findings[0].message


def test_dangerous_triggers_dict_form(tmp_path: Path) -> None:
    # YAML 1.1 parses bare `on` as boolean True — the auditor must cope.
    path = _write_workflow(tmp_path, "wr.yml", """
on:
  workflow_run:
    workflows: [ci]
jobs: {}
""")
    findings = audit_workflow_file(path, [DangerousTriggers()])
    assert len(findings) == 1


def test_push_trigger_clean(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "ci.yml", """
on: [push]
jobs: {}
""")
    assert audit_workflow_file(path, [DangerousTriggers()]) == []


def test_secrets_inherit(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "reusable.yml", """
jobs:
  call:
    uses: org/repo/.github/workflows/x.yml@main
    secrets: inherit
""")
    findings = audit_workflow_file(path, [SecretsInherit()])
    assert len(findings) == 1


def test_self_hosted_runner(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "ci.yml", """
jobs:
  build:
    runs-on: [self-hosted, linux]
""")
    assert len(audit_workflow_file(path, [SelfHostedRunner()])) == 1


def test_github_hosted_clean(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "ci.yml", """
jobs:
  build:
    runs-on: ubuntu-latest
""")
    assert audit_workflow_file(path, [SelfHostedRunner()]) == []


def test_hardcoded_container_credentials(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "deploy.yml", """
jobs:
  deploy:
    container:
      image: alpine
      credentials:
        username: literal-user
        password: hunter2
""")
    findings = audit_workflow_file(path, [HardcodedContainerCredentials()])
    assert len(findings) == 2  # username + password


def test_secret_reference_credentials_clean(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "deploy.yml", """
jobs:
  deploy:
    container:
      image: alpine
      credentials:
        username: ${{ secrets.REGISTRY_USER }}
        password: ${{ secrets.REGISTRY_PASS }}
""")
    assert audit_workflow_file(path, [HardcodedContainerCredentials()]) == []


def test_audit_workflows_aggregation(tmp_path: Path) -> None:
    _write_workflow(tmp_path, "bad.yml", """
on: pull_request_target
jobs:
  build:
    runs-on: self-hosted
    steps:
      - uses: actions/checkout@v4
""")
    report = audit_workflows(tmp_path)
    assert report.files_scanned == 1
    names = {f.audit for f in report.findings}
    assert "unpinned-uses" in names
    assert "dangerous-triggers" in names
    assert "self-hosted-runner" in names
    assert report.high_count >= 2
    by_audit = report.by_audit()
    assert by_audit["unpinned-uses"] == 1


def test_audit_workflows_missing_dir(tmp_path: Path) -> None:
    report = audit_workflows(tmp_path)
    assert report.files_scanned == 0
    assert report.findings == []


def test_malformed_workflow_recorded_failed(tmp_path: Path) -> None:
    _write_workflow(tmp_path, "broken.yml", "jobs: [unclosed: {")
    report = audit_workflows(tmp_path)
    assert "broken.yml" in report.files_failed


def test_non_dict_workflow_yields_no_findings(tmp_path: Path) -> None:
    path = _write_workflow(tmp_path, "scalar.yml", "just a string")
    assert audit_workflow_file(path) == []


def test_default_audits_cover_the_adopted_subset() -> None:
    names = {a.name for a in DEFAULT_AUDITS}
    assert names == {
        "unpinned-uses", "template-injection", "excessive-permissions",
        "dangerous-triggers", "secrets-inherit", "self-hosted-runner",
        "hardcoded-container-credentials",
    }

# -- Edge-branch coverage: malformed/missing structures must yield no findings ----


def test_iter_steps_non_dict_jobs() -> None:
    audit = UnpinnedUses()
    assert audit.audit({"jobs": "not-a-dict"}, "w") == []


def test_iter_steps_non_dict_job_and_step() -> None:
    audit = UnpinnedUses()
    wf = {"jobs": {"build": "not-a-dict", "real": {"steps": ["not-a-dict", {"uses": "x/y@v1"}]}}}
    findings = audit.audit(wf, "w")
    assert len(findings) == 1  # only the valid step's unpinned ref


def test_iter_steps_none_steps() -> None:
    audit = UnpinnedUses()
    assert audit.audit({"jobs": {"j": {"steps": None}}}, "w") == []


def test_iter_uses_non_string_uses() -> None:
    audit = UnpinnedUses()
    wf = {"jobs": {"j": {"steps": [{"uses": 42}, {"uses": "x/y@" + _SHA}]}}}
    assert audit.audit(wf, "w") == []  # pinned sha fine, non-str uses skipped


def test_dangerous_triggers_string_and_list_form() -> None:
    audit = DangerousTriggers()
    assert len(audit.audit({"on": "pull_request_target"}, "w")) == 1
    assert len(audit.audit({"on": ["push", "workflow_run"]}, "w")) == 1
    assert audit.audit({"on": ["push"]}, "w") == []


def test_secrets_inherit_non_dict_jobs() -> None:
    assert SecretsInherit().audit({"jobs": None}, "w") == []


def test_self_hosted_non_dict_jobs_and_jobs() -> None:
    audit = SelfHostedRunner()
    assert audit.audit({"jobs": []}, "w") == []
    assert audit.audit({"jobs": {"j": "not-a-dict"}}, "w") == []


def test_container_creds_non_dict_shapes() -> None:
    audit = HardcodedContainerCredentials()
    assert audit.audit({"jobs": None}, "w") == []
    assert audit.audit({"jobs": {"j": "nope"}}, "w") == []
    wf = {"jobs": {"j": {"services": {"db": "not-a-dict"}}}}
    assert audit.audit(wf, "w") == []
    wf2 = {"jobs": {"j": {"container": {"credentials": "literal-string"}}}}
    assert audit.audit(wf2, "w") == []

def test_dangerous_triggers_nonstandard_type() -> None:
    # triggers that are neither str/list/dict (None, int) fall through to
    # the scan with an empty name list — nothing to flag, never a crash.
    audit = DangerousTriggers()
    assert audit.audit({'on': None}, 'w') == []
    assert audit.audit({'on': 42}, 'w') == []
    assert audit.audit({}, 'w') == []  # no 'on' key at all

