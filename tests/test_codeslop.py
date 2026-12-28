#!/usr/bin/env python3
"""Tests for runtime/codeslop — the AI-slop detector for code and prose."""
from __future__ import annotations

from pathlib import Path

from runtime.codeslop import (
    format_report,
    scan_markdown_source,
    scan_path,
    scan_python_source,
)
from runtime.codeslop.detector import scan_prose_lines, translating_comments
from runtime.codeslop.models import SlopReport, SlopTier
from runtime.codeslop.scanner import iter_scan_files, waivers_near


def rule_ids(findings):
    return {f.rule_id for f in findings}


# ---------------------------------------------------------------------------
# AST floor rules
# ---------------------------------------------------------------------------


def test_bare_except_is_floor():
    src = "try:\n    x()\nexcept:\n    pass\n"
    findings = scan_python_source(src, "m.py")
    f = next(f for f in findings if f.rule_id == "bare-except")
    assert f.tier is SlopTier.FLOOR


def test_except_pass_is_floor():
    src = "try:\n    x()\nexcept ValueError:\n    pass\n"
    findings = scan_python_source(src, "m.py")
    assert "except-pass" in rule_ids(findings)


def test_except_silent_none_is_floor():
    src = "try:\n    x()\nexcept Exception:\n    result = None\n"
    findings = scan_python_source(src, "m.py")
    assert "except-silent-none" in rule_ids(findings)


def test_except_silent_none_needs_single_none_assign():
    src = "try:\n    x()\nexcept Exception:\n    result = None\n    log()\n"
    findings = scan_python_source(src, "m.py")
    assert "except-silent-none" not in rule_ids(findings)


def test_except_non_none_assign_not_flagged():
    src = "try:\n    x()\nexcept Exception:\n    result = 0\n"
    findings = scan_python_source(src, "m.py")
    assert "except-silent-none" not in rule_ids(findings)


def test_except_non_assign_body_not_flagged():
    src = "try:\n    x()\nexcept Exception:\n    cleanup()\n"
    findings = scan_python_source(src, "m.py")
    assert "except-silent-none" not in rule_ids(findings)
    assert "except-pass" not in rule_ids(findings)


def test_log_reraise_wrapper_is_reflex():
    src = (
        "try:\n    x()\nexcept Exception:\n"
        "    log.error('boom')\n    raise\n"
    )
    findings = scan_python_source(src, "m.py")
    f = next(f for f in findings if f.rule_id == "log-reraise-wrapper")
    assert f.tier is SlopTier.REFLEX


def test_log_reraise_needs_bare_raise():
    src = (
        "try:\n    x()\nexcept Exception as exc:\n"
        "    log.error('boom')\n    raise ValueError('x') from exc\n"
    )
    findings = scan_python_source(src, "m.py")
    assert "log-reraise-wrapper" not in rule_ids(findings)


def test_log_reraise_needs_two_statements():
    src = (
        "try:\n    x()\nexcept Exception:\n"
        "    log.error('boom')\n    metrics()\n    raise\n"
    )
    findings = scan_python_source(src, "m.py")
    assert "log-reraise-wrapper" not in rule_ids(findings)


def test_log_reraise_needs_log_call_first():
    src = "try:\n    x()\nexcept Exception:\n    counter += 1\n    raise\n"
    findings = scan_python_source(src, "m.py")
    assert "log_reraise" not in rule_ids(findings)


def test_specific_handler_not_flagged():
    src = (
        "try:\n    x()\nexcept RateLimitError as exc:\n"
        "    raise OPPLANFailed('x') from exc\n"
    )
    findings = scan_python_source(src, "m.py")
    assert not findings or "except" not in " ".join(rule_ids(findings))


# ---------------------------------------------------------------------------
# Function rules
# ---------------------------------------------------------------------------


def test_mutable_default_list_is_floor():
    src = "def f(items=[]):\n    return items\n"
    findings = scan_python_source(src, "m.py")
    f = next(f for f in findings if f.rule_id == "mutable-default")
    assert f.tier is SlopTier.FLOOR


def test_mutable_default_dict_constructor():
    src = "def f(cfg=dict()):\n    return cfg\n"
    findings = scan_python_source(src, "m.py")
    assert "mutable-default" in rule_ids(findings)


