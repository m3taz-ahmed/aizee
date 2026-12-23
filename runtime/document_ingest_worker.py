#!/usr/bin/env python3
"""Isolated MarkItDown conversion worker — runs ONLY in the tool venv.

This script is the child half of :mod:`runtime.document_ingest`. It is
invoked as a subprocess by the parent wrapper::

    <venv-python> document_ingest_worker.py --file <path> [--max-output-chars N]

and prints exactly one line of JSON to stdout::

    {"ok": true, "markdown": "...", "title": "...", "truncated": false}

Design constraints:

  * **Self-contained** — the tool venv has markitdown but NOT aiZee, so this
    module must import nothing outside the stdlib at module level. The
    markitdown import itself is deferred into ``build_converter`` so the
    parent test-suite can import and unit-test this module without the
    heavy dependency tree (magika/onnxruntime/pandas).
  * **Stdout is the protocol** — nothing but the single JSON line may be
    written to stdout; diagnostics go to stderr. JSON is ascii-safe so the
    Windows console encoding cannot corrupt it.
  * **Plugins stay disabled** — entry-point plugins are arbitrary code
    execution; conversions run with ``enable_plugins=False`` always.
  * **Bounded output** — the worker truncates markdown at
    ``--max-output-chars`` and flags it, so a hostile or pathological
    document cannot flood the parent's memory through the pipe.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

# Bounded stderr detail in error payloads — a parser exception chain can be
# kilobytes of noise; the parent only needs enough to classify the failure.
_MAX_ERROR_CHARS = 500


def build_converter() -> Any:
    """Construct a hardened MarkItDown instance (lazy heavy import).

    Plugins are never enabled: they execute arbitrary entry-point code.
    Archive/PDF resource limits ride at upstream defaults (zip-bomb and
    PDF input/output bounds); the constructor is explicit so a future
    upstream default change cannot silently widen the blast radius.
    """
    from markitdown import ArchiveLimits, MarkItDown, PdfLimits

    return MarkItDown(
        enable_plugins=False,
        archive_limits=ArchiveLimits(),
        pdf_limits=PdfLimits(),
    )


def convert_file(path: Path, converter: Any, max_output_chars: int) -> dict[str, Any]:
    """Convert ``path`` with an already-built converter. Returns the wire dict.

    Kept separate from :func:`build_converter` so unit tests can inject a
    fake converter and exercise every branch without markitdown installed.
    """
    try:
        result = converter.convert_local(str(path))
    except Exception as exc:
        return {
            "ok": False,
            "error": "conversion_failed",
            "detail": f"{type(exc).__name__}: {exc}"[:_MAX_ERROR_CHARS],
        }
    markdown = getattr(result, "markdown", "") or ""
    title = getattr(result, "title", None) or ""
    truncated = len(markdown) > max_output_chars
    if truncated:
        markdown = markdown[:max_output_chars]
    return {
        "ok": True,
        "markdown": markdown,
        "title": title,
        "truncated": truncated,
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entry: parse args, convert, emit exactly one JSON line on stdout."""
    parser = argparse.ArgumentParser(prog="document_ingest_worker")
    parser.add_argument("--file", required=True, help="local document path to convert")
    parser.add_argument("--max-output-chars", type=int, default=2_000_000)
    args = parser.parse_args(argv)

    path = Path(args.file)
    if not path.is_file():
        payload: dict[str, Any] = {"ok": False, "error": "file_not_found", "detail": str(path)}
    else:
        try:
            converter = build_converter()
        except Exception as exc:
            payload = {
                "ok": False,
                "error": "converter_unavailable",
                "detail": f"{type(exc).__name__}: {exc}"[:_MAX_ERROR_CHARS],
            }
        else:
            payload = convert_file(path, converter, max(1024, args.max_output_chars))
    # ensure_ascii (default) keeps the line ascii-safe: the parent decodes
    # utf-8 but the Windows console codepage cannot mangle pure ascii.
    sys.stdout.write(json.dumps(payload) + "\n")
    sys.stdout.flush()
    return 0 if payload.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
