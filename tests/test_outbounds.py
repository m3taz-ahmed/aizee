#!/usr/bin/env python3
"""Tests for runtime/outbounds — bounded tool output with workspace spill."""
from __future__ import annotations

from pathlib import Path

from runtime.outbounds import bound_output


def test_small_output_passes_through(tmp_path: Path):
    result = bound_output("hello world", spill_dir=tmp_path)
    assert not result.truncated
    assert result.text == "hello world"
    assert result.spill_path is None
    assert result.original_lines == 1


def test_exactly_at_cap_passes_through(tmp_path: Path):
    text = "x" * 100
    result = bound_output(text, spill_dir=tmp_path, max_bytes=100, max_lines=1)
    assert not result.truncated


def test_over_bytes_truncates(tmp_path: Path):
    text = "x" * 200
    result = bound_output(text, spill_dir=tmp_path, max_bytes=100, max_lines=500)
    assert result.truncated
    assert result.spill_path is not None
    assert result.spill_path.read_text(encoding="utf-8") == text


def test_over_lines_truncates(tmp_path: Path):
    text = "\n".join(f"line{i}" for i in range(20))
    result = bound_output(text, spill_dir=tmp_path, max_bytes=100_000, max_lines=6)
    assert result.truncated
    assert "OUTPUT TRUNCATED: 20 lines" in result.text


def test_spill_file_naming_sanitizes_tool_name(tmp_path: Path):
    text = "x" * 200
    result = bound_output(text, spill_dir=tmp_path, max_bytes=100, tool_name="bash/output")
    assert result.spill_path is not None
    assert result.spill_path.name.startswith("bash-output-")


def test_spill_file_empty_tool_name_defaults(tmp_path: Path):
    text = "x" * 200
    result = bound_output(text, spill_dir=tmp_path, max_bytes=100, tool_name="")
    assert result.spill_path is not None
    assert result.spill_path.name.startswith("output-")


def test_distinct_outputs_never_collide(tmp_path: Path):
    """Regression for the original 4096-byte prefix hash: shared prefix, different tails."""
    prefix = "x" * 4096
    first = bound_output(prefix + "A" * 200, spill_dir=tmp_path, max_bytes=100)
    second = bound_output(prefix + "B" * 200, spill_dir=tmp_path, max_bytes=100)
    assert first.spill_path is not None and second.spill_path is not None
    assert first.spill_path != second.spill_path
    assert first.spill_path.read_text(encoding="utf-8").endswith("A" * 200)
    assert second.spill_path.read_text(encoding="utf-8").endswith("B" * 200)


def test_identical_outputs_share_spill_path(tmp_path: Path):
    text = "x" * 200
    first = bound_output(text, spill_dir=tmp_path, max_bytes=100)
    second = bound_output(text, spill_dir=tmp_path, max_bytes=100)
    assert first.spill_path == second.spill_path


def test_preview_has_head_and_tail(tmp_path: Path):
    lines = [f"line{i}" for i in range(300)]
    text = "\n".join(lines)
    result = bound_output(text, spill_dir=tmp_path, max_lines=30)
    assert "=== HEAD ===" in result.text
    assert "line0" in result.text
    assert "=== TAIL ===" in result.text
    assert "line299" in result.text
    assert "lines omitted" in result.text


def test_preview_references_spill_path(tmp_path: Path):
    text = "\n".join(f"line{i}" for i in range(300))
    result = bound_output(text, spill_dir=tmp_path, max_lines=30)
    assert "Full output saved to:" in result.text
    assert "grep/sed/head/tail" in result.text


def test_no_tail_when_output_short(tmp_path: Path):
    """Output barely over the byte cap but too few lines for a tail section."""
    text = "line0\nline1" + "x" * 200
    result = bound_output(text, spill_dir=tmp_path, max_bytes=50, max_lines=300)
    assert result.truncated
    # 2 lines total; head_lines >= 1 so no separate tail section survives
    assert "line0" in result.text


def test_head_byte_capped(tmp_path: Path):
    big_line = "y" * 500
    text = big_line + "\n" + "\n".join(f"line{i}" for i in range(300))
    result = bound_output(text, spill_dir=tmp_path, max_lines=90, max_bytes=200)
    head_section = result.text.split("=== HEAD ===")[1]
    assert len(head_section.encode("utf-8")) < 300


def test_tail_byte_capped(tmp_path: Path):
    lines = [f"line{i}" for i in range(200)]
    lines[-1] = "z" * 500
    text = "\n".join(lines)
    result = bound_output(text, spill_dir=tmp_path, max_lines=90, max_bytes=200)
    tail_section = result.text.split("=== TAIL ===")[1]
    assert len(tail_section.encode("utf-8")) < 300


def test_unicode_not_split_mid_codepoint(tmp_path: Path):
    text = "ابت" * 100  # 3-byte Arabic chars
    result = bound_output(text, spill_dir=tmp_path, max_bytes=100)
    assert result.truncated
    # the preview itself must decode cleanly — no replacement chars
    assert "�" not in result.text


def test_spill_dir_created_on_demand(tmp_path: Path):
    nested = tmp_path / "deep" / "spill"
    text = "x" * 200
    result = bound_output(text, spill_dir=nested, max_bytes=100)
    assert nested.exists()
    assert result.spill_path is not None and result.spill_path.exists()


def test_omitted_line_count_accurate(tmp_path: Path):
    lines = [f"line{i}" for i in range(150)]
    text = "\n".join(lines)
    result = bound_output(text, spill_dir=tmp_path, max_lines=30)
    head_lines = 10  # min(30 // 3, 50)
    tail_lines = 10
    omitted = 150 - head_lines - tail_lines
    assert f"[{omitted} lines omitted]" in result.text


def test_multibyte_at_boundary():
    """Char boundary truncation never produces more bytes than the cap."""
    from runtime.outbounds.core import _byte_cap
    text = "a" * 9 + "ا"  # 9 one-byte + 1 three-byte char
    capped = _byte_cap(text, 10)
    assert len(capped.encode("utf-8")) <= 10
    assert capped == "a" * 9


def test_byte_cap_noop_under_cap():
    from runtime.outbounds.core import _byte_cap
    assert _byte_cap("short", 100) == "short"
