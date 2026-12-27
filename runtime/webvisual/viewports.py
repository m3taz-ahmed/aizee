#!/usr/bin/env python3
"""The viewport matrices — the screens people actually use.

Ported from 100x ``lib/matrix.mjs`` (MIT). Width, height and device pixel
ratio; the matrices pick the spread a run checks.
"""

from __future__ import annotations

VIEWPORTS: dict[str, dict[str, int]] = {
    "phone-se": {"w": 320, "h": 568, "dpr": 2},
    "phone-small": {"w": 360, "h": 640, "dpr": 2},
    "phone": {"w": 390, "h": 844, "dpr": 3},
    "phone-large": {"w": 430, "h": 932, "dpr": 3},
    "phone-landscape": {"w": 844, "h": 390, "dpr": 3},
    "phone-small-landscape": {"w": 640, "h": 360, "dpr": 2},
    "fold-narrow": {"w": 280, "h": 653, "dpr": 3},
    "tablet": {"w": 820, "h": 1180, "dpr": 2},
    "tablet-landscape": {"w": 1180, "h": 820, "dpr": 2},
    "short-desktop": {"w": 1024, "h": 600, "dpr": 1},
    "laptop": {"w": 1280, "h": 720, "dpr": 1},
    "desktop": {"w": 1440, "h": 900, "dpr": 1},
    "desktop-hd": {"w": 1920, "h": 1080, "dpr": 1},
    "desktop-qhd": {"w": 2560, "h": 1440, "dpr": 1},
    "ultrawide": {"w": 3440, "h": 1440, "dpr": 1},
}

MATRICES: dict[str, list[str]] = {
    "standard": ["phone", "phone-small", "phone-landscape", "tablet", "desktop", "desktop-hd"],
    "phone": ["phone-se", "phone-small", "phone", "phone-large", "phone-landscape", "phone-small-landscape"],
    "tablet": ["tablet", "tablet-landscape"],
    "desktop": ["short-desktop", "laptop", "desktop", "desktop-hd", "desktop-qhd", "ultrawide"],
    "all": list(VIEWPORTS),
}

# Tap targets under this many CSS pixels are too small to hit — the value
# both Apple and Google publish, and what 100x checks against.
MIN_TAP = 44
MIN_FONT = 12
