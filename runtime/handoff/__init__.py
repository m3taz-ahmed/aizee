#!/usr/bin/env python3
"""Context-reset handoff — ported from 100x ``lib/handoff.mjs``.

A handoff is a fresh start with a note, never a summary of the old thread.
The note is validated (real content in every section, agreement with
STATE.md, a command in backticks as the first action), the handoff is
tied to a clean tree and a boundary commit, staleness is detected when
HEAD moves before the resume, resuming while a watchdog is armed is
refused, and the resumed note is framed as the run's own notes — never
new orders from the owner.
"""

from __future__ import annotations

from runtime.handoff.manager import (
    RESUME_TRUST,
    SECTIONS,
    HandoffError,
    HandoffManager,
    note_problems,
)

__all__ = ["RESUME_TRUST", "SECTIONS", "HandoffError", "HandoffManager", "note_problems"]