def test_mutable_default_kw_default():
    src = "def f(*, items=[]):\n    return items\n"
    findings = scan_python_source(src, "m.py")
    assert "mutable-default" in rule_ids(findings)


def test_immutable_default_clean():
    src = "def f(items=None):\n    return items or []\n"
    findings = scan_python_source(src, "m.py")
    assert "mutable-default" not in rule_ids(findings)


def test_async_function_mutable_default():
    src = "async def f(items={}):\n    return items\n"
    findings = scan_python_source(src, "m.py")
    assert "mutable-default" in rule_ids(findings)


def test_speculative_kwargs_flagged():
    src = "def f(x, **kwargs):\n    return x\n"
    findings = scan_python_source(src, "m.py")
    assert "speculative-kwargs" in rule_ids(findings)


def test_used_kwargs_clean():
    src = "def f(x, **kwargs):\n    return kwargs.get('y', x)\n"
    findings = scan_python_source(src, "m.py")
    assert "speculative-kwargs" not in rule_ids(findings)


def test_kwargs_attr_access_counts_as_use():
    src = "def f(x, **kwargs):\n    return kwargs.items()\n"
    findings = scan_python_source(src, "m.py")
    assert "speculative-kwargs" not in rule_ids(findings)


def test_vague_test_names():
    for name in ("test_works", "test_happy_path", "test_basic", "test_basic_functionality"):
        src = f"def {name}():\n    assert True\n"
        findings = scan_python_source(src, "tests/test_x.py")
        assert "vague-test-name" in rule_ids(findings), name


def test_descriptive_test_name_clean():
    src = "def test_kerberoast_rejects_realm_outside_scope():\n    assert True\n"
    findings = scan_python_source(src, "tests/test_x.py")
    assert "vague-test-name" not in rule_ids(findings)


# ---------------------------------------------------------------------------
# Imports / statements
# ---------------------------------------------------------------------------


def test_wildcard_import_is_floor():
    src = "from os import *\n"
    findings = scan_python_source(src, "m.py")
    f = next(f for f in findings if f.rule_id == "wildcard-import")
    assert f.tier is SlopTier.FLOOR


def test_explicit_import_clean():
    src = "from os import getcwd\n"
    findings = scan_python_source(src, "m.py")
    assert "wildcard-import" not in rule_ids(findings)


def test_boolean_return_ladder():
    src = "def f(x):\n    if x:\n        return True\n    else:\n        return False\n"
    findings = scan_python_source(src, "m.py")
    assert "boolean-return-ladder" in rule_ids(findings)


def test_boolean_return_direct_clean():
    src = "def f(x):\n    return bool(x)\n"
    findings = scan_python_source(src, "m.py")
    assert "boolean-return-ladder" not in rule_ids(findings)


def test_suppressed_return_is_floor():
    src = "_ = compute_value()\n"
    findings = scan_python_source(src, "m.py")
    f = next(f for f in findings if f.rule_id == "suppressed-return")
    assert f.tier is SlopTier.FLOOR


def test_underscore_non_call_clean():
    src = "_ = 5\n"
    findings = scan_python_source(src, "m.py")
    assert "suppressed-return" not in rule_ids(findings)


def test_vague_variable_from_call():
    src = "result = fetch_rows()\n"
    findings = scan_python_source(src, "m.py")
    assert "vague-variable" in rule_ids(findings)


def test_vague_variable_non_call_clean():
    src = "result = 42\n"
    findings = scan_python_source(src, "m.py")
    assert "vague-variable" not in rule_ids(findings)


def test_named_variable_clean():
    src = "host_rows = fetch_rows()\n"
    findings = scan_python_source(src, "m.py")
    assert "vague-variable" not in rule_ids(findings)


def test_assert_mock_shape_flagged():
    src = "def test_x():\n    db.assert_called_with('INSERT')\n"
    findings = scan_python_source(src, "tests/test_x.py")
    assert "assert-mock-shape" in rule_ids(findings)


def test_plain_call_not_mock_shape():
    src = "def test_x():\n    db.execute('INSERT')\n"
    findings = scan_python_source(src, "tests/test_x.py")
    assert "assert-mock-shape" not in rule_ids(findings)


# ---------------------------------------------------------------------------
# Prose rules
# ---------------------------------------------------------------------------


