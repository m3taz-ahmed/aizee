#!/usr/bin/env python3
"""Proof receipts — before/after evidence for small fixes and features.

Ported from the 100x-engineer-skill study (``lib/proof.mjs``): "it works"
is something that happened, not something the agent remembers. The manager
runs the commands itself and keeps what they did:

1. **Start** — ``fix`` or ``feature`` with the owner's ask in their words;
   the working tree is snapshotted as a git tree id.
2. **Try** — every try records exit code, output tail, and the tree hash
   at that moment. ``--before`` tries capture the bug; ``--check`` tries
   are the project's own checks and never count as using the result.
3. **Finish** — refuses unless: a non-check after-try passes, no try is
   stale (files unchanged since), a fix shows fail-then-pass on *different*
   trees (same tree = flaky, not fixed), the files actually changed, and
   ``not_checked`` is declared (``"nothing"`` when nothing is left).
4. **Receipt** — a markdown table of Tried/Before/After, sealed on disk.
"""

from __future__ import annotations

from runtime.proof.manager import ProofManager
from runtime.proof.models import (
    PROOF_DIR,
    Proof,
    ProofError,
    ProofKind,
    ProofState,
    ProofTry,
)

__all__ = [
    "PROOF_DIR",
    "Proof",
    "ProofError",
    "ProofKind",
    "ProofManager",
    "ProofState",
    "ProofTry",
]
