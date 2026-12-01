"""Tests for runtime.context_profiles — ECC context-profile adoption."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from runtime.context_profiles import (
    BudgetExceededError,
    ContextProfileError,
    ProfileManifest,
    compile_profile,
    explain,
    list_profiles,
    load_profile,
    load_registry,
)


def _write_skill(root: Path, name: str, desc: str = "d", triggers: list[str] | None = None) -> None:
    skills = root / "skills"
    skills.mkdir(parents=True, exist_ok=True)
    trg = "".join(f"  - {t}\n" for t in (triggers or []))
    (skills / f"{name}.md").write_text(
        f"---\nname: {name}\ndescription: {desc}\n"
        + ("triggers:\n" + trg if trg else "")
        + "---\nbody",
        encoding="utf-8",
    )


def _write_profile(root: Path, pid: str, data: dict) -> None:
    pdir = root / "manifests" / "context-profiles"
    pdir.mkdir(parents=True, exist_ok=True)
    data = {"schemaVersion": 1, "profile": pid, **data}
    (pdir / f"{pid}.json").write_text(json.dumps(data), encoding="utf-8")


def _write_registry(root: Path, data: dict) -> None:
    pdir = root / "manifests" / "context-packs"
    pdir.mkdir(parents=True, exist_ok=True)
    data = {"schemaVersion": 1, **data}
    (pdir / "skill-registry@1.json").write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    _write_skill(tmp_path, "alpha", "Alpha skill", ["alpha"])
    _write_skill(tmp_path, "beta", "Beta skill")
    _write_profile(tmp_path, "mini@1", {"required": ["skill:alpha"], "select": "required"})
    return tmp_path


# --- registry ------------------------------------------------------------


def test_registry_defaults_when_missing(root: Path) -> None:
    reg = load_registry(root)
    assert set(reg.entries) == {"skill:alpha", "skill:beta"}
    assert all(m == "core-skills" for m in reg.ownership.values())
    assert reg.source_digest


def test_registry_module_ownership(root: Path) -> None:
    _write_registry(
        root,
        {
            "modules": {
                "mod-a": {"description": "A", "skills": ["alpha"]},
                "rest": {"skills": ["*"]},
            }
        },
    )
    reg = load_registry(root)
    assert reg.ownership["skill:alpha"] == "mod-a"
    assert reg.ownership["skill:beta"] == "rest"
    assert reg.entries["skill:alpha"]["module"] == "mod-a"


def test_registry_duplicate_owner_rejected(root: Path) -> None:
    _write_registry(root, {"modules": {"a": {"skills": ["alpha"]}, "b": {"skills": ["alpha"]}}})
    with pytest.raises(ContextProfileError, match="multiple modules"):
        load_registry(root)


def test_registry_multiple_wildcards_rejected(root: Path) -> None:
    _write_registry(root, {"modules": {"a": {"skills": ["*"]}, "b": {"skills": ["*"]}}})
    with pytest.raises(ContextProfileError, match="wildcard"):
        load_registry(root)


def test_registry_override_unknown_entry(root: Path) -> None:
    _write_registry(root, {"overrides": {"skill:ghost": {"dependencies": ["skill:alpha"]}}})
    with pytest.raises(ContextProfileError, match="unknown entry"):
        load_registry(root)


def test_registry_override_unknown_dependency(root: Path) -> None:
    _write_registry(root, {"overrides": {"skill:alpha": {"dependencies": ["skill:ghost"]}}})
    with pytest.raises(ContextProfileError, match="unknown"):
        load_registry(root)


def test_registry_bad_json(root: Path) -> None:
    pdir = root / "manifests" / "context-packs"
    pdir.mkdir(parents=True)
    (pdir / "skill-registry@1.json").write_text("{nope", encoding="utf-8")
    with pytest.raises(ContextProfileError, match="valid JSON"):
        load_registry(root)


# --- profile loading -------------------------------------------------------


def test_load_profile_ok(root: Path) -> None:
    p = load_profile(root, "mini@1")
    assert isinstance(p, ProfileManifest)
    assert p.required == ("skill:alpha",)
    assert p.select_all is False and p.selection == "manual"
    assert p.budget_mode == "report"


def test_load_profile_bad_id(root: Path) -> None:
    with pytest.raises(ContextProfileError, match="invalid profile id"):
        load_profile(root, "lean")


def test_load_profile_missing(root: Path) -> None:
    with pytest.raises(ContextProfileError, match="not found"):
        load_profile(root, "ghost@1")


def test_load_profile_id_mismatch(root: Path) -> None:
    pdir = root / "manifests" / "context-profiles"
    (pdir / "x@1.json").write_text(
        json.dumps({"schemaVersion": 1, "profile": "other@1"}), encoding="utf-8"
    )
    with pytest.raises(ContextProfileError, match="mismatch"):
        load_profile(root, "x@1")


def test_load_profile_bad_required(root: Path) -> None:
    _write_profile(root, "bad@1", {"required": "notalist"})
    with pytest.raises(ContextProfileError, match="'required'"):
        load_profile(root, "bad@1")


def test_load_profile_bad_selection(root: Path) -> None:
    _write_profile(root, "bad@1", {"selection": "psychic"})
    with pytest.raises(ContextProfileError, match="selection"):
        load_profile(root, "bad@1")


def test_load_profile_non_int_budget_rejected(root: Path) -> None:
    _write_profile(root, "bad@1", {"budget": {"maxTokens": "8000"}})
    with pytest.raises(ContextProfileError, match="maxTokens"):
        load_profile(root, "bad@1")
    _write_profile(root, "bad@1", {"budget": {"maxTokens": 8000.5}})
    with pytest.raises(ContextProfileError, match="maxTokens"):
        load_profile(root, "bad@1")
    _write_profile(root, "bad@1", {"budget": {"maxTokens": True}})
    with pytest.raises(ContextProfileError, match="maxTokens"):
        load_profile(root, "bad@1")


def test_load_profile_bad_budget_mode(root: Path) -> None:
    _write_profile(root, "bad@1", {"budget": {"maxTokens": 1, "mode": "lax"}})
    with pytest.raises(ContextProfileError, match="budget.mode"):
        load_profile(root, "bad@1")


def test_load_profile_wrong_schema_version(root: Path) -> None:
    pdir = root / "manifests" / "context-profiles"
    (pdir / "v2@1.json").write_text(
        json.dumps({"schemaVersion": 2, "profile": "v2@1"}), encoding="utf-8"
    )
    with pytest.raises(ContextProfileError, match="schemaVersion"):
        load_profile(root, "v2@1")


def test_load_profile_non_dict(root: Path) -> None:
    pdir = root / "manifests" / "context-profiles"
    (pdir / "arr@1.json").write_text("[1,2]", encoding="utf-8")
    with pytest.raises(ContextProfileError, match="JSON object"):
        load_profile(root, "arr@1")


def test_list_profiles(root: Path) -> None:
    assert "mini@1" in list_profiles(root)
    (root / "manifests" / "context-profiles" / "notaprofile.json").write_text("{}")
    assert list_profiles(root) == ["mini@1"]
    assert list_profiles(root / "does-not-exist") == []


def test_load_profile_unreadable(root: Path) -> None:
    # A directory named like a manifest -> read_bytes raises OSError.
    (root / "manifests" / "context-profiles" / "dir@1.json").mkdir(parents=True)
    with pytest.raises(ContextProfileError, match="not readable"):
        load_profile(root, "dir@1")


def test_load_profile_oversized(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("runtime.context_profiles._MAX_MANIFEST_BYTES", 10)
    with pytest.raises(ContextProfileError, match="exceeds"):
        load_profile(root, "mini@1")


def test_registry_overrides_non_list_deps_ignored(root: Path) -> None:
    _write_registry(
        root,
        {"overrides": {"skill:alpha": {"dependencies": "notlist"}, "skill:beta": 5}},
    )
    reg = load_registry(root)
    assert reg.dependencies == {}


def test_registry_modules_non_dict(root: Path) -> None:
    _write_registry(root, {"modules": "nope"})
    reg = load_registry(root)
    assert reg.ownership["skill:alpha"] == "core-skills"


def test_registry_overrides_non_map_rejected(root: Path) -> None:
    _write_registry(root, {"overrides": [1, 2]})
    with pytest.raises(ContextProfileError, match="'overrides'"):
        load_registry(root)


# --- compile --------------------------------------------------------------


def test_compile_minimal_plan(root: Path) -> None:
    plan = compile_profile(root, "mini@1")
    assert plan["schema"] == "aizee.context-plan.v1"
    assert plan["status"] == "ok" and plan["active"] is False
    assert plan["disposition"] == "proposed" and plan["selection"] == "manual"
    assert [e["id"] for e in plan["entries"]] == ["skill:alpha"]
    assert plan["entries"][0]["estimate"]["tokens"] > 0
    for key in ("registryDigest", "profileDigest", "compilerDigest", "planDigest"):
        assert len(plan["provenance"][key]) == 64


def test_compile_deterministic(root: Path) -> None:
    a = compile_profile(root, "mini@1")
    b = compile_profile(root, "mini@1")
    assert a["provenance"]["planDigest"] == b["provenance"]["planDigest"]


def test_compile_select_all(root: Path) -> None:
    _write_profile(root, "all@1", {"select": "all"})
    plan = compile_profile(root, "all@1")
    assert {e["id"] for e in plan["entries"]} == {"skill:alpha", "skill:beta"}


def test_compile_include_exclude(root: Path) -> None:
    plan = compile_profile(root, "mini@1", include=("skill:beta",), exclude=())
    assert {e["id"] for e in plan["entries"]} == {"skill:alpha", "skill:beta"}
    with pytest.raises(ContextProfileError, match="overlap"):
        compile_profile(root, "mini@1", include=("skill:beta",), exclude=("skill:beta",))


def test_compile_exclude_required_rejected(root: Path) -> None:
    with pytest.raises(ContextProfileError, match="cannot exclude"):
        compile_profile(root, "mini@1", exclude=("skill:alpha",))


def test_compile_duplicate_selectors(root: Path) -> None:
    with pytest.raises(ContextProfileError, match="duplicate"):
        compile_profile(root, "mini@1", include=("skill:beta", "skill:beta"))


def test_compile_unknown_selector(root: Path) -> None:
    with pytest.raises(ContextProfileError, match="unknown selector"):
        compile_profile(root, "mini@1", include=("skill:ghost",))


def test_compile_profile_unknown_required(root: Path) -> None:
    _write_profile(root, "badreq@1", {"required": ["skill:ghost"]})
    with pytest.raises(ContextProfileError, match="unknown selector"):
        compile_profile(root, "badreq@1")


def test_compile_invalid_selection_arg(root: Path) -> None:
    with pytest.raises(ContextProfileError, match="selection"):
        compile_profile(root, "mini@1", selection="psychic")


def test_compile_dependency_closure(root: Path) -> None:
    _write_skill(root, "gamma", "G")
    _write_registry(
        root,
        {"overrides": {"skill:alpha": {"dependencies": ["skill:gamma"]}}},
    )
    plan = compile_profile(root, "mini@1")
    ids = {e["id"] for e in plan["entries"]}
    assert ids == {"skill:alpha", "skill:gamma"}
    dep_entry = next(e for e in plan["entries"] if e["id"] == "skill:gamma")
    assert dep_entry["dependencies"] == []


def test_compile_self_dependency_noop(root: Path) -> None:
    _write_registry(
        root, {"overrides": {"skill:alpha": {"dependencies": ["skill:alpha"]}}}
    )
    plan = compile_profile(root, "mini@1")
    assert [e["id"] for e in plan["entries"]] == ["skill:alpha"]


def test_compile_excluding_needed_dep_rejected(root: Path) -> None:
    _write_skill(root, "gamma", "G")
    _write_registry(
        root,
        {"overrides": {"skill:alpha": {"dependencies": ["skill:gamma"]}}},
    )
    with pytest.raises(ContextProfileError, match="cannot exclude"):
        compile_profile(root, "mini@1", exclude=("skill:gamma",))


def test_compile_exclude_nonrequired_ok(root: Path) -> None:
    _write_profile(root, "all@1", {"select": "all"})
    plan = compile_profile(root, "all@1", exclude=("skill:beta",))
    assert {e["id"] for e in plan["entries"]} == {"skill:alpha"}
    assert plan["summary"]["excluded"] == 1


def test_compile_budget_enforce_raises(root: Path) -> None:
    _write_profile(
        root,
        "tiny@1",
        {
            "required": ["skill:alpha", "skill:beta"],
            "budget": {"maxTokens": 1, "mode": "enforce"},
        },
    )
    with pytest.raises(BudgetExceededError) as excinfo:
        compile_profile(root, "tiny@1")
    assert excinfo.value.error_code == "CONTEXT_PROFILE_BUDGET_EXCEEDED"
    assert excinfo.value.plan["estimate"]["exceeded"] is True
    assert excinfo.value.plan["status"] == "warning"


def test_compile_budget_report_only_warns(root: Path) -> None:
    _write_profile(
        root,
        "soft@1",
        {
            "required": ["skill:alpha", "skill:beta"],
            "budget": {"maxTokens": 1, "mode": "report"},
        },
    )
    plan = compile_profile(root, "soft@1")
    assert plan["status"] == "warning" and plan["estimate"]["exceeded"]


def test_compile_summary_counts(root: Path) -> None:
    plan = compile_profile(root, "mini@1", include=("skill:beta",))
    s = plan["summary"]
    assert s["selected"] == 2 and s["required"] == 1
    assert s["included"] == 1 and s["registryEntries"] == 2


# --- explain ---------------------------------------------------------------


def test_explain_ok(root: Path) -> None:
    info = explain(root, "skill:alpha")
    assert info["name"] == "alpha" and info["module"] == "core-skills"
    assert info["triggers"] == ["alpha"]
    assert info["estimate"]["tokens"] > 0


def test_explain_unknown(root: Path) -> None:
    with pytest.raises(ContextProfileError, match="unknown entry"):
        explain(root, "skill:ghost")
