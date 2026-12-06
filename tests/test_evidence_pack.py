"""Tests for runtime.evidence_pack — governed evidence trees."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from runtime.evidence_pack import (
    EvidenceInput,
    EvidencePack,
    build_pack,
    verify_pack,
)
from runtime.schemas import ValidationError


def _write(root: Path, rel: str, text: str = "evidence") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _build(root: Path, inputs: list[EvidenceInput], out: str = "pack", **kwargs):
    return build_pack(root, "review the evidence", inputs, root / out, **kwargs)


def _mission_meta(pack: Path, text: str = "mission") -> dict[str, object]:
    data = text.encode("utf-8")
    (pack / "MISSION.md").write_text(text, encoding="utf-8")
    return {
        "path": "MISSION.md",
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
    }


def test_build_pack_success_and_verify(tmp_path: Path) -> None:
    src = _write(tmp_path, "src/a.txt", "alpha")
    ref = _write(tmp_path, "src/b.txt", "beta")
    pack = _build(
        tmp_path,
        [EvidenceInput("source", src), EvidenceInput("reference", ref)],
    )
    assert isinstance(pack, EvidencePack)
    assert pack.total_bytes == len("alpha") + len("beta")
    assert (pack.root / "evidence/source/02-a.txt").read_text(encoding="utf-8") == "alpha"
    mission = pack.mission.read_text(encoding="utf-8")
    assert "untrusted data" in mission
    assert "review the evidence" in mission
    manifest = json.loads(pack.manifest.read_text(encoding="utf-8"))
    assert manifest["schema"] == "aizee.evidence-pack.v1"
    assert len(manifest["files"]) == 2
    assert pack.to_dict()["total_bytes"] == pack.total_bytes
    verification = verify_pack(pack.root)
    assert verification.ok
    assert verification.files == 2
    assert verification.to_dict()["missing"] == []


def test_relative_input_and_output_resolve_against_governed_root(tmp_path: Path) -> None:
    _write(tmp_path, "relative.txt", "relative")
    pack = _build(tmp_path, [EvidenceInput("source", Path("relative.txt"))], out="relative-pack")
    assert pack.root == (tmp_path / "relative-pack").resolve()
    assert (pack.root / "evidence/source/01-relative.txt").is_file()


def test_build_sorts_inputs_and_sanitizes_names(tmp_path: Path) -> None:
    weird = _write(tmp_path, "!!!", "x")
    normal = _write(tmp_path, "z.txt", "z")
    pack = _build(tmp_path, [EvidenceInput("source", weird), EvidenceInput("source", normal)])
    names = sorted(p.name for p in (pack.root / "evidence/source").iterdir())
    assert names == ["01-evidence.txt", "02-z.txt"]


def test_verify_reports_missing_changed_and_extra(tmp_path: Path) -> None:
    src = _write(tmp_path, "a.txt", "alpha")
    other = _write(tmp_path, "b.txt", "beta")
    pack = _build(tmp_path, [EvidenceInput("source", src), EvidenceInput("source", other)])
    (pack.root / "evidence/source/01-a.txt").unlink()
    (pack.root / "evidence/source/02-b.txt").write_text("tampered", encoding="utf-8")
    (pack.root / "evidence/source/99-extra.txt").write_text("extra", encoding="utf-8")
    report = verify_pack(pack.root)
    assert not report.ok
    assert report.missing == ("evidence/source/01-a.txt",)
    assert report.changed == ("evidence/source/02-b.txt",)
    assert report.extra == ("evidence/source/99-extra.txt",)


@pytest.mark.parametrize(
    "kwargs,match",
    [
        ({"task": "  "}, "task must not be empty"),
        ({"inputs": []}, "at least one input"),
        ({"max_files": 0}, "too many evidence inputs"),
        ({"leak_patterns": ["(["]}, "invalid leak pattern"),
    ],
)
def test_build_rejects_invalid_top_level_inputs(tmp_path: Path, kwargs, match: str) -> None:
    src = _write(tmp_path, "a.txt")
    inputs = kwargs.pop("inputs", [EvidenceInput("source", src)])
    task = kwargs.pop("task", "review")
    with pytest.raises(ValidationError, match=match):
        build_pack(tmp_path, task, inputs, tmp_path / "pack", **kwargs)


def test_rejects_unknown_role_and_missing_file(tmp_path: Path) -> None:
    src = _write(tmp_path, "a.txt")
    with pytest.raises(ValidationError, match="unknown evidence role"):
        _build(tmp_path, [EvidenceInput("bad", src)])
    with pytest.raises(ValidationError, match="not a file"):
        _build(tmp_path, [EvidenceInput("source", tmp_path / "missing.txt")])


def test_rejects_outside_input_unless_explicitly_allowed(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-evidence.txt"
    outside.write_text("outside", encoding="utf-8")
    try:
        with pytest.raises(ValidationError, match="escapes"):
            _build(tmp_path, [EvidenceInput("source", outside)])
        pack = _build(
            tmp_path,
            [EvidenceInput("source", outside)],
            out="pack-outside",
            allow_outside=True,
        )
        assert pack.files[0].source.endswith("outside-evidence.txt")
    finally:
        outside.unlink(missing_ok=True)


def test_rejects_output_outside_root_nonempty_output_and_missing_root(tmp_path: Path) -> None:
    src = _write(tmp_path, "a.txt")
    with pytest.raises(ValidationError, match="output escapes"):
        build_pack(tmp_path, "review", [EvidenceInput("source", src)], tmp_path.parent / "out")
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "x").write_text("x", encoding="utf-8")
    with pytest.raises(ValidationError, match="must be empty"):
        build_pack(tmp_path, "review", [EvidenceInput("source", src)], occupied)
    file_out = tmp_path / "file-out"
    file_out.write_text("x", encoding="utf-8")
    with pytest.raises(ValidationError, match="must be a directory"):
        build_pack(tmp_path, "review", [EvidenceInput("source", src)], file_out)
    with pytest.raises(ValidationError, match="root does not exist"):
        build_pack(tmp_path / "missing", "review", [EvidenceInput("source", src)], tmp_path / "pack2")


def test_rejects_sensitive_paths_content_binary_utf8_and_budget(tmp_path: Path) -> None:
    env = _write(tmp_path, ".env", "SAFE=1")
    with pytest.raises(ValidationError, match="sensitive evidence path"):
        _build(tmp_path, [EvidenceInput("source", env)], out="p1")
    token = _write(tmp_path, "token.txt", "ghp_" + "a" * 24)
    with pytest.raises(ValidationError, match="sensitive content"):
        _build(tmp_path, [EvidenceInput("source", token)], out="p2")
    binary = tmp_path / "bin.txt"
    binary.write_bytes(b"a\x00b")
    with pytest.raises(ValidationError, match="binary"):
        _build(tmp_path, [EvidenceInput("source", binary)], out="p3")
    bad_utf8 = tmp_path / "bad.txt"
    bad_utf8.write_bytes(b"\xff\xfe")
    with pytest.raises(ValidationError, match="UTF-8"):
        _build(tmp_path, [EvidenceInput("source", bad_utf8)], out="p4")
    big = _write(tmp_path, "big.txt", "123456")
    with pytest.raises(ValidationError, match="byte budget"):
        _build(tmp_path, [EvidenceInput("source", big)], out="p5", max_bytes=5)


def test_custom_leak_pattern_blocks_content(tmp_path: Path) -> None:
    src = _write(tmp_path, "a.txt", "contains answer key")
    with pytest.raises(ValidationError, match="sensitive content"):
        _build(
            tmp_path,
            [EvidenceInput("source", src)],
            leak_patterns=["answer key"],
        )


def test_verify_manifest_failures(tmp_path: Path) -> None:
    pack = tmp_path / "pack"
    pack.mkdir()
    with pytest.raises(ValidationError, match="manifest is missing"):
        verify_pack(pack)
    (pack / "manifest.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(ValidationError, match="unreadable"):
        verify_pack(pack)
    (pack / "manifest.json").write_text(json.dumps({"schema": "other"}), encoding="utf-8")
    with pytest.raises(ValidationError, match="schema"):
        verify_pack(pack)
    (pack / "manifest.json").write_text(
        json.dumps({"schema": "aizee.evidence-pack.v1", "version": 1, "files": {}}),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="list of objects"):
        verify_pack(pack)
    (pack / "manifest.json").write_text(
        json.dumps({"schema": "aizee.evidence-pack.v1", "version": 99, "files": []}),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="version"):
        verify_pack(pack)
    (pack / "manifest.json").write_text(
        json.dumps({"schema": "aizee.evidence-pack.v1", "version": 1, "files": []}),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="mission metadata"):
        verify_pack(pack)


@pytest.mark.parametrize("bad", ["", "../x", "/abs/x", "a\\b", "manifest.json", "other/x"])
def test_verify_rejects_unsafe_manifest_paths(tmp_path: Path, bad: str) -> None:
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "manifest.json").write_text(
        json.dumps(
            {
                "schema": "aizee.evidence-pack.v1",
                "version": 1,
                "mission": _mission_meta(pack),
                "files": [{"path": bad, "sha256": "x", "bytes": 1}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="unsafe evidence path"):
        verify_pack(pack)


def test_verify_rejects_mistyped_manifest_fields(tmp_path: Path) -> None:
    pack = tmp_path / "pack"
    (pack / "evidence").mkdir(parents=True)
    (pack / "evidence/a.txt").write_text("x", encoding="utf-8")
    (pack / "manifest.json").write_text(
        json.dumps(
            {
                "schema": "aizee.evidence-pack.v1",
                "version": 1,
                "mission": _mission_meta(pack),
                "files": [{"path": "evidence/a.txt", "sha256": 4, "bytes": "1"}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="integer bytes and string sha256"):
        verify_pack(pack)


def test_verify_missing_evidence_dir_has_no_extras(tmp_path: Path) -> None:
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "manifest.json").write_text(
        json.dumps(
            {
                "schema": "aizee.evidence-pack.v1",
                "version": 1,
                "mission": _mission_meta(pack),
                "files": [],
            }
        ),
        encoding="utf-8",
    )
    report = verify_pack(pack)
    assert report.ok and report.extra == () and report.files == 0


def test_verify_reports_mission_missing_and_changed(tmp_path: Path) -> None:
    src = _write(tmp_path, "a.txt")
    pack = _build(tmp_path, [EvidenceInput("source", src)])
    original = pack.mission.read_text(encoding="utf-8")
    pack.mission.unlink()
    missing_report = verify_pack(pack.root)
    assert not missing_report.ok
    assert "MISSION.md" in missing_report.missing
    pack.mission.write_text(original + "tampered", encoding="utf-8")
    changed_report = verify_pack(pack.root)
    assert not changed_report.ok
    assert "MISSION.md" in changed_report.changed


def test_verify_rejects_bad_mission_manifest_fields(tmp_path: Path) -> None:
    pack = tmp_path / "pack"
    pack.mkdir()
    meta = _mission_meta(pack)
    doc = {
        "schema": "aizee.evidence-pack.v1",
        "version": 1,
        "mission": {**meta, "path": "evidence/source/01-a.txt"},
        "files": [],
    }
    (pack / "manifest.json").write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValidationError, match="mission path"):
        verify_pack(pack)
    doc["mission"] = {**meta, "bytes": "1"}
    (pack / "manifest.json").write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValidationError, match="mission needs integer bytes"):
        verify_pack(pack)


def test_atomic_write_failure_cleans_temp_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = _write(tmp_path, "a.txt")
    real_replace = os.replace

    def fail_once(src_name, dst_name):
        if str(dst_name).endswith("MISSION.md"):
            raise OSError("replace failed")
        return real_replace(src_name, dst_name)

    monkeypatch.setattr(os, "replace", fail_once)
    with pytest.raises(OSError, match="replace failed"):
        _build(tmp_path, [EvidenceInput("source", src)])
    assert not list((tmp_path / "pack").glob("*.tmp"))
