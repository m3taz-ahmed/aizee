#!/usr/bin/env python3
"""Verification ledger — properties that prove themselves by failing.

Ported from the 100x-engineer-skill study (``lib/verify.mjs`` +
``lib/mutate.mjs``), adapted to Python (ast-based mutation). The doctrine:
**a property that never failed proves nothing.**

The ledger lives in the project, next to the code and tracked by git, so
it travels with every branch:

- ``verify/ledger.tsv`` — what is claimed now: one row per property, with
  the code it covers and a hash of that code.
- ``verify/history.tsv`` — every add/run/sync/amend/retire, appended and
  never rewritten.
- ``verify/red/<id>.txt`` — the failing run on a seeded defect. Rows are
  ``holds`` only when green, current, and proven red-capable.
"""

from __future__ import annotations

from runtime.verifyledger.engine import VerifyLedger
from runtime.verifyledger.models import (
    KINDS,
    LEVELS,
    LedgerError,
    LedgerRow,
    RowState,
)

__all__ = [
    "KINDS",
    "LEVELS",
    "LedgerError",
    "LedgerRow",
    "RowState",
    "VerifyLedger",
]