def test_emdash_salad():
    hits = scan_prose_lines([(1, "a — b — c — d")])
    assert hits[0].rule_id == "em-dash-salad"


def test_two_emdashes_clean():
    hits = scan_prose_lines([(1, "a — b — c")])
    assert not hits


def test_flag_words():
    for word in ("leverage", "robustly", "seamlessly", "comprehensively"):
        hits = scan_prose_lines([(1, f"we {word} the pipeline")])
        assert hits and hits[0].rule_id == "flag-words", word


def test_this_module_provides():
    hits = scan_prose_lines([(1, "This module provides utilities for parsing")])
    assert hits[0].rule_id == "this-module-provides"


def test_optimal_performance_ending():
    hits = scan_prose_lines([(1, "batching writes, ensuring optimal performance")])
    assert hits[0].rule_id == "optimal-performance-ending"


def test_empty_lines_skipped():
    hits = scan_prose_lines([(1, ""), (2, "   ")])
    assert hits == []


def test_translating_comment_detected():
    src = "# increment the counter\ncounter += 1\n"
    hits = translating_comments(src)
    assert hits and hits[0].rule_id == "translating-comment"


def test_translating_comment_semantic_exempt():
    src = "# workaround: upstream bug — increment counter\ncounter += 1\n"
    hits = translating_comments(src)
    assert not hits


def test_translating_comment_single_word_ignored():
    src = "# increment\ncounter += 1\n"
    hits = translating_comments(src)
    assert not hits


def test_translating_comment_no_following_line():
    src = "# trailing comment at eof\n"
    hits = translating_comments(src)
    assert not hits


def test_translating_comment_unparseable():
    hits = translating_comments("def broken(:\n")
    assert hits == []


def test_translating_comment_real_semantics_exempt():
    src = "# tokens expire after 3600 seconds\nttl = 3600\n"
    hits = translating_comments(src)
    assert not hits


# ---------------------------------------------------------------------------
# Waivers
# ---------------------------------------------------------------------------


def test_waiver_marks_reflex_finding():
    src = "# slop-waive:vague-test-name legacy suite rename pending\ndef test_works():\n    assert True\n"
    findings = scan_python_source(src, "tests/test_x.py")
    f = next(f for f in findings if f.rule_id == "vague-test-name")
    assert f.waived


def test_waiver_does_not_apply_to_floor():
    src = "try:\n    x()\n# slop-waive:except-pass wishful thinking\nexcept ValueError:\n    pass\n"
    findings = scan_python_source(src, "m.py")
    f = next(f for f in findings if f.rule_id == "except-pass")
    assert not f.waived  # FLOOR is never waivable


def test_waiver_above_try_covers_handler_within_radius():
    src = "# slop-waive:except-pass reason\ntry:\n    x()\nexcept ValueError:\n    pass\n"
    findings = scan_python_source(src, "m.py")
    f = next(f for f in findings if f.rule_id == "except-pass")
    assert not f.waived  # 3 lines above the handler — outside radius 2


def test_waiver_wrong_rule_not_applied():
    src = "try:\n    x()\n# slop-waive:other-rule\nexcept ValueError:\n    pass\n"
    findings = scan_python_source(src, "m.py")
    f = next(f for f in findings if f.rule_id == "except-pass")
    assert not f.waived


def test_waivers_near_radius():
    waivers = {5: {"rule-a"}}
    assert "rule-a" in waivers_near(waivers, 7)
    assert "rule-a" not in waivers_near(waivers, 9)
    assert "rule-a" in waivers_near(waivers, 5)


def test_waivers_near_floor_line():
    waivers = {1: {"rule-a"}}
    assert "rule-a" in waivers_near(waivers, 1)


# ---------------------------------------------------------------------------
# print-in-prod
# ---------------------------------------------------------------------------


def test_print_in_runtime_flagged():
    src = "print('hello')\n"
    findings = scan_python_source(src, "runtime/module.py")
    assert "print-in-prod" in rule_ids(findings)


def test_print_in_scripts_clean():
    src = "print('hello')\n"
    findings = scan_python_source(src, "scripts/tool.py")
    assert "print-in-prod" not in rule_ids(findings)


