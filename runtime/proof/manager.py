#!/usr/bin/env python3
"""ProofManager — owns the ``.task/proofs/`` receipt state for a project.

Lifecycle: ``start`` → ``try_command``/``try_shot`` (any order, before and
after the change) → ``finish`` (refuses without proof) or ``drop``.
Every state mutation re-seals; every read verifies the seal.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import config
from runtime.image_inspect import inspect_image
from runtime.proof import sealing
from runtime.proof.finish import FinishMixin
from runtime.proof.gittree import changed_files, head_commit, snapshot
from runtime.proof.models import (
    PROOF_DIR,
    TRY_TIMEOUT_S,
    Proof,
    ProofError,
    ProofKind,
    ProofState,
    ProofTry,
)
from runtime.proof.runner import did_not_run, last_line, run_command
from runtime.task_contract.models import TASK_DIR

_logger = logging.getLogger(__name__)

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_MAX_OUTPUT_KEEP = 4000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _one_line(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


class ProofManager(FinishMixin):
    """Create, record, and close proof receipts for one project."""

    def __init__(self, project_root: Path, state_dir: Path | None = None) -> None:
        self.project_root = Path(project_root)
        self.proofs_dir = self.project_root / TASK_DIR / PROOF_DIR
        if state_dir is None:
            state_dir = Path(config.discover_root()) / "state"
        self._seal_key = sealing.load_key(state_dir)

    # -- persistence ------------------------------------------------------

    def _proof_file(self, proof_id: str) -> Path:
        if not _ID_RE.match(proof_id):
            raise ProofError("INVALID_ID", f"invalid proof id '{proof_id}'", {"id": proof_id})
        return self.proofs_dir / proof_id / "proof.json"

    def _save(self, proof: Proof) -> None:
        target = self._proof_file(proof.id)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(proof.to_dict(), sort_keys=True, ensure_ascii=False)
        sealed = {**proof.to_dict(), "_seal": sealing.seal(payload.encode("utf-8"), self._seal_key)}
        fd, tmp = tempfile.mkstemp(dir=str(target.parent), suffix=".tmp", prefix="proof-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(sealed, f, indent=2, ensure_ascii=False)
            os.replace(tmp, target)
        except OSError as exc:
            with contextlib.suppress(OSError):
                Path(tmp).unlink()
            raise ProofError("PROOF_SAVE_FAILED", f"cannot persist proof: {exc}") from exc

    def get(self, proof_id: str) -> Proof:
        file = self._proof_file(proof_id)
        if not file.exists():
            raise ProofError(
                "PROOF_NOT_FOUND", f"no proof called '{proof_id}' here", {"id": proof_id}
            )
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProofError("PROOF_CORRUPT", f"cannot parse {file}: {exc}") from exc
        seal_hex = str(data.pop("_seal", ""))
        payload = json.dumps(data, sort_keys=True, ensure_ascii=False)
        if not sealing.verify(payload.encode("utf-8"), seal_hex, self._seal_key):
            raise ProofError(
                "PROOF_UNSEALED",
                f"{file} was changed by hand or comes from another machine, "
                "so it proves nothing — start again with `aizee proof start`",
                {"id": proof_id},
            )
        return Proof.from_dict(data)

    def list_proofs(self) -> list[Proof]:
        if not self.proofs_dir.exists():
            return []
        found = []
        for entry in sorted(self.proofs_dir.iterdir()):
            if entry.is_dir() and (entry / "proof.json").exists():
                with contextlib.suppress(ProofError):
                    found.append(self.get(entry.name))
        return sorted(found, key=lambda p: p.started_at)

    def pick(self, proof_id: str | None = None) -> Proof:
        """The proof a command means: the one named, or the only open one."""
        if proof_id:
            return self.get(proof_id)
        open_proofs = [p for p in self.list_proofs() if p.state is ProofState.OPEN]
        if not open_proofs:
            raise ProofError(
                "NO_OPEN_PROOF",
                "no proof is open — begin with `aizee proof start fix|feature \"<the ask>\"`",
            )
        if len(open_proofs) > 1:
            ids = ", ".join(p.id for p in open_proofs)
            raise ProofError(
                "AMBIGUOUS_PROOF",
                f"more than one proof is open: {ids} — pass --id, or close one with `aizee proof drop`",
                {"open": [p.id for p in open_proofs]},
            )
        return open_proofs[0]

    @staticmethod
    def _must_be_open(proof: Proof) -> Proof:
        if proof.state is not ProofState.OPEN:
            raise ProofError(
                "PROOF_CLOSED",
                f"proof '{proof.id}' is already {proof.state.value} — start another",
                {"id": proof.id, "state": proof.state.value},
            )
        return proof

    # -- lifecycle: start --------------------------------------------------

    def start(self, kind: str, ask: str) -> Proof:
        ask_flat = _one_line(ask)
        try:
            kind_enum = ProofKind(kind)
        except ValueError as exc:
            raise ProofError("INVALID_KIND", f"kind must be fix|feature, got '{kind}'") from exc
        if not ask_flat:
            raise ProofError(
                "ASK_REQUIRED", "say what the owner asked, in their words"
            )
        slug = re.sub(r"[^a-z0-9]+", "-", ask_flat.lower())[:40].strip("-") or "task"
        base = f"{kind_enum.value}-{'-'.join(slug.split('-')[:4])}"
        proof_id, n = base, 2
        while (self.proofs_dir / proof_id).exists():
            proof_id, n = f"{base}-{n}", n + 1
        proof = Proof(
            id=proof_id,
            kind=kind_enum,
            ask=ask_flat,
            started_at=_now(),
            in_git=head_commit(self.project_root) != "",
            commit=head_commit(self.project_root),
            start=self._snapshot(),
        )
        self._save(proof)
        return proof

    # -- lifecycle: tries ----------------------------------------------------

    def _snapshot(self) -> str | None:
        return snapshot(self.project_root, self.proofs_dir / "objects")

    def _changed(self, from_tree: str | None, to_tree: str | None) -> list[str] | None:
        return changed_files(self.project_root, self.proofs_dir / "objects", from_tree, to_tree)

    def try_command(
        self,
        proof_id: str | None,
        what: str,
        run: str,
        expect: str = "",
        before: bool = False,
        check: bool = False,
        wired: bool = False,
        cwd: str = ".",
        timeout_s: int = TRY_TIMEOUT_S,
        inconclusive: str = "",
    ) -> ProofTry:
        """Run *run* as the owner would and record exactly what happened.

        ``wired`` declares that this try exercises the real runtime surface —
        the command a user actually types, the endpoint a client actually
        hits — as opposed to an isolated unit-level probe. Compiling is not
        works; tests passing is not wired.

        ``inconclusive`` declares that whatever the exit code says, this run
        cannot produce a verdict — the environment flaked, a dependency was
        down, the harness itself broke. An inconclusive try is evidence of
        neither success nor failure: it never counts as passing proof and is
        never read as a failure reproduction. The finish gate refuses to
        close while a latest try is inconclusive.
        """
        proof = self._must_be_open(self.pick(proof_id))
        if not _one_line(what):
            raise ProofError("WHAT_REQUIRED", "say what you tried, in words the owner would use")
        workdir = (self.project_root / cwd).resolve()
        if not str(workdir).startswith(str(self.project_root.resolve())):
            raise ProofError("CWD_OUTSIDE", f"cwd '{cwd}' escapes the project root")
        result = run_command(run, workdir, timeout_s)
        if did_not_run(result):
            raise ProofError(
                "COMMAND_DID_NOT_RUN",
                f"'{run}' did not start (exit {result['exit']}), so nothing was recorded — "
                + (last_line(result["output"]) or "check the command"),
            )
        entry = self._record_command(proof, what, run, expect, before, check, wired, cwd, result, inconclusive)
        return entry

    def _record_command(
        self, proof: Proof, what: str, run: str, expect: str,
        before: bool, check: bool, wired: bool, cwd: str, result: dict[str, Any],
        inconclusive: str = "",
    ) -> ProofTry:
        number = len(proof.tries) + 1
        out_name = f"try-{number}.txt"
        out_text = f"$ {run}\n{result['output']}\n"
        tail = "[stopped after timeout]" if result["timed_out"] else f"[exit {result['exit']}]"
        (self.proofs_dir / proof.id / out_name).write_text(out_text + tail + "\n", encoding="utf-8")
        missing = bool(expect) and expect not in result["output"]
        entry = ProofTry(
            what=_one_line(what), before=before, check=check, wired=wired,
            run=run, expect=expect, cwd=cwd,
            n=number, at=_now(), tree=self._snapshot(), exit=result["exit"],
            timed_out=result["timed_out"], missing=missing,
            passed=result["exit"] == 0 and not missing,
            inconclusive=bool(_one_line(inconclusive)),
            inconclusive_reason=_one_line(inconclusive),
            said=last_line(result["output"]),
            output=out_name,
        )
        proof.tries.append(entry)
        self._save(proof)
        return entry

    def try_shot(
        self, proof_id: str | None, what: str, image: Path, before: bool = False, wired: bool = False
    ) -> ProofTry:
        """Record a screenshot the agent took — new, PNG, and not blank.

        ``wired`` declares the picture shows the real surface a user sees,
        not a test harness rendering.
        """
        proof = self._must_be_open(self.pick(proof_id))
        if not _one_line(what):
            raise ProofError("WHAT_REQUIRED", "say what the picture shows, in plain words")
        source = Path(image)
        info = inspect_image(source)
        if info.problems:
            raise ProofError("BAD_PICTURE", f"the picture {source.name} " + ", and it ".join(info.problems))
        if info.type != "png":
            raise ProofError(
                "NOT_PNG", f"the picture is a {str(info.type).upper()} — use a PNG; only a PNG can be checked for a blank page"
            )
        try:
            started = datetime.fromisoformat(proof.started_at).timestamp()
        except ValueError:
            started = 0.0
        if source.stat().st_mtime < started - 1:
            raise ProofError("STALE_PICTURE", f"the picture {source.name} is older than this task — take a new one")
        number = len(proof.tries) + 1
        name = f"try-{number}.png"
        shutil.copyfile(source, self.proofs_dir / proof.id / name)
        entry = ProofTry(
            what=_one_line(what), before=before, shot=name, n=number,
            at=_now(), tree=self._snapshot(), passed=True, wired=wired,
        )
        proof.tries.append(entry)
        self._save(proof)
        return entry

    # -- lifecycle: re-run / drop ---------------------------------------------

    def again(self, proof_id: str | None = None, timeout_s: int = TRY_TIMEOUT_S) -> dict[str, Any]:
        """Re-run every latest command on the code as it is now.

        Pictures cannot be re-taken by the tool, so the ones out of date
        are named for the agent to capture again.
        """
        proof = self._must_be_open(self.pick(proof_id))
        latest = proof.latest(before=False)
        done = []
        for entry in latest.values():
            if entry.run:
                done.append(self.try_command(
                    proof.id, entry.what, entry.run, entry.expect,
                    entry.before, entry.check, entry.wired, entry.cwd, timeout_s,
                ))
        tree = self._snapshot()
        stale_pictures = [e.what for e in latest.values() if e.shot and e.tree != tree]
        return {"proof": proof.id, "rerun": len(done), "stale_pictures": stale_pictures}

    def drop(self, proof_id: str | None, why: str) -> Proof:
        proof = self._must_be_open(self.pick(proof_id))
        if not _one_line(why):
            raise ProofError("WHY_REQUIRED", "say why the proof is dropped")
        proof.dropped = {"at": _now(), "why": _one_line(why)}
        self._save(proof)
        return proof
