"""Tests for runtime.skill_host_compat — foreign-harness lint for skills."""

from __future__ import annotations

from pathlib import Path

import pytest

from runtime.skill_host_compat import CompatFinding, scan_skills, scan_text


def _skill(text: str) -> str:
    return f"---\nname: s\ndescription: d\n---\n{text}"


# --- scan_text -------------------------------------------------------------


def test_clean_skill_no_findings() -> None:
    assert scan_text(_skill("Use aizee run to do the thing."), "s") == []


@pytest.mark.parametrize(
    "body,rule",
    [
        ("read `.claude/settings.json`", "harness:claude"),
        ("see ~/.claude dir", "harness:claude"),
        ("put it in CLAUDE.md", "harness:claude"),
        ("call mcp__github__create_issue", "harness:claude"),
        ("write to .cursor/rules", "harness:cursor"),
        ("rename to file.mdc", "harness:cursor"),
        ("check .codex/config", "harness:codex"),
        ("edit CODEX.md", "harness:codex"),
        ("use $ARGUMENTS here", "harness:claude"),
        ("check .gemini/settings", "harness:gemini"),
        ("look at GEMINI.md", "harness:gemini"),
        ("windsurf keeps .windsurf/ dir", "harness:windsurf"),
    ],
)
def test_body_markers(body: str, rule: str) -> None:
    findings = scan_text(_skill(body), "s")
    assert findings and findings[0].rule == rule
    assert findings[0].level == "warning"
    assert findings[0].line == 1


def test_foreign_frontmatter_keys() -> None:
    text = "---\nname: s\ntools: Read\nmodel: opus\n---\nbody"
    findings = scan_text(text, "s")
    rules = {f.rule for f in findings}
    msgs = [f.message for f in findings]
    assert rules == {"foreign-frontmatter"}
    assert all(f.level == "error" for f in findings)
    assert any("'tools'" in m for m in msgs) and any("'model'" in m for m in msgs)


def test_known_frontmatter_keys_ok() -> None:
    text = (
        "---\nname: s\ndescription: d\ntriggers: [a]\ninvoke: user\n"
        "metadata: {argument-hint: x}\n---\nbody"
    )
    assert scan_text(text, "s") == []


def test_frontmatter_body_markers_ignored() -> None:
    # markers inside frontmatter are not body findings
    text = "---\nname: s\ndescription: mentions CLAUDE.md\n---\nclean"
    assert scan_text(text, "s") == []


def test_bad_yaml_tolerated() -> None:
    text = "---\n{broken\n---\nstill scans .claude/ body\n"
    findings = scan_text(text, "s")
    assert [f.rule for f in findings] == ["harness:claude"]


def test_no_frontmatter_scans_from_line1() -> None:
    findings = scan_text("reference .codex/ here", "s")
    assert findings[0].rule == "harness:codex"


def test_non_dict_frontmatter_skips_key_check() -> None:
    text = "---\n- a\n- b\n---\nbody mentions .claude/x"
    findings = scan_text(text, "s")
    assert [f.rule for f in findings] == ["harness:claude"]


def test_fm_like_lines_in_body_skipped() -> None:
    text = _skill("name: mentions CLAUDE.md here\ndescription: .cursor/x\nreal line")
    assert scan_text(text, "s") == []


def test_finding_excerpt_truncated() -> None:
    f = CompatFinding("s", "warning", "r", "m", 1, "x" * 200).to_dict()
    assert len(f["excerpt"]) == 120


def test_finding_to_dict_shape() -> None:
    f = scan_text(_skill("see .cursor/x"), "nm")[0]
    d = f.to_dict()
    assert d["skill"] == "nm" and d["level"] == "warning" and d["line"] == 1


# --- scan_skills -----------------------------------------------------------


def test_scan_skills_mixed(tmp_path: Path) -> None:
    skills = tmp_path / "skills"
    skills.mkdir()
    (skills / "clean.md").write_text(_skill("fine"), encoding="utf-8")
    d = skills / "dirskill"
    d.mkdir()
    (d / "SKILL.md").write_text(_skill("go to .claude/x"), encoding="utf-8")
    (skills / "README.md").write_text("see .claude/", encoding="utf-8")  # skipped
    report = scan_skills(tmp_path)
    assert report.skills == 2
    assert report.ok  # warnings only
    assert report.warnings == 1 and report.errors == 0
    assert report.findings[0].skill == "dirskill"


def test_scan_skills_names_filter(tmp_path: Path) -> None:
    skills = tmp_path / "skills"
    skills.mkdir()
    (skills / "a.md").write_text(_skill(".claude/x"), encoding="utf-8")
    (skills / "b.md").write_text(_skill(".claude/y"), encoding="utf-8")
    report = scan_skills(tmp_path, ["a"])
    assert report.skills == 1
    assert {f.skill for f in report.findings} == {"a"}


def test_scan_skills_error_fails_report(tmp_path: Path) -> None:
    skills = tmp_path / "skills"
    skills.mkdir()
    (skills / "bad.md").write_text(
        "---\nname: bad\nallowed-tools2: x\ntools: Read\n---\nb", encoding="utf-8"
    )
    report = scan_skills(tmp_path)
    assert report.ok is False and report.errors == 1


def test_scan_skills_unreadable_file(tmp_path: Path) -> None:
    # A directory matching *.md -> read_text raises OSError -> io finding.
    skills = tmp_path / "skills"
    skills.mkdir()
    (skills / "broken.md").mkdir()
    report = scan_skills(tmp_path)
    assert not report.ok and report.errors == 1
    assert report.findings[0].rule == "io"


def test_scan_skills_missing_dir(tmp_path: Path) -> None:
    report = scan_skills(tmp_path)
    assert report.skills == 0 and report.ok and report.findings == []


def test_report_to_dict(tmp_path: Path) -> None:
    skills = tmp_path / "skills"
    skills.mkdir()
    (skills / "a.md").write_text(_skill("ok"), encoding="utf-8")
    d = scan_skills(tmp_path).to_dict()
    assert d["ok"] and d["skills"] == 1 and d["findings"] == []
