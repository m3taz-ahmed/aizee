#!/usr/bin/env python3
"""Tests for runtime/guardrules — mechanical banned-pattern enforcement."""
from __future__ import annotations

from pathlib import Path

from runtime.guardrules import (
    GuardConfig,
    format_report,
    scan_path,
    scan_python_source,
)
from runtime.guardrules.core import GuardReport


def rule_ids(violations):
    return {v.rule_id for v in violations}


# -- shell-true -----------------------------------------------------------------


def test_shell_true_flagged():
    src = "import subprocess\nsubprocess.run('ls', shell=True)\n"
    violations = scan_python_source(src, "m.py")
    assert "shell-true" in rule_ids(violations)


def test_shell_true_all_subprocess_funcs():
    for func in ("run", "call", "check_output", "check_call", "Popen"):
        src = f"import subprocess\nsubprocess.{func}('ls', shell=True)\n"
        assert "shell-true" in rule_ids(scan_python_source(src, "m.py")), func


def test_os_system_flagged():
    src = "import os\nos.system('ls')\n"
    violations = scan_python_source(src, "m.py")
    assert "shell-true" in rule_ids(violations)


def test_os_popen_flagged():
    src = "import os\nos.popen('ls')\n"
    assert "shell-true" in rule_ids(scan_python_source(src, "m.py"))


def test_shell_false_clean():
    src = "import subprocess\nsubprocess.run(['ls'], shell=False)\n"
    assert "shell-true" not in rule_ids(scan_python_source(src, "m.py"))


def test_shell_true_nonliteral_clean():
    src = "import subprocess\nsubprocess.run('ls', shell=use_shell)\n"
    assert "shell-true" not in rule_ids(scan_python_source(src, "m.py"))


def test_argv_list_clean():
    src = "import subprocess\nsubprocess.run(['ls', '-la'])\n"
    assert scan_python_source(src, "m.py") == []


def test_shell_allowlist_path_exempt():
    src = "import subprocess\nsubprocess.run('ls', shell=True)\n"
    config = GuardConfig(shell_allowlist=("proof/runner",))
    assert "shell-true" not in rule_ids(scan_python_source(src, "runtime/proof/runner.py", config))


def test_non_subprocess_shell_kwarg_flagged_only_for_subprocess():
    src = "def f(x):\n    return x\nf(shell=True)\n"
    assert "shell-true" not in rule_ids(scan_python_source(src, "m.py"))


# -- blanket-type-ignore ----------------------------------------------------------


def test_blanket_type_ignore_flagged():
    src = "x = call()  # type: ignore\n"
    violations = scan_python_source(src, "m.py")
    assert "blanket-type-ignore" in rule_ids(violations)


def test_scoped_type_ignore_clean():
    src = "x = call()  # type: ignore[assignment]\n"
    assert "blanket-type-ignore" not in rule_ids(scan_python_source(src, "m.py"))


def test_blanket_pyright_ignore_flagged():
    src = "x = call()  # pyright: ignore\n"
    assert "blanket-type-ignore" in rule_ids(scan_python_source(src, "m.py"))


def test_scoped_pyright_clean():
    src = "x = call()  # pyright: ignore[reportX]\n"
    assert "blanket-type-ignore" not in rule_ids(scan_python_source(src, "m.py"))


# -- weak-hash -----------------------------------------------------------------


def test_md5_flagged():
    src = "import hashlib\nhashlib.md5(b'x')\n"
    assert "weak-hash" in rule_ids(scan_python_source(src, "m.py"))


def test_sha1_flagged():
    src = "import hashlib\nhashlib.sha1(b'x')\n"
    assert "weak-hash" in rule_ids(scan_python_source(src, "m.py"))


def test_md5_usedforsecurity_clean():
    src = "import hashlib\nhashlib.md5(b'x', usedforsecurity=False)\n"
    assert "weak-hash" not in rule_ids(scan_python_source(src, "m.py"))


def test_sha256_clean():
    src = "import hashlib\nhashlib.sha256(b'x')\n"
    assert scan_python_source(src, "m.py") == []


# -- verify-false -----------------------------------------------------------------


def test_verify_false_flagged():
    src = "import requests\nrequests.get('https://x', verify=False)\n"
    assert "verify-false" in rule_ids(scan_python_source(src, "m.py"))


def test_verify_true_clean():
    src = "import requests\nrequests.get('https://x', verify=True)\n"
    assert "verify-false" not in rule_ids(scan_python_source(src, "m.py"))


def test_verify_allowlist_path_exempt():
    src = "import requests\nrequests.get('https://x', verify=False)\n"
    config = GuardConfig(verify_allowlist=("tools/web",))
    assert "verify-false" not in rule_ids(scan_python_source(src, "tools/web/probe.py", config))


# -- assert-in-prod -----------------------------------------------------------------


def test_assert_in_prod_flagged():
    src = "def f(x):\n    assert x is not None\n    return x\n"
    violations = scan_python_source(src, "runtime/module.py")
    assert "assert-in-prod" in rule_ids(violations)


def test_assert_in_tests_clean():
    src = "def test_x():\n    assert True\n"
    assert "assert-in-prod" not in rule_ids(scan_python_source(src, "tests/test_x.py"))


