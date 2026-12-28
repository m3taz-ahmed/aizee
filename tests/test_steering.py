#!/usr/bin/env python3
"""Tests for runtime/steering — mid-run operator guidance inbox."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from runtime.steering import (
    KINDS,
    SteeringError,
    SteeringInbox,
    format_guidance,
    validate_message,
)

# -- validation ----------------------------------------------------------------


def test_validate_rejects_empty_text():
    with pytest.raises(SteeringError, match="non-empty"):
        validate_message("guidance", "  ", "normal")


def test_validate_rejects_bad_priority():
    with pytest.raises(SteeringError, match="priority"):
        validate_message("guidance", "text", "critical")


def test_validate_rejects_multiline_kind():
    with pytest.raises(SteeringError, match="kind"):
        validate_message("evil\nkind", "text", "normal")


def test_validate_accepts_known_kinds():
    for kind in KINDS:
        validate_message(kind, "text", "normal")


def test_validate_unknown_kind_falls_through():
    validate_message("custom-kind", "text", "urgent")


# -- post + drain round-trip -----------------------------------------------------


def test_post_writes_jsonl(tmp_path: Path):
    inbox = SteeringInbox(tmp_path)
    inbox.post("focus on the API surface", kind="hint")
    lines = inbox.inbox_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    parsed = json.loads(lines[0])
    assert parsed["kind"] == "hint"
    assert parsed["text"] == "focus on the API surface"
    assert parsed["posted_at"] > 0


def test_post_extra_fields_preserved(tmp_path: Path):
    inbox = SteeringInbox(tmp_path)
    inbox.post("drop obj-42", kind="abort_objective", objective_id="obj-42")
    parsed = json.loads(inbox.inbox_path.read_text(encoding="utf-8").splitlines()[0])
    assert parsed["objective_id"] == "obj-42"


def test_drain_returns_and_clears(tmp_path: Path):
    inbox = SteeringInbox(tmp_path)
    inbox.post("first")
    inbox.post("second", priority="high")
    messages = inbox.drain()
    assert len(messages) == 2
    assert inbox.inbox_path.read_text(encoding="utf-8") == ""
    assert inbox.pending_count() == 0


def test_drain_archives_with_consumed_at(tmp_path: Path):
    inbox = SteeringInbox(tmp_path)
    inbox.post("archived message")
    inbox.drain()
    archive_lines = inbox.archive_path.read_text(encoding="utf-8").splitlines()
    assert len(archive_lines) == 1
    parsed = json.loads(archive_lines[0])
    assert parsed["consumed_at"] > 0
    assert parsed["text"] == "archived message"


def test_drain_empty_inbox(tmp_path: Path):
    inbox = SteeringInbox(tmp_path)
    assert inbox.drain() == []


def test_drain_blank_inbox_file(tmp_path: Path):
    inbox = SteeringInbox(tmp_path)
    tmp_path.mkdir(parents=True, exist_ok=True)
    inbox.inbox_path.write_text("   \n", encoding="utf-8")
    assert inbox.drain() == []


def test_drain_no_inbox_file(tmp_path: Path):
    inbox = SteeringInbox(tmp_path / "nonexistent")
    assert inbox.drain() == []
    assert inbox.pending_count() == 0


def test_corrupt_lines_dropped_not_blocking(tmp_path: Path):
    inbox = SteeringInbox(tmp_path)
    tmp_path.mkdir(parents=True, exist_ok=True)
    inbox.inbox_path.write_text(
        '{"kind": "hint", "text": "good"}\nnot json at all\n{"kind": "hint", "text": "also good"}\n',
        encoding="utf-8",
    )
    messages = inbox.drain()
    assert len(messages) == 2


def test_all_corrupt_lines_not_cleared(tmp_path: Path):
    inbox = SteeringInbox(tmp_path)
    tmp_path.mkdir(parents=True, exist_ok=True)
    inbox.inbox_path.write_text("garbage\n", encoding="utf-8")
    assert inbox.drain() == []


def test_non_dict_json_dropped(tmp_path: Path):
    inbox = SteeringInbox(tmp_path)
    tmp_path.mkdir(parents=True, exist_ok=True)
    inbox.inbox_path.write_text('[1, 2, 3]\n{"kind": "hint", "text": "kept"}\n', encoding="utf-8")
    assert len(inbox.drain()) == 1


def test_archive_failure_preserves_inbox(tmp_path: Path, monkeypatch):
    inbox = SteeringInbox(tmp_path)
    inbox.post("must survive")

    original_open = Path.open

    def failing_open(self, mode="r", **kwargs):
        if self.name == "archive.jsonl" and "a" in mode:
            raise OSError("disk full")
        return original_open(self, mode, **kwargs)

    monkeypatch.setattr(Path, "open", failing_open)
    assert inbox.drain() == []
    monkeypatch.undo()
    assert inbox.pending_count() == 1  # messages survive for the next turn


def test_pending_count_unreadable(tmp_path: Path, monkeypatch):
    inbox = SteeringInbox(tmp_path)
    inbox.post("one")
    monkeypatch.setattr(Path, "read_text", lambda *a, **k: (_ for _ in ()).throw(OSError("denied")))
    assert inbox.pending_count() == 0


def test_drain_unreadable_inbox(tmp_path: Path, monkeypatch):
    inbox = SteeringInbox(tmp_path)
    inbox.post("one")
    monkeypatch.setattr(Path, "read_text", lambda *a, **k: (_ for _ in ()).throw(OSError("denied")))
    assert inbox.drain() == []


# -- formatting ------------------------------------------------------------------


def test_format_guidance_all_kinds():
    messages = [
        {"kind": "reprioritize", "text": "obj-9 first"},
        {"kind": "exclude", "text": "10.0.0.5"},
        {"kind": "credential", "text": "api token in keyring"},
        {"kind": "hint", "text": "try the staging endpoint"},
        {"kind": "abort_objective", "text": "obj-7"},
        {"kind": "guidance", "text": "be careful", "priority": "high"},
        {"kind": "unknown-custom", "text": "fallback formatting"},
    ]
    rendered = format_guidance(messages)
    assert "**REPRIORITIZE**: obj-9 first" in rendered
    assert "**NEW EXCLUSION**: 10.0.0.5" in rendered
    assert "do NOT touch" in rendered
    assert "**CREDENTIAL PROVIDED**" in rendered
    assert "**OPERATOR HINT**: try the staging endpoint" in rendered
    assert "**ABORT OBJECTIVE**: obj-7" in rendered
    assert "**GUIDANCE** [high]: be careful" in rendered
    assert "**GUIDANCE** [normal]: fallback formatting" in rendered


def test_format_guidance_missing_fields_default():
    rendered = format_guidance([{}])
    assert "**GUIDANCE** [normal]:" in rendered


def test_post_creates_directory(tmp_path: Path):
    inbox = SteeringInbox(tmp_path / "deep" / "nested")
    inbox.post("hello")
    assert inbox.inbox_path.exists()


def test_blank_interior_lines_skipped(tmp_path: Path):
    inbox = SteeringInbox(tmp_path)
    tmp_path.mkdir(parents=True, exist_ok=True)
    inbox.inbox_path.write_text(
        '{"kind": "hint", "text": "one"}\n\n{"kind": "hint", "text": "two"}\n',
        encoding="utf-8",
    )
    assert len(inbox.drain()) == 2


def test_clear_failure_still_returns_messages(tmp_path: Path, monkeypatch):
    inbox = SteeringInbox(tmp_path)
    inbox.post("delivered despite failed clear")
    original_write = Path.write_text

    def failing_write(self, data, **kwargs):
        if self.name == "inbox.jsonl":
            raise OSError("readonly fs")
        return original_write(self, data, **kwargs)

    monkeypatch.setattr(Path, "write_text", failing_write)
    messages = inbox.drain()
    assert len(messages) == 1  # archive-first ordering means delivery already happened
