"""Tests for runtime.install_state — harness install ledger."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from runtime.install_state import InstallRecord, InstallState


@pytest.fixture()
def state(tmp_path: Path) -> InstallState:
    return InstallState(tmp_path)


def _dest(tmp_path: Path, name: str = "d") -> Path:
    d = tmp_path / "out" / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text("x", encoding="utf-8")
    return d


def test_record_and_entries(state: InstallState, tmp_path: Path) -> None:
    dest = _dest(tmp_path)
    rec = state.record("myskill", "cursor", dest, ["SKILL.md"])
    assert rec.skill == "myskill" and rec.hash
    assert state.path.exists()
    entries = state.entries()
    assert entries["cursor:myskill"].dest == str(dest)
    assert entries["cursor:myskill"].files == ["SKILL.md"]


def test_record_refresh(state: InstallState, tmp_path: Path) -> None:
    dest = _dest(tmp_path)
    state.record("s", "cursor", dest, ["SKILL.md"])
    (dest / "SKILL.md").write_text("changed", encoding="utf-8")
    state.record("s", "cursor", dest, ["SKILL.md"])
    assert len(state.entries()) == 1


def test_find_filters(state: InstallState, tmp_path: Path) -> None:
    d = _dest(tmp_path)
    state.record("s", "cursor", d, ["SKILL.md"])
    state.record("s", "claude", d, ["SKILL.md"])
    state.record("other", "cursor", d, ["SKILL.md"])
    assert len(state.find("s")) == 2
    assert len(state.find("s", "claude")) == 1
    assert state.find("ghost") == []


def test_remove(state: InstallState, tmp_path: Path) -> None:
    d = _dest(tmp_path)
    state.record("s", "cursor", d, ["SKILL.md"])
    state.record("s", "claude", d, ["SKILL.md"])
    removed = state.remove("s", "cursor")
    assert len(removed) == 1
    assert set(state.entries()) == {"claude:s"}
    state.remove("s")  # remove rest
    assert state.entries() == {}
    assert state.remove("nothing") == []


def test_check_clean(state: InstallState, tmp_path: Path) -> None:
    state.record("s", "cursor", _dest(tmp_path), ["SKILL.md"])
    rep = state.check()
    assert rep.ok and rep.entries == 1
    assert rep.missing == [] and rep.changed == []


def test_check_missing_and_changed(state: InstallState, tmp_path: Path) -> None:
    d1 = _dest(tmp_path, "a")
    d2 = _dest(tmp_path, "b")
    state.record("gone", "cursor", d1, ["SKILL.md"])
    state.record("drift", "claude", d2, ["SKILL.md"])
    import shutil

    shutil.rmtree(d1)
    (d2 / "SKILL.md").write_text("tampered", encoding="utf-8")
    rep = state.check()
    assert not rep.ok
    assert rep.missing == ["cursor:gone"] and rep.changed == ["claude:drift"]
    d = rep.to_dict()
    assert d["ok"] is False


def test_empty_and_corrupt_state(state: InstallState) -> None:
    assert state.entries() == {}
    state.path.parent.mkdir(parents=True, exist_ok=True)
    state.path.write_text("{broken", encoding="utf-8")
    assert state.entries() == {}
    state.path.write_text(json.dumps({"version": 99, "installs": {}}), encoding="utf-8")
    assert state.entries() == {}
    state.path.write_text(json.dumps({"version": 1, "installs": [1, 2]}), encoding="utf-8")
    assert state.entries() == {}
    state.path.write_text(
        json.dumps({"version": 1, "installs": {"k": "notdict", "ok": {"skill": "s"}}}),
        encoding="utf-8",
    )
    entries = state.entries()
    assert set(entries) == {"ok"}


def test_record_roundtrip_from_dict() -> None:
    rec = InstallRecord.from_dict(
        {
            "skill": "s",
            "harness": "h",
            "dest": "/d",
            "files": ["a"],
            "hash": "h1",
            "installed": "t",
            "source": "aizee",
        }
    )
    assert rec.to_dict()["source"] == "aizee"
    rec2 = InstallRecord.from_dict({})
    assert rec2.skill == "" and rec2.files == []


def test_key() -> None:
    assert InstallState.key("s", "h") == "h:s"
