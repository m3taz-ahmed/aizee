#!/usr/bin/env python3
"""Mechanical enforcement of banned patterns — doctrine as a scanner.

Ported from the bittersecurity/decepticon study (``.semgrep/decepticon-rules.yml``).
"""
from __future__ import annotations

from runtime.guardrules.core import (
    DEFAULT_CONFIG,
    GuardConfig,
    GuardReport,
    GuardViolation,
    format_report,
    scan_path,
    scan_python_source,
)

__all__ = [
    "DEFAULT_CONFIG",
    "GuardConfig",
    "GuardReport",
    "GuardViolation",
    "format_report",
    "scan_path",
    "scan_python_source",
]
