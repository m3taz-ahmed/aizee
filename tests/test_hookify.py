"""Tests for runtime.hookify — md-frontmatter hook rules."""

from __future__ import annotations

from pathlib import Path

import pytest

from runtime.hookify import HookifyRule, evaluate, load_rules, parse_rule, rule_dirs
from runtime.schemas import ValidationError


def _rule(
    name: str = "r1",
    event: str = "bash",
    action: str = "warn",
    pattern: str = "rm",
    conditions: str = "",
    extra_fm: str = "",
    body: str = "msg",
) -> str:
    cond = f"conditions:\n{conditions}\n" if conditions else ""
    return (
        f"---\nname: {name}\nevent: {event}\naction: {action}\n"
        + (f"pattern: '{pattern}'\n" if pattern else "")
        + cond
        + extra_fm
        + f"---\n{body}\n"
    )


# --- parse_rule ------------------------------------------------------------


def test_parse_basic() -> None:
    r = parse_rule(_rule())
    assert isinstance(r, HookifyRule)
    assert (r.name, r.event, r.action, r.pattern, r.message) == (
        "r1",
        "bash",
        "warn",
        "rm",
        "msg",
    )
    assert r.enabled is True


def test_parse_conditions() -> None:
    r = parse_rule(
        _rule(
            pattern="",
            conditions="  - field: file_path\n    operator: regex_match\n    pattern: '\\.env$'",
        )
    )
    assert r.conditions[0]["field"] == "file_path"
    assert r.conditions[0]["operator"] == "regex_match"


def test_parse_bom_tolerated() -> None:
    r = parse_rule("﻿" + _rule())
    assert r.name == "r1"


def test_parse_disabled() -> None:
    r = parse_rule(_rule(extra_fm="enabled: false\n"))
    assert r.enabled is False


def test_parse_defaults_action_warn() -> None:
    r = parse_rule("---\nname: x\nevent: prompt\npattern: 'a'\n---\nm\n")
    assert r.action == "warn"


@pytest.mark.parametrize(
    "text,err",
    [
        ("no frontmatter here", "no frontmatter"),
        ("---\n{bad yaml\n---\nm", "YAML"),
        ("---\n- 1\n- 2\n---\nm", "must be a map"),
        ("---\nname: Bad_Name!\nevent: bash\npattern: 'x'\n---\nm", "kebab-case"),
        ("---\nname: n\nevent: teleport\npattern: 'x'\n---\nm", "event"),
        ("---\nname: n\nevent: bash\naction: nuke\npattern: 'x'\n---\nm", "action"),
        ("---\nname: n\nevent: bash\npattern: '(['\n---\nm", "bad pattern"),
        ("---\nname: n\nevent: bash\npattern: 'x'\nconditions: 5\n---\nm", "list"),
        (
            "---\nname: n\nevent: bash\nconditions:\n  - field: f\n---\nm",
            "needs field",
        ),
        (
            "---\nname: n\nevent: bash\nconditions:\n  - field: f\n    pattern: p\n    operator: teleport\n---\nm",
            "operator",
        ),
        (
            "---\nname: n\nevent: bash\nconditions:\n  - field: f\n    pattern: '(['\n    operator: regex_match\n---\nm",
            "bad condition regex",
        ),
        ("---\nname: n\nevent: bash\n---\nm", "needs a pattern or conditions"),
    ],
)
def test_parse_errors(text: str, err: str) -> None:
    with pytest.raises(ValidationError, match=err):
        parse_rule(text, source="t.md")


# --- load_rules ------------------------------------------------------------


def test_load_rules_from_project_and_home(tmp_path: Path) -> None:
    home = tmp_path / "home"
    (tmp_path / ".aizee" / "hookify").mkdir(parents=True)
    (tmp_path / ".aizee" / "hookify" / "a.md").write_text(_rule(name="proj"), encoding="utf-8")
    (home / ".aizee" / "hookify").mkdir(parents=True)
    (home / ".aizee" / "hookify" / "b.md").write_text(_rule(name="user"), encoding="utf-8")
    rules, errors = load_rules(tmp_path, home=home)
    assert {r.name for r in rules} == {"proj", "user"}
    assert errors == []


def test_load_rules_claude_dropin(tmp_path: Path) -> None:
    (tmp_path / ".claude").mkdir(parents=True)
    (tmp_path / ".claude" / "hookify.x.local.md").write_text(
        _rule(name="eccdrop"), encoding="utf-8"
    )
    (tmp_path / ".claude" / "unrelated.md").write_text(_rule(name="ignored"), encoding="utf-8")
    rules, _ = load_rules(tmp_path, home=tmp_path / "nohome")
    assert [r.name for r in rules] == ["eccdrop"]


