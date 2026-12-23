#!/usr/bin/env python3
"""Document-conversion MCP tools: governed local document → Markdown.

Thin MCP surface over :mod:`runtime.document_ingest` — all governance
(isolation, allowlist, caps, timeout, audit) lives in the runtime module;
these tools only clamp inputs and serialize results. The upstream
``markitdown-mcp`` server is deliberately NOT exposed: it accepts arbitrary
file/http/data URIs with no authentication. Here only local paths convert,
never URIs.
"""

from __future__ import annotations

import json

from aizee_mcp._compat import FastMCP

# MCP responses land in the agent's context window — the default cap is far
# below the library ceiling so a conversion cannot silently blow up the
# caller's context. Callers may raise it deliberately up to the hard cap.
_DEFAULT_MAX_CHARS = 100_000
_HARD_MAX_CHARS = 2_000_000
_MAX_TIMEOUT = 600.0


def _clamp_timeout(value: float) -> float:
    try:
        return max(5.0, min(float(value), _MAX_TIMEOUT))
    except (TypeError, ValueError):
        return 120.0


def _clamp_chars(value: int) -> int:
    try:
        return max(1024, min(int(value), _HARD_MAX_CHARS))
    except (TypeError, ValueError):
        return _DEFAULT_MAX_CHARS


def register_document_tools(mcp: FastMCP) -> None:
    """Register document-conversion tools."""

    @mcp.tool()
    def convert_document(path: str, timeout: float = 120.0, max_chars: int = _DEFAULT_MAX_CHARS) -> str:
        """Convert a LOCAL document (PDF/DOCX/PPTX/XLSX/EPUB/HTML/CSV/...) to Markdown.

        Runs in an isolated tool venv subprocess — never in-process. Local
        paths only: URIs, plugins, and cloud services are not reachable
        through this tool. Scanned PDFs return needs_ocr instead of silent
        empty text. Install the backend with: aizee deps install markitdown
        """
        from runtime.document_ingest import convert_document as _convert

        from aizee_mcp.tools.common import root

        result = _convert(
            path,
            root=root(),
            timeout_s=_clamp_timeout(timeout),
            max_output_chars=_clamp_chars(max_chars),
        )
        return json.dumps(result.to_dict(), ensure_ascii=False)

    @mcp.tool()
    def document_converter_status() -> str:
        """Check whether the isolated markitdown tool venv is installed and usable."""
        from runtime.document_ingest import tool_status

        return json.dumps(tool_status(), ensure_ascii=False)


register = register_document_tools