def test_print_absent_clean():
    src = "x = 1\n"
    findings = scan_python_source(src, "runtime/module.py")
    assert "print-in-prod" not in rule_ids(findings)


# ---------------------------------------------------------------------------
# Scanner file/tree level
# ---------------------------------------------------------------------------


def test_unparseable_python_no_findings():
    findings = scan_python_source("def broken(:\n", "m.py")
    assert findings == []


def test_docstring_prose_scanned():
    src = '"""This module provides utilities for parsing."""\nx = 1\n'
    findings = scan_python_source(src, "m.py")
    assert "this-module-provides" in rule_ids(findings)


def test_function_docstring_scanned():
    src = 'def f():\n    """we leverage the pipeline — a — b — c."""\n    return 1\n'
    findings = scan_python_source(src, "m.py")
    assert "flag-words" in rule_ids(findings)
    assert "em-dash-salad" in rule_ids(findings)


def test_markdown_prose_scanned():
    findings = scan_markdown_source("# Title\n\nwe leverage x for robust handling\n", "doc.md")
    assert "flag-words" in rule_ids(findings)


def test_markdown_tables_and_code_fences_skipped():
    findings = scan_markdown_source("```\nleverage leverage leverage\n```\n| leverage |\n", "doc.md")
    assert findings == []


