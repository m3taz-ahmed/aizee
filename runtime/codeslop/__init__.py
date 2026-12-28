#!/usr/bin/env python3
"""Code/prose AI-slop detection — deterministic, model-free.

Ported from the bittersecurity/decepticon study (``docs/QUALITY_BAR.md``):
the AI-slop signature catalog that project closes PRs over, as a scanner
for Python code and prose. Complements ``runtime/design_slop_verifier.py``
(HTML/CSS design output) — this package covers the other two surfaces an
unedited model diff slops onto: code structure and English prose.

Floor findings are never shippable; reflex findings are the unguided-model
defaults waivable on the record with ``# slop-waive:<rule-id> <reason>``;
finish findings are craft advisories.
"""
from __future__ import annotations

from runtime.codeslop.models import (
    CodeSlopError,
    SlopFinding,
    SlopKind,
    SlopReport,
    SlopTier,
)
from runtime.codeslop.scanner import (
    format_report,
    scan_markdown_source,
    scan_path,
    scan_python_source,
)

__all__ = [
    "CodeSlopError",
    "SlopFinding",
    "SlopKind",
    "SlopReport",
    "SlopTier",
    "format_report",
    "scan_markdown_source",
    "scan_path",
    "scan_python_source",
]
