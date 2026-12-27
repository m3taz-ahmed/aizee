#!/usr/bin/env python3
"""BlindEval — owns one bake-off directory and its blinding protocol.

The protocol, ported from 100x:

1. ``init`` freezes the setup — arms, briefs, seed — into ``bakeoff.json``
   with the protocol hash. A run is *confirmatory* only when the protocol
   file is unchanged at the end; otherwise the report says *exploratory*.
2. ``build`` draws the pairs: for each brief, two judge folders (``o1``
   and ``o2``) that carry no arm names, with the arm order flipped between
   them. Which arm is which sits in ``key.json`` outside those folders,
   and ``key.sha256`` seals the key's hash before any verdict exists. A
   second build is a second draw and is refused.
3. Verdicts must quote the sealed hash. A verdict without it is not a
   verdict on this draw.
4. ``tally`` scans for leaks before believing anything, then counts wins
   per arm — with the arm-order flip exposed, so a judge that always
   picks "A" shows up as a position preference, not a winner.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from runtime.blindeval.leaks import leak_patterns, scan_for_leaks
from runtime.blindeval.rng import mulberry32, shuffle

_logger = logging.getLogger(__name__)

SEALED_LENGTH = 16
ORDERS = ("o1", "o2")
ID_RE_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789-"


def key_digest(key: dict[str, Any]) -> str:
    canonical = json.dumps(key, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:SEALED_LENGTH]


def protocol_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:SEALED_LENGTH]


class BlindEval:
    """One bake-off directory: config, key, seal, verdicts, tally."""

    def __init__(self, eval_dir: Path) -> None:
        self.eval_dir = Path(eval_dir)

    # -- paths -------------------------------------------------------------

    def _p(self, name: str) -> Path:
        return self.eval_dir / name

    @property
    def config_file(self) -> Path:
        return self._p("bakeoff.json")

    @property
    def key_file(self) -> Path:
        return self._p("key.json")

    @property
    def seal_file(self) -> Path:
        return self._p("key.sha256")

    @property
    def verdicts_file(self) -> Path:
        return self._p("verdicts.json")

    # -- setup ---------------------------------------------------------------

    def init(self, arms: list[str], briefs: list[str], seed: int, protocol_text: str) -> dict[str, Any]:
        """Freeze the setup. Arms need names that do not turn up in
        ordinary prose, so the leak scan can tell a page that names its
        arm from a page that says "plain"."""
        errors = []
        if len(arms) != 2:
            errors.append("a bake-off compares exactly two arms")
        if len(set(arms)) != len(arms):
            errors.append("arm names must differ")
        for arm in arms:
            if not arm or any(c not in ID_RE_CHARS for c in arm):
                errors.append(f"arm name {arm!r} must be lowercase words joined by hyphens")
            elif len(arm) < 6:
                errors.append(f"arm name {arm!r} is too short — short words leak-match by chance in compressed pictures")
        if not briefs:
            errors.append("no briefs — each brief is one task both arms attempt")
        if errors:
            return {"errors": errors}
        if self.config_file.exists():
            return {"errors": ["this bake-off is already set up — a second init would rewrite the draw"]}
        digest = protocol_digest(protocol_text)
        self.eval_dir.mkdir(parents=True, exist_ok=True)
        config = {"arms": arms, "briefs": briefs, "seed": seed, "protocol": digest}
        self.config_file.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        return {"errors": [], "config": config}

    def load_config(self) -> dict[str, Any]:
        try:
            config: dict[str, Any] = json.loads(self.config_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"could not read the bake-off setup at {self.config_file}: {exc}") from exc
        return config

    # -- the draw ---------------------------------------------------------------

    def build(self) -> dict[str, Any]:
        """Draw the pairs and seal the key — before any verdict exists.

        For each brief, order ``o1`` gets one arm in the A place and ``o2``
        gets the other, so a position preference cannot hide as a winner.
        Which arm went where is shuffled per brief under the seed: same
        seed, same draw, and a reviewer can redraw it.
        """
        if self.key_file.exists():
            return {"errors": ["the pairs are already built and the key is sealed — a second build would be a second draw, and the first one stays"]}
        config = self.load_config()
        rng = mulberry32(int(config["seed"]))
        pairs: dict[str, dict[str, dict[str, str]]] = {}
        for brief in config["briefs"]:
            draw = shuffle(list(config["arms"]), rng)
            pairs[brief] = {
                "o1": {"A": draw[0], "B": draw[1]},
                "o2": {"A": draw[1], "B": draw[0]},
            }
        key = {"pairs": pairs, "seed": config["seed"]}
        self.key_file.write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
        sealed = key_digest(key)
        self.seal_file.write_text(sealed + "\n", encoding="utf-8")
        return {"errors": [], "sealed": sealed, "pairs": len(pairs)}

    def sealed(self) -> str | None:
        """The hash verdicts must quote, or None when the key is not sealed."""
        try:
            return self.seal_file.read_text(encoding="utf-8").strip()
        except OSError:
            return None

    def key_intact(self) -> bool:
        """Editing the key after the seal is how draws get rigged — detect it."""
        sealed = self.sealed()
        if sealed is None or not self.key_file.exists():
            return False
        try:
            key = json.loads(self.key_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return False
        return key_digest(key) == sealed

    # -- verdicts ----------------------------------------------------------------

    def record_verdict(self, brief: str, order: str, winner: str, why: str, sealed: str) -> dict[str, Any]:
        """A verdict counts only when it quotes the sealed key hash."""
        errors = []
        expected = self.sealed()
        if expected is None:
            errors.append("the key is not sealed — build the pairs first")
        elif sealed != expected:
            errors.append(f"the verdict quotes {sealed!r} but the key is sealed as {expected!r} — this verdict is not on this draw")
        if winner not in ("A", "B", "tie"):
            errors.append('winner is "A", "B" or "tie"')
        config = self.load_config() if self.config_file.exists() else {}
        if brief not in config.get("briefs", []):
            errors.append(f"unknown brief: {brief}")
        if order not in ORDERS:
            errors.append(f"order is one of {', '.join(ORDERS)}")
        if len(why.strip()) < 12:
            errors.append("why needs two plain sentences about what you saw")
        if errors:
            return {"errors": errors}
        verdicts = self._read_verdicts()
        verdicts.append({"brief": brief, "order": order, "winner": winner, "why": why.strip(), "sealed": sealed})
        self.verdicts_file.write_text(json.dumps(verdicts, indent=2) + "\n", encoding="utf-8")
        return {"errors": []}

    def _read_verdicts(self) -> list[dict[str, Any]]:
        try:
            verdicts: list[dict[str, Any]] = json.loads(self.verdicts_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        return verdicts

    # -- tally -----------------------------------------------------------------------

    def confirmatory(self, protocol_text: str) -> bool:
        """Confirmatory only when the protocol is frozen before the draw
        and unchanged at the end — anything else is exploratory, and the
        report must say so."""
        try:
            config = self.load_config()
        except ValueError:
            return False
        return config.get("protocol") == protocol_digest(protocol_text)

    def tally(self, judge_dirs: dict[tuple[str, str], Path] | None = None) -> dict[str, Any]:
        """Count wins per arm — leaks and key tampering void the draw first."""
        errors: list[str] = []
        if not self.key_intact():
            errors.append("the key does not match its seal — someone edited which arm is which after the draw, so no verdict counts")
        config = self.load_config() if self.config_file.exists() else {"arms": [], "briefs": []}
        key = json.loads(self.key_file.read_text(encoding="utf-8")) if self.key_file.exists() else {"pairs": {}}
        leak_report = self._scan_judge_dirs(config, judge_dirs or {})
        if leak_report["hits"]:
            errors.append(f"{len(leak_report['hits'])} leak(s) in the judge folders — a folder that names its arm is not blind")
        verdicts = self._read_verdicts()
        wins: dict[str, int] = dict.fromkeys(config.get("arms", []), 0)
        ties = 0
        position_a = 0
        counted = 0
        for verdict in verdicts:
            pair = key.get("pairs", {}).get(verdict["brief"], {}).get(verdict["order"])
            if pair is None:
                continue
            counted += 1
            if verdict["winner"] == "tie":
                ties += 1
                continue
            if verdict["winner"] == "A":
                position_a += 1
            arm = pair.get(verdict["winner"])
            if arm in wins:
                wins[arm] += 1
        return {
            "errors": errors,
            "wins": wins, "ties": ties, "counted": counted,
            "position_picks_a": position_a,
            "leak_scan": leak_report,
            "key_intact": not errors or "key" not in errors[0],
        }

    def _scan_judge_dirs(self, config: dict[str, Any], judge_dirs: dict[tuple[str, str], Path]) -> dict[str, Any]:
        patterns = leak_patterns(list(config.get("arms", [])))
        hits: list[dict[str, Any]] = []
        unscanned: list[dict[str, str]] = []
        for (brief, order), folder in judge_dirs.items():
            result = scan_for_leaks(Path(folder), patterns)
            for hit in result["hits"]:
                hits.append({"brief": brief, "order": order, **hit})
            for item in result["unscanned"]:
                unscanned.append({"brief": brief, "order": order, **item})
        return {"hits": hits, "unscanned": unscanned}