def test_load_rules_collects_errors_and_dedupes(tmp_path: Path) -> None:
    d = tmp_path / ".aizee" / "hookify"
    d.mkdir(parents=True)
    (d / "bad.md").write_text("broken", encoding="utf-8")
    (d / "a.md").write_text(_rule(name="dup"), encoding="utf-8")
    (d / "b.md").write_text(_rule(name="dup"), encoding="utf-8")
    rules, errors = load_rules(tmp_path, home=tmp_path / "nohome")
    assert [r.name for r in rules] == ["dup"]
    assert len(errors) == 2  # parse error + duplicate name


def test_rule_dirs_order(tmp_path: Path) -> None:
    home = tmp_path / "h"
    dirs = rule_dirs(tmp_path, home)
    assert dirs[0] == tmp_path / ".aizee" / "hookify"
    assert dirs[1] == tmp_path / ".claude"
    assert dirs[2] == home / ".aizee" / "hookify"


# --- evaluate --------------------------------------------------------------


def test_evaluate_pattern_primary_field() -> None:
    r = parse_rule(_rule(pattern="rm -rf"))
    vs = evaluate("bash", {"command": "rm -rf /"}, [r])
    assert len(vs) == 1 and vs[0].action == "warn"
    assert evaluate("bash", {"command": "ls"}, [r]) == []


def test_evaluate_event_filter_and_all() -> None:
    only_file = parse_rule(_rule(name="f", event="file"))
    any_ev = parse_rule(_rule(name="a", event="all", pattern="x"))
    assert evaluate("prompt", {"file_path": "rm", "user_prompt": "x"}, [only_file, any_ev])
    vs = evaluate("prompt", {"file_path": "rm", "user_prompt": "x"}, [only_file, any_ev])
    assert [v.rule for v in vs] == ["a"]


def test_evaluate_disabled_skipped() -> None:
    r = parse_rule(_rule(extra_fm="enabled: false\n"))
    assert evaluate("bash", {"command": "rm"}, [r]) == []


def test_evaluate_conditions_all_must_match() -> None:
    r = parse_rule(
        _rule(
            event="file",
            pattern="",
            conditions=(
                "  - field: file_path\n    operator: ends_with\n    pattern: '.env'\n"
                "  - field: new_text\n    operator: contains\n    pattern: 'KEY'"
            ),
        )
    )
    ok = evaluate("file", {"file_path": "a.env", "new_text": "KEY=1"}, [r])
    assert len(ok) == 1
    miss = evaluate("file", {"file_path": "a.env", "new_text": "nope"}, [r])
    assert miss == []


def test_evaluate_pattern_and_conditions_both() -> None:
    r = parse_rule(
        _rule(
            event="file",
            pattern="SECRET",
            conditions="  - field: file_path\n    operator: contains\n    pattern: '.env'",
        )
    )
    assert evaluate("file", {"file_path": "x.env", "content": "SECRET"}, [r]) == []
    # primary field is file_path; SECRET lives in content -> pattern misses
    assert evaluate("file", {"file_path": "SECRET.env", "content": "k"}, [r])


def test_evaluate_unknown_event_scans_all_fields() -> None:
    r = parse_rule(_rule(name="u", event="all", pattern="needle"))
    vs = evaluate("weird", {"anything": "hay needle stack"}, [r])
    assert len(vs) == 1
    assert evaluate("weird", {"anything": "clean"}, [r]) == []


def test_evaluate_primary_missing_no_match() -> None:
    r = parse_rule(_rule(event="bash", pattern="x"))
    assert evaluate("bash", {"other": "x"}, [r]) == []


@pytest.mark.parametrize(
    "op,pat,val,expected",
    [
        ("regex_match", r"\d+", "abc123", True),
        ("contains", "b", "abc", True),
        ("equals", "abc", "abc", True),
        ("not_contains", "z", "abc", True),
        ("starts_with", "ab", "abc", True),
        ("ends_with", "bc", "abc", True),
        ("equals", "abc", "abd", False),
        ("not_contains", "b", "abc", False),
    ],
)
def test_operators(op: str, pat: str, val: str, expected: bool) -> None:
    r = parse_rule(
        _rule(
            event="tool",
            pattern="",
            conditions=f"  - field: f\n    operator: {op}\n    pattern: '{pat}'",
        )
    )
    got = bool(evaluate("tool", {"f": val}, [r]))
    assert got is expected


def test_verdict_and_rule_to_dict() -> None:
    r = parse_rule(_rule())
    d = r.to_dict()
    assert d["name"] == "r1" and d["conditions"] == []
    v = evaluate("bash", {"command": "rm"}, [r])[0]
    assert v.to_dict()["rule"] == "r1"
