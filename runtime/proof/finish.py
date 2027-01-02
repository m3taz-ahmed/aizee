#!/usr/bin/env python3
"""Finish mixin — the gate that refuses "done" without proof.

Ported from 100x ``finishProof``: closing a proof is not a claim, it is
an audit of the recorded tries. Every problem is named in plain words so
the agent knows exactly what is still missing.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from runtime.proof.models import Proof, ProofError, ProofKind, ProofTry
from runtime.proof.receipt import build_receipt

_logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _one_line(text: str) -> str:
    import re

    return re.sub(r"\s+", " ", str(text)).strip()


def outcome(entry: ProofTry) -> str:
    """One plain-words outcome for error messages and the receipt."""
    if entry.inconclusive:
        reason = entry.inconclusive_reason[:60] if entry.inconclusive_reason else "no reason given"
        return f"inconclusive ({reason})"
    if entry.shot:
        return "seen"
    if entry.timed_out:
        return "never ended"
    if entry.passed:
        return "works"
    if entry.exit == 0:
        return f'the output lacks "{entry.expect[:40]}"'
    return f"fails, exit {entry.exit}"


class FinishMixin:
    """The finish gate for :class:`ProofManager` (host attrs via MRO).

    Host attributes/methods are provided by the manager; the declarations
    below exist so type checkers can verify attribute access.
    """

    project_root: Path
    proofs_dir: Path

    def pick(self, proof_id: str | None = None) -> Proof:  # pragma: cover - host impl
        raise NotImplementedError

    def _save(self, proof: Proof) -> None:  # pragma: cover - host impl
        raise NotImplementedError

    def _snapshot(self) -> str | None:  # pragma: cover - host impl
        raise NotImplementedError

    def _changed(self, from_tree: str | None, to_tree: str | None) -> list[str] | None:  # pragma: cover
        raise NotImplementedError

    @staticmethod
    def _must_be_open(proof: Proof) -> Proof:  # pragma: cover - host impl
        raise NotImplementedError

    # -- the gate ------------------------------------------------------------

    def finish(
        self,
        proof_id: str | None = None,
        not_checked: list[str] | None = None,
        review: dict[str, Any] | None = None,
        no_review: str = "",
        failure_path: str = "",
        no_failure_path: str = "",
        no_wire: str = "",
    ) -> dict[str, Any]:
        """Close the proof and write the receipt — or refuse, naming why.

        ``not_checked`` is mandatory: each entry is something not verified;
        pass ``["nothing"]`` when nothing is left unchecked. Features get
        one second look: ``review`` records it, ``no_review`` says why it
        could not happen — silence is not an option.

        The wired end-to-end standard (ported from decepticon): compiling
        is not works, tests passing is not wired. At least one passing
        non-check try must be marked ``wired`` — executed through the real
        runtime surface — or the finisher declares why no wire-through
        applies with ``no_wire``. The failure path is verified, not assumed:
        ``failure_path`` names what failure mode was exercised and how;
        ``no_failure_path`` says why none applies. Silence is not an option.
        """
        proof = self._must_be_open(self.pick(proof_id))
        errors = self._gate_errors(proof, review, no_review, failure_path, no_failure_path, no_wire)
        gaps = [_one_line(g) for g in (not_checked or []) if _one_line(g)]
        if not gaps:
            errors.append(
                "say what you did not check with --not-checked \"<what>\", once for each — "
                "when nothing is left, --not-checked nothing"
            )
        if errors:
            raise ProofError(
                "NOT_PROVEN",
                f"not proven yet — {len(errors)} problem(s).\n" + "\n".join(f"- {e}." for e in errors),
                {"problems": errors, "proof": proof.id},
            )
        normalized = [] if [g.lower() for g in gaps] == ["nothing"] else gaps
        proof.finished_at = _now()
        proof.changed = self._changed(proof.start, self._snapshot())
        proof.review = self._review_record(proof, review, no_review)
        proof.wired = self._wired_record(proof, no_wire)
        proof.failure_path = self._failure_path_record(failure_path, no_failure_path)
        proof.not_checked = normalized
        self._save(proof)
        receipt = build_receipt(proof, self.proofs_dir, full=True)
        (self.proofs_dir / proof.id / "RECEIPT.md").write_text(receipt, encoding="utf-8")
        return {"proof": proof.id, "receipt": build_receipt(proof, self.proofs_dir)}

    # -- validation pieces -----------------------------------------------------

    def _gate_errors(
        self, proof: Proof, review: dict[str, Any] | None, no_review: str,
        failure_path: str = "", no_failure_path: str = "", no_wire: str = "",
    ) -> list[str]:
        errors: list[str] = []
        tree = self._snapshot()
        before, after = proof.latest(before=True), proof.latest(before=False)
        used = [entry for entry in after.values() if not entry.check and not entry.inconclusive]
        if not used:
            errors.append(
                "nothing shows it works yet — use the result the way the owner would "
                "and record it with `aizee proof try`; the project's own checks (--check) do not count"
            )
        for entry in after.values():
            if entry.inconclusive:
                errors.append(
                    f'"{entry.what}" is inconclusive ({outcome(entry)}) — the try produced no verdict; '
                    "run it again when the environment can decide"
                )
            elif not entry.passed:
                errors.append(f'"{entry.what}" still fails ({outcome(entry)})')
        errors.extend(self._staleness_errors(tree, after))
        if proof.kind is ProofKind.FIX:
            errors.extend(self._fix_pair_errors(proof, before, after))
        changed = self._changed(proof.start, tree)
        if changed is not None and not changed:
            errors.append("no file differs from when this task began, so there is no change to prove")
        review_error = self._review_error(proof, review, no_review)
        if review_error:
            errors.append(review_error)
        wired_error = self._wired_error(proof, no_wire)
        if wired_error:
            errors.append(wired_error)
        failure_error = self._failure_path_error(failure_path, no_failure_path)
        if failure_error:
            errors.append(failure_error)
        return errors

    # -- the wired end-to-end standard -----------------------------------------

    @staticmethod
    def _wired_passing(proof: Proof) -> list[ProofTry]:
        after = proof.latest(before=False)
        return [
            entry for entry in after.values()
            if entry.wired and not entry.check and entry.passed and not entry.inconclusive
        ]

    def _wired_error(self, proof: Proof, no_wire: str) -> str | None:
        if self._wired_passing(proof) or _one_line(no_wire):
            return None
        return (
            "nothing shows the change wired end-to-end — tests passing is not wired: "
            "run the real surface the owner touches and record it with `aizee proof try ... --wired`, "
            "or, when no wire-through applies to this change, say why with --no-wire '<why>'"
        )

    @staticmethod
    def _wired_record(proof: Proof, no_wire: str) -> dict[str, Any]:
        wired = FinishMixin._wired_passing(proof)
        if wired:
            return {"met": True, "tries": [entry.n for entry in wired]}
        return {"met": False, "why": _one_line(no_wire)}

    @staticmethod
    def _failure_path_error(failure_path: str, no_failure_path: str) -> str | None:
        if _one_line(failure_path) or _one_line(no_failure_path):
            return None
        return (
            "the failure path is verified, not assumed — pass --failure-path "
            "'<what breaks and how you watched it break>', or, when no failure mode "
            "applies to this change, say why with --no-failure-path '<why>'"
        )

    @staticmethod
    def _failure_path_record(failure_path: str, no_failure_path: str) -> dict[str, Any]:
        if _one_line(failure_path):
            return {"verified": True, "what": _one_line(failure_path)}
        return {"verified": False, "why": _one_line(no_failure_path)}

    def _staleness_errors(self, tree: str | None, after: dict[str, ProofTry]) -> list[str]:
        stale = [entry for entry in after.values() if tree and entry.tree != tree]
        if not stale:
            return []
        files = self._changed(stale[0].tree, tree)
        detail = ""
        if files:
            shown = ", ".join(files[:5])
            more = f" and {len(files) - 5} more" if len(files) > 5 else ""
            detail = f" ({shown}{more})"
        word = "try" if len(stale) == 1 else "tries"
        return [
            f"the files changed after {len(stale)} {word}{detail} — "
            "run `aizee proof again`, and take each picture again"
        ]

    def _fix_pair_errors(
        self, proof: Proof, before: dict[str, ProofTry], after: dict[str, ProofTry]
    ) -> list[str]:
        for key, entry in after.items():
            red = before.get(key)
            if red is None or entry.check:
                continue
            if red.tree and red.tree == entry.tree:
                continue  # fail-then-pass on the same files is flaky, not fixed
            if red.shot:
                if not self._same_picture(proof, red, entry):
                    return []
            elif not red.passed and not red.inconclusive:
                return []
        return [
            "nothing shows the bug and then shows it gone — record the same steps twice: "
            "`aizee proof try \"<steps>\" --before --run \"<command>\"` on the old code, where it has to fail, "
            "and the same command without --before on the new code; for a screen, use the same words "
            "with --shot, before and after"
        ]

    def _same_picture(self, proof: Proof, red: ProofTry, entry: ProofTry) -> bool:
        try:
            a = (self.proofs_dir / proof.id / red.shot).read_bytes()
            b = (self.proofs_dir / proof.id / entry.shot).read_bytes()
        except OSError:
            return False
        return a == b

    def _review_error(
        self, proof: Proof, review: dict[str, Any] | None, no_review: str
    ) -> str | None:
        if review or _one_line(no_review):
            return None
        if proof.kind is ProofKind.FIX:
            return None
        return (
            "a feature gets one second look — pass --review \"<who looked and what they found>\" "
            "or, when no second look can happen, say why with --no-review \"<why>\""
        )

    @staticmethod
    def _review_record(
        proof: Proof, review: dict[str, Any] | None, no_review: str
    ) -> dict[str, Any]:
        if review:
            return {"looked": True, **review}
        return {"looked": False, "why": _one_line(no_review) or "not required for a fix"}


