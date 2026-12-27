#!/usr/bin/env python3
"""Seeded randomness — so a seed fixes every draw and a reviewer can redraw it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def mulberry32(seed: int) -> Callable[[], float]:
    """The same generator 100x uses, so draws reproduce exactly.

    Returns a zero-argument function producing floats in [0, 1).
    """
    state = seed & 0xFFFFFFFF

    def draw() -> float:
        nonlocal state
        state = (state + 0x6D2B79F5) & 0xFFFFFFFF
        t = state
        t = (imul(t ^ (t >> 15), t | 1)) & 0xFFFFFFFF
        t ^= (t + imul(t ^ (t >> 7), t | 61)) & 0xFFFFFFFF
        t &= 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296

    return draw


def imul(a: int, b: int) -> int:
    """32-bit integer multiplication, as JavaScript's Math.imul."""
    result = (a & 0xFFFFFFFF) * (b & 0xFFFFFFFF)
    low = result & 0xFFFFFFFF
    return low - 0x100000000 if low & 0x80000000 else low


def shuffle(items: list[Any], next_float: Callable[[], float]) -> list[Any]:
    """Fisher-Yates over a copy, driven by the seeded generator."""
    copy = list(items)
    for index in range(len(copy) - 1, 0, -1):
        other = int(next_float() * (index + 1))
        copy[index], copy[other] = copy[other], copy[index]
    return copy
