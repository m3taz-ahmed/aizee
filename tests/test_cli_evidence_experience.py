"""CLI wiring tests for evidence packs and experience ledger."""

from __future__ import annotations

import json
from pathlib import Path

from aizee_cli import main

EVIDENCE = "probe A completed after verification while probe B failed without it"


def _args(root: Path, *rest: str) -> list[str]:
    return ["--root", str(root), "--project", str(root), *rest]


def test_evidence_build_and_verify_cli(tmp_path: Path, capsys) -> None:
    src = tmp_path / "input.txt"
    src.write_text("probe evidence", encoding="utf-8")
    build_rc = main(
        _args(
            tmp_path,
            "evidence",
            "build",
            "--task",
            "review evidence",
            "--input",
            f"source={src}",
            "--out",
            "pack",
            "--json",
        )
    )
    assert build_rc == 0
    built = json.loads(capsys.readouterr().out)
    assert built["total_bytes"] == len("probe evidence")
    verify_rc = main(_args(tmp_path, "evidence", "verify", "pack", "--json"))
    assert verify_rc == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified["ok"] is True


def test_evidence_verify_cli_fails_for_tampered_pack(tmp_path: Path, capsys) -> None:
    src = tmp_path / "input.txt"
    src.write_text("probe evidence", encoding="utf-8")
    assert main(
        _args(
            tmp_path,
            "evidence",
            "build",
            "--task",
            "review evidence",
            "--input",
            f"source={src}",
            "--out",
            "pack",
        )
    ) == 0
    capsys.readouterr()
    (tmp_path / "pack" / "evidence" / "source" / "01-input.txt").write_text(
        "tampered", encoding="utf-8"
    )
    assert main(_args(tmp_path, "evidence", "verify", "pack", "--json")) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["changed"] == ["evidence/source/01-input.txt"]


def test_experience_record_list_and_export_cli(tmp_path: Path, capsys) -> None:
    record_rc = main(
        _args(
            tmp_path,
            "experience",
            "record",
            "--domain",
            "coding",
            "--status",
            "adopted",
            "--cue",
            "when validation is missing",
            "--lesson",
            "add deterministic verification",
            "--evidence",
            EVIDENCE,
            "--evidence-ref",
            "pack/manifest.json",
            "--json",
        )
    )
    assert record_rc == 0
    entry = json.loads(capsys.readouterr().out)
    assert entry["status"] == "adopted"
    list_rc = main(_args(tmp_path, "experience", "list", "--domain", "coding", "--json"))
    assert list_rc == 0
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 1
    export_rc = main(
        _args(tmp_path, "experience", "export", "--out", "EXPERIENCE.md", "--domain", "coding")
    )
    assert export_rc == 0
    assert "deterministic verification" in (tmp_path / "EXPERIENCE.md").read_text(encoding="utf-8")


def test_experience_rejects_unsupported_lesson_cli(tmp_path: Path, capsys) -> None:
    rc = main(
        _args(
            tmp_path,
            "experience",
            "record",
            "--domain",
            "coding",
            "--status",
            "adopted",
            "--cue",
            "when validation is missing",
            "--lesson",
            "add deterministic verification",
            "--evidence",
            "it felt better",
        )
    )
    assert rc == 2
    assert "concrete execution contrast" in capsys.readouterr().out