def test_assert_in_test_file_clean():
    src = "def test_x():\n    assert True\n"
    assert "assert-in-prod" not in rule_ids(scan_python_source(src, "test_module.py"))


# -- hardcoded-secret -----------------------------------------------------------------


def test_secret_literal_flagged():
    src = "KEY = 'sk-default-master-key'\n"
    config = GuardConfig(secret_literals=("sk-default-master-key",))
    assert "hardcoded-secret" in rule_ids(scan_python_source(src, "m.py", config))


def test_secret_absent_clean():
    src = "KEY = 'other-value'\n"
    config = GuardConfig(secret_literals=("sk-default-master-key",))
    assert "hardcoded-secret" not in rule_ids(scan_python_source(src, "m.py", config))


# -- waivers -----------------------------------------------------------------


def test_waiver_marks_violation():
    src = "# guard-waive:shell-true proof runner semantics\nimport subprocess\nsubprocess.run('ls', shell=True)\n"
    violations = scan_python_source(src, "m.py")
    v = next(v for v in violations if v.rule_id == "shell-true")
    assert v.waived


def test_waiver_wrong_rule_not_applied():
    src = "# guard-waive:weak-hash\nimport subprocess\nsubprocess.run('ls', shell=True)\n"
    violations = scan_python_source(src, "m.py")
    v = next(v for v in violations if v.rule_id == "shell-true")
    assert not v.waived


def test_waiver_outside_radius_not_applied():
    src = "# guard-waive:shell-true\nx = 1\ny = 2\nz = 3\nimport subprocess\nsubprocess.run('ls', shell=True)\n"
    violations = scan_python_source(src, "m.py")
    v = next(v for v in violations if v.rule_id == "shell-true")
    assert not v.waived


# -- report / tree scanning -----------------------------------------------------------------


def test_unparseable_python_scans_regex_rules_only():
    src = "# type: ignore\ndef broken(:\n"
    violations = scan_python_source(src, "m.py")
    assert "blanket-type-ignore" in rule_ids(violations)
    assert "shell-true" not in rule_ids(violations)


def test_report_passes_when_clean():
    report = GuardReport()
    assert report.passes
    assert report.active() == []


def test_report_counts_by_rule():
    src = "import subprocess\nsubprocess.run('a', shell=True)\nsubprocess.run('b', shell=True)\nimport hashlib\nhashlib.md5(b'x')\n"
    report = GuardReport()
    report.violations.extend(scan_python_source(src, "m.py"))
    counts = report.counts_by_rule()
    assert counts["shell-true"] == 2
    assert counts["weak-hash"] == 1
    assert not report.passes


def test_scan_path_directory(tmp_path: Path):
    (tmp_path / "a.py").write_text("import subprocess\nsubprocess.run('x', shell=True)\n", encoding="utf-8")
    sub = tmp_path / "__pycache__"
    sub.mkdir()
    (sub / "b.py").write_text("import subprocess\nsubprocess.run('x', shell=True)\n", encoding="utf-8")
    report = scan_path(tmp_path)
    assert report.files_scanned == 1
    assert len(report.violations) == 1


def test_scan_path_single_file(tmp_path: Path):
    target = tmp_path / "one.py"
    target.write_text("import hashlib\nhashlib.md5(b'x')\n", encoding="utf-8")
    report = scan_path(target)
    assert report.files_scanned == 1


def test_scan_path_unreadable_skipped(tmp_path: Path, monkeypatch):
    target = tmp_path / "bad.py"
    target.write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(Path, "read_text", lambda *a, **k: (_ for _ in ()).throw(OSError("denied")))
    report = scan_path(target)
    assert report.files_scanned == 0


def test_scan_path_display_relative(tmp_path: Path):
    proj = tmp_path / "proj"
    proj.mkdir()
    pkg = proj / "pkg"
    pkg.mkdir()
    (pkg / "a.py").write_text("import hashlib\nhashlib.md5(b'x')\n", encoding="utf-8")
    report = scan_path(pkg, project_root=proj)
    assert report.violations[0].path == str(Path("pkg") / "a.py")


def test_scan_path_display_fallback(tmp_path: Path):
    target = tmp_path / "a.py"
    target.write_text("import hashlib\nhashlib.md5(b'x')\n", encoding="utf-8")
    report = scan_path(target, project_root=tmp_path / "other")
    assert "a.py" in report.violations[0].path


def test_format_report_smoke(tmp_path: Path):
    (tmp_path / "a.py").write_text("import subprocess\nsubprocess.run('x', shell=True)\n", encoding="utf-8")
    report = scan_path(tmp_path)
    text = format_report(report)
    assert "guard gate: FAIL" in text
    assert "shell-true" in text
    assert "active by rule" in text


def test_format_report_pass():
    report = GuardReport(files_scanned=3)
    text = format_report(report)
    assert "guard gate: PASS" in text
    assert "active by rule" not in text


def test_md5_with_other_keyword_backedge():
    src = "import hashlib\nhashlib.md5(b'x', usedforsecurity=True)\n"
    assert "weak-hash" in rule_ids(scan_python_source(src, "m.py"))


def test_os_system_evidence_names_os():
    src = "import os\nos.system('ls')\n"
    violations = scan_python_source(src, "m.py")
    v = next(v for v in violations if v.rule_id == "shell-true")
    assert "os.system" in v.evidence
