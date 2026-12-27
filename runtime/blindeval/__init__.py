#!/usr/bin/env python3
"""Blinded evaluation protocol — ported from 100x ``eval/blind.mjs``.

A bake-off compares two arms on the same briefs. Each pair is judged
twice, once with each arm in the A place, from folders that carry no arm
name. Which arm is which sits in ``key.json`` outside those folders, and
the key's hash is written down before any verdict — a verdict that does
not quote the sealed hash is not a verdict on this draw.

A run counts as confirmatory only when the protocol is frozen before the
draw and its hash matches at the end. Otherwise it is exploratory, and
the report must say so.
"""

from __future__ import annotations

from runtime.blindeval.leaks import scan_for_leaks
from runtime.blindeval.manager import SEALED_LENGTH, BlindEval
from runtime.blindeval.rng import mulberry32, shuffle

__all__ = ["SEALED_LENGTH", "BlindEval", "mulberry32", "scan_for_leaks", "shuffle"]