def test_scan_path_directory(tmp_path: Path):
    (tmp_path / "a.py").write_text("_ = call()\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("plain prose here\n", encoding="utf-8")
    (tmp_path / "c.txt").write_text("ignored\n", encoding="utf-8")
    sub = tmp_path / "__pycache__"
    sub.mkdir()
    (sub / "d.py").write_text("_ = call()\n", encoding="utf-8")
    report = scan_path(tmp_path)
    assert report.files_scanned == 2
    assert any(f.rule_id == "suppressed-return" for f in report.findings)
    assert not any("d.py" in f.path for f in report.findings)


def test_scan_path_single_file(tmp_path: Path):
    target = tmp_path / "one.py"
    target.write_text("_ = call()\n", encoding="utf-8")
    report = scan_path(target)
    assert report.files_scanned == 1


def test_scan_path_unreadable_counts_skipped(tmp_path: Path, monkeypatch):
    target = tmp_path / "bad.py"
    target.write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(Path, "read_text", lambda *a, **k: (_ for _ in ()).throw(OSError("denied")))
    report = scan_path(target)
    assert report.files_skipped == 1
    assert report.files_scanned == 0


def test_scan_path_display_relative_to_project_root(tmp_path: Path):
    proj = tmp_path / "proj"
    proj.mkdir()
    target = proj / "pkg"
    target.mkdir()
    (target / "a.py").write_text("_ = call()\n", encoding="utf-8")
    report = scan_path(target, project_root=proj)
    assert report.findings[0].path == str(Path("pkg") / "a.py")


def test_scan_path_display_fallback_outside_root(tmp_path: Path):
    target = tmp_path / "a.py"
    target.write_text("_ = call()\n", encoding="utf-8")
    report = scan_path(target, project_root=tmp_path / "other")
    assert "a.py" in report.findings[0].path


def test_iter_scan_files_counts_nontext(tmp_path: Path):
    (tmp_path / "a.bin").write_bytes(b"\x00")
    (tmp_path / "b.py").write_text("x = 1\n", encoding="utf-8")
    files, skipped = iter_scan_files(tmp_path)
    assert len(files) == 1
    assert skipped == 1


# ---------------------------------------------------------------------------
# Report model
# ---------------------------------------------------------------------------


def test_report_floor_gate():
    report = SlopReport()
    assert report.passes_floor
    src = "try:\n    x()\nexcept:\n    pass\n"
    report.findings.extend(scan_python_source(src, "m.py"))
    assert not report.passes_floor
    assert report.floor_violations


def test_report_waived_excluded_from_active():
    report = SlopReport()
    src = "# slop-waive:vague-test-name legacy\ndef test_works():\n    assert True\n"
    report.findings.extend(scan_python_source(src, "tests/test_x.py"))
    assert report.active() == []
    assert any(f.waived for f in report.findings)


def test_report_counts_by_tier():
    report = SlopReport()
    report.findings.extend(scan_python_source("try:\n    x()\nexcept:\n    pass\n", "m.py"))
    report.findings.extend(scan_python_source("def test_works():\n    pass\n", "t.py"))
    counts = report.counts_by_tier()
    assert counts["floor"] >= 1
    assert counts["reflex"] >= 1


def test_report_active_filter_by_tier():
    report = SlopReport()
    report.findings.extend(scan_python_source("try:\n    x()\nexcept:\n    pass\n", "m.py"))
    assert report.active(SlopTier.REFLEX) == []
    assert report.active(SlopTier.FLOOR)


def test_format_report_smoke():
    report = scan_path_fixture()
    text = format_report(report)
    assert "floor gate:" in text
    assert "scanned" in text


def scan_path_fixture() -> SlopReport:
    report = SlopReport()
    report.findings.extend(scan_python_source("try:\n    x()\nexcept:\n    pass\n", "m.py"))
    report.files_scanned = 1
    return report


def test_format_report_pass():
    report = SlopReport(files_scanned=1)
    text = format_report(report)
    assert "floor gate: PASS" in text

# ---------------------------------------------------------------------------
# Coverage edge cases
# ---------------------------------------------------------------------------


def test_comment_all_stopwords_skipped():
    src = "# the and for\nx = 1\n"
    hits = translating_comments(src)
    assert not hits


def test_comment_followed_by_blank_lines():
    src = "# increment the counter\n\n\ncounter += 1\n"
    hits = translating_comments(src)
    assert hits and hits[0].rule_id == "translating-comment"


def test_comment_followed_by_symbol_only_line():
    src = "# increment the counter\nx = 1\n"
    hits = translating_comments(src)
    assert not hits  # 'x' is too short to be a code token — no overlap possible


def test_log_reraise_via_bare_name():
    src = "try:\n    x()\nexcept Exception:\n    error('boom')\n    raise\n"
    findings = scan_python_source(src, "m.py")
    assert "log-reraise-wrapper" in rule_ids(findings)


def test_non_matching_if_not_flagged():
    src = "def f(x):\n    if x:\n        print(x)\n    return x\n"
    findings = scan_python_source(src, "scripts/m.py")
    assert "boolean-return-ladder" not in rule_ids(findings)


def test_if_returning_non_bool_not_flagged():
    src = "def f(x):\n    if x:\n        return 1\n    else:\n        return 2\n"
    findings = scan_python_source(src, "m.py")
    assert "boolean-return-ladder" not in rule_ids(findings)


def test_codeslop_error_instantiation():
    from runtime.codeslop.models import CodeSlopError
    err = CodeSlopError("TEST_CODE", "message here", context={"k": 1})
    assert err.error_code == "TEST_CODE"
    assert "message here" in str(err)


def test_comment_lines_unparseable():
    from runtime.codeslop.scanner import _comment_lines
    assert _comment_lines("def broken(:\n") == []


def test_print_inside_string_not_flagged_but_real_line_is():
    src = "template = 'use print( for debugging'\nx = 1\nprint('actual')\n"
    findings = scan_python_source(src, "runtime/module.py")
    flagged_lines = [f.line for f in findings if f.rule_id == "print-in-prod"]
    assert flagged_lines == [3]


def test_scan_path_plain_subdirectory(tmp_path: Path):
    sub = tmp_path / "pkg"
    sub.mkdir()
    (sub / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("plain\n", encoding="utf-8")
    report = scan_path(tmp_path)
    assert report.files_scanned == 2


def test_scan_path_mixed_py_and_md(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("we leverage x\n", encoding="utf-8")
    report = scan_path(tmp_path)
    assert any(f.path.endswith("b.md") for f in report.findings)


def test_translating_comment_no_overlap():
    src = "# reset the connection pool entirely\ncounter += 1\n"
    hits = translating_comments(src)
    assert not hits


def test_log_reraise_non_name_non_attribute_call():
    src = "try:\n    x()\nexcept Exception:\n    loggers[0]('boom')\n    raise\n"
    findings = scan_python_source(src, "m.py")
    assert "log-reraise-wrapper" not in rule_ids(findings)


def test_scan_path_single_nonpy_file(tmp_path: Path):
    target = tmp_path / "note.txt"
    target.write_text("x = 1\n", encoding="utf-8")
    report = scan_path(target)
    assert report.files_scanned == 1
    assert report.findings == []
