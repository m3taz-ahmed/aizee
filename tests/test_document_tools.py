"""Tests for aizee_mcp.tools.document_tools - MCP tool registration + dispatch."""

from __future__ import annotations

import json
from typing import Any

import pytest

import runtime.document_ingest as di
from aizee_mcp._compat import FastMCP
from aizee_mcp.tools.document_tools import register_document_tools
from runtime.document_ingest import ConversionResult


def _tools() -> dict[str, Any]:
    m = FastMCP("t")
    register_document_tools(m)
    mgr = getattr(m, "_tool_manager", None) or getattr(m, "tool_manager", None)
    tools = getattr(mgr, "_tools", None) or getattr(mgr, "tools", None)
    assert isinstance(tools, dict)
    return tools


def _fn(tools: dict[str, Any], name: str) -> Any:
    t = tools[name]
    return getattr(t, "fn", None) or getattr(t, "function", None) or t


def test_clamp_timeout_branches() -> None:
    from aizee_mcp.tools.document_tools import _clamp_timeout

    assert _clamp_timeout("bad") == 120.0  # type: ignore[arg-type]
    assert _clamp_timeout(None) == 120.0  # type: ignore[arg-type]
    assert _clamp_timeout(1.0) == 5.0
    assert _clamp_timeout(99999.0) == 600.0
    assert _clamp_timeout(60.0) == 60.0


def test_clamp_chars_branches() -> None:
    from aizee_mcp.tools.document_tools import _clamp_chars

    assert _clamp_chars("bad") == 100_000  # type: ignore[arg-type]
    assert _clamp_chars(None) == 100_000  # type: ignore[arg-type]
    assert _clamp_chars(3) == 1024
    assert _clamp_chars(99_000_000) == 2_000_000
    assert _clamp_chars(50_000) == 50_000


def test_registers_tools() -> None:
    tools = _tools()
    assert "convert_document" in tools
    assert "document_converter_status" in tools


def test_convert_document_tool_serializes_result(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}

    def fake_convert(path, root=None, *, timeout_s, max_output_chars, runner=None):
        captured["path"] = path
        captured["timeout_s"] = timeout_s
        captured["max_output_chars"] = max_output_chars
        return ConversionResult(ok=True, markdown="# hi", output_chars=4)

    monkeypatch.setattr(di, "convert_document", fake_convert)
    out = json.loads(_fn(_tools(), "convert_document")("some.pdf", timeout=30.0, max_chars=5000))
    assert out["ok"] is True
    assert out["markdown"] == "# hi"
    assert captured["path"] == "some.pdf"
    assert captured["timeout_s"] == 30.0
    assert captured["max_output_chars"] == 5000


def test_convert_document_tool_clamps_inputs(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}

    def fake_convert(path, root=None, *, timeout_s, max_output_chars, runner=None):
        captured["timeout_s"] = timeout_s
        captured["max_output_chars"] = max_output_chars
        return ConversionResult(ok=False, error="file_not_found")

    monkeypatch.setattr(di, "convert_document", fake_convert)
    out = json.loads(_fn(_tools(), "convert_document")("some.pdf", timeout=99999.0, max_chars=99_000_000))
    assert out["ok"] is False
    assert captured["timeout_s"] == 600.0
    assert captured["max_output_chars"] == 2_000_000


def test_converter_status_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(di, "tool_status", lambda: {"ok": True, "venv": "x", "pin": "y"})
    out = json.loads(_fn(_tools(), "document_converter_status")())
    assert out["ok"] is True
    assert out["venv"] == "x"
