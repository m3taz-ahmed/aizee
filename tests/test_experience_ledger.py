"""Tests for runtime.experience_ledger — evidence-bound improvement memory."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from runtime.experience_ledger import (
    ExperienceEntry,
    ExperienceLedger,
    make_entry,
    render_experience,
)
from runtime.schemas import ValidationError

EVIDENCE = "probe A completed the artifact while probe B repeated the same tool error"
REFS = ("state/evidence-packs/run-1/manifest.json",)


def _entry(**overrides) -> ExperienceEntry:
    values = {
        "domain": "coding",
        "status": "adopted",
        "cue": "when artifacts need deterministic validation",
        "lesson": "add a small verification script before final delivery",
        "evidence": EVIDENCE,
        "confidence": "medium",
        "edits": ("add scripts/check.py",),
        "evidence_refs": REFS,
        "run_id": "run-1",
    }
    values.update(overrides)
    return make_entry(**values)


def test_make_entry_valid_adopted() -> None:
    entry = _entry()
    assert entry.id.startswith("exp-")
    assert entry.domain == "coding"
    assert entry.status == "adopted"
    assert entry.evidence_refs == REFS
    assert entry.to_dict()["lesson"].startswith("add a small")
    assert entry.created


@pytest.mark.parametrize("status", ["candidate", "rejected"])
def test_make_entry_accepts_other_evidence_backed_statuses(status: str) -> None:
    assert _entry(status=status).status == status


def test_no_entry_requires_reason_and_forbids_lesson() -> None:
    tombstone = _entry(
        status="no_entry",
        cue="",
        lesson="",
        evidence="",
        evidence_refs=(),
        edits=(),
        reason="confounded: skill and trigger changed in one probe",
        run_id="",
    )
    assert tombstone.status == "no_entry"
    assert tombstone.reason.startswith("confounded")
    with pytest.raises(ValidationError, match="explicit reason"):
        _entry(status="no_entry", cue="", lesson="", evidence="", evidence_refs=(), edits=())
    with pytest.raises(ValidationError, match="must not contain"):
        _entry(
            status="no_entry",
            cue="",
            lesson="bad",
            evidence="",
            evidence_refs=(),
            edits=(),
            reason="confounded",
        )


@pytest.mark.parametrize(
    "overrides,match",
    [
        ({"domain": ""}, "domain must not be empty"),
        ({"domain": "BAD DOMAIN"}, "invalid experience domain"),
        ({"status": "maybe"}, "unknown experience status"),
        ({"confidence": "certain"}, "unknown confidence"),
        ({"cue": ""}, "cue must not be empty"),
        ({"lesson": ""}, "lesson must not be empty"),
        ({"evidence": "it seemed better"}, "concrete execution contrast"),
        ({"evidence_refs": ()}, "at least one evidence reference"),
        ({"reason": "not a tombstone"}, "reserved for NO_ENTRY"),
        ({"edits": ("ok", " ")}, "edits entries must not be empty"),
        ({"evidence_refs": ("ok", "")}, "evidence_refs entries must not be empty"),
    ],
)
def test_make_entry_validation(overrides: dict, match: str) -> None:
    with pytest.raises(ValidationError, match=match):
        _entry(**overrides)


def test_domain_normalization_and_run_id_strip() -> None:
    entry = _entry(domain=" Coding/Python ", run_id=" run-9 ")
    assert entry.domain == "coding/python"
    assert entry.run_id == "run-9"


def test_ledger_roundtrip_and_domain_filter(tmp_path: Path) -> None:
    ledger = ExperienceLedger(tmp_path / "state" / "experience.jsonl")
    assert ledger.entries() == []
    first = _entry(domain="coding")
    second = _entry(domain="legal", status="candidate")
    ledger.append(first)
    ledger.append(second)
    rows = ledger.entries()
    assert len(rows) == 2
    assert rows[0]["id"] == first.id
    assert [row["id"] for row in ledger.entries(domain="coding")] == [first.id]
    assert ledger.entries(domain="missing") == []


def test_ledger_skips_blank_corrupt_and_non_object_lines(tmp_path: Path) -> None:
    path = tmp_path / "experience.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\nnot-json\n[1,2]\n" + json.dumps({"domain": "coding", "status": "adopted"}) + "\n",
        encoding="utf-8",
    )
    rows = ExperienceLedger(path).entries()
    assert rows == [{"domain": "coding", "status": "adopted"}]


def test_export_writes_rendered_markdown(tmp_path: Path) -> None:
    ledger = ExperienceLedger(tmp_path / "experience.jsonl")
    ledger.append(_entry())
    dest = tmp_path / "out" / "EXPERIENCE.md"
    count = ledger.export(dest, domain="coding")
    text = dest.read_text(encoding="utf-8")
    assert count == 1
    assert text.startswith("# Experience — coding")
    assert "deterministic validation" in text
    assert "evidence_refs" in text
    assert "run-1" in text


def test_render_empty_and_no_entry_branches() -> None:
    assert render_experience([], domain="coding") == "# Experience — coding\n\nNo recorded entries.\n"
    rows = [
        {
            "domain": "coding",
            "status": "no_entry",
            "reason": "confounded evidence",
            "evidence_refs": [],
            "edits": [],
        }
    ]
    text = render_experience(rows)
    assert "## NO_ENTRY — coding" in text
    assert "confounded evidence" in text
    assert "evidence_refs" not in text
    assert "run_id" not in text


def test_render_minimal_adopted_branch() -> None:
    rows = [
        {
            "domain": "coding",
            "status": "adopted",
            "cue": "cue",
            "lesson": "lesson",
            "evidence": EVIDENCE,
            "confidence": "low",
            "evidence_refs": ["pack/manifest.json"],
            "edits": [],
        }
    ]
    text = render_experience(rows)
    assert "- status: adopted" in text
    assert "- confidence: low" in text
    assert "- edits:" not in text
    assert "run_id" not in text
