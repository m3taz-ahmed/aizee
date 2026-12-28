#!/usr/bin/env python3
"""VisualVerifier — runs the viewport matrix against a URL.

Each viewport loads the page, settles, runs the in-page checks, and takes
a screenshot that is itself validated — a blank or one-color capture is
not proof of anything. The verdict of the matrix is its worst severity,
because the worst screen a user holds is the product they have.

Playwright is an optional dependency: the module imports without it, and
only the matrix run asks for it, with a plain sentence when it is missing.
"""

from __future__ import annotations

import logging
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from runtime.image_inspect import inspect_image
from runtime.webvisual.viewports import MATRICES, MIN_FONT, MIN_TAP, VIEWPORTS

_logger = logging.getLogger(__name__)

SEVERITY_ORDER = {"broken": 0, "weak": 1, "info": 2}
CHECKS_JS = Path(__file__).with_name("page_checks.js")

ACTION_TIMEOUT_MS = 10_000
SHOT_TIMEOUT_MS = 45_000
SETTLE_MS = 800
VIEWPORT_CAP_MS = 240_000

# Viewports narrower than this, or with a dpr above 1, are touch devices —
# the tap-target and viewport-meta checks only make sense there.
TOUCH_DPR = 2


def playwright_missing() -> str | None:
    """None when playwright is importable, else the sentence to say."""
    try:
        import playwright  # noqa: F401
    except ImportError:
        return "playwright is not installed — run `pip install playwright` once, then `playwright install chromium`"
    return None


@dataclass
class ViewportResult:
    name: str
    verdict: str
    findings: list[dict[str, Any]] = field(default_factory=list)
    examined: dict[str, int] = field(default_factory=dict)
    shot_blank: bool = False
    error: str = ""


@dataclass
class MatrixResult:
    url: str
    matrix: str
    verdict: str
    viewports: list[ViewportResult] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        counts = {"broken": 0, "weak": 0, "info": 0}
        for viewport in self.viewports:
            for finding in viewport.findings:
                severity = finding.get("severity", "info")
                counts[severity] = counts.get(severity, 0) + 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url, "matrix": self.matrix, "verdict": self.verdict,
            "counts": self.counts(),
            "viewports": [
                {
                    "name": v.name, "verdict": v.verdict, "findings": v.findings,
                    "examined": v.examined, "shot_blank": v.shot_blank, "error": v.error,
                }
                for v in self.viewports
            ],
        }


def worst_verdict(verdicts: list[str]) -> str:
    if not verdicts:
        return "info"
    return min(verdicts, key=lambda v: SEVERITY_ORDER.get(v, 2))


def viewport_verdict(findings: list[dict[str, Any]]) -> str:
    if not findings:
        return "info"
    return worst_verdict([str(f.get("severity", "info")) for f in findings])


def is_touch(viewport: dict[str, int]) -> bool:
    return viewport["dpr"] >= TOUCH_DPR or viewport["w"] <= 820


class VisualVerifier:
    """Runs the matrix. Stateless — every call is one fresh browser."""

    def __init__(self, headless: bool = True) -> None:
        self.headless = headless

    def check(
        self,
        url: str,
        matrix: str = "standard",
        shots_dir: Path | None = None,
        viewport_names: list[str] | None = None,
    ) -> MatrixResult:
        # Input validation first: a bogus matrix or viewport is a programming
        # error and must surface even when the browser runtime is missing —
        # resource availability never gates input validation.
        names = viewport_names or MATRICES.get(matrix)
        if not names:
            raise ValueError(f"unknown matrix {matrix!r} — one of {', '.join(sorted(MATRICES))}")
        unknown = [name for name in names if name not in VIEWPORTS]
        if unknown:
            raise ValueError(f"unknown viewport(s): {', '.join(unknown)}")
        missing = playwright_missing()
        if missing:
            raise RuntimeError(missing)
        results: list[ViewportResult] = []
        for name in names:
            results.append(self._check_one(url, name, shots_dir))
        return MatrixResult(
            url=url, matrix=matrix,
            verdict=worst_verdict([r.verdict for r in results]),
            viewports=results,
        )

    def _check_one(self, url: str, name: str, shots_dir: Path | None) -> ViewportResult:
        viewport = VIEWPORTS[name]
        touch = is_touch(viewport)
        try:
            raw = self._drive(url, name, viewport, touch)
        except Exception as exc:  # the run must survive one viewport dying
            _logger.debug("viewport %s failed: %s", name, exc)
            return ViewportResult(name=name, verdict="broken", error=f"the viewport run failed: {exc}")
        findings = list(raw.get("checks", {}).get("findings", []))
        shot_blank = False
        if raw.get("shot"):
            if shots_dir:
                shots_dir.mkdir(parents=True, exist_ok=True)
                shot_file = shots_dir / f"{name}.png"
            else:
                fd, tmpname = tempfile.mkstemp(prefix="aizee-shot-", suffix=".png")
                os.close(fd)  # an open descriptor locks the file on Windows
                shot_file = Path(tmpname)
            shot_file.write_bytes(raw["shot"])
            report = inspect_image(shot_file)
            for problem in report.problems:
                findings.append({"check": "screenshot", "severity": "broken", "sel": "", "text": "", "detail": f"the screenshot itself {problem}; a blank page is not a seen page"})
                if "blank" in problem:
                    shot_blank = True
            if not shots_dir:
                shot_file.unlink(missing_ok=True)
        return ViewportResult(
            name=name,
            verdict=viewport_verdict(findings),
            findings=findings,
            examined=dict(raw.get("checks", {}).get("examined", {})),
            shot_blank=shot_blank,
        )

    def _drive(self, url: str, name: str, viewport: dict[str, int], touch: bool) -> dict[str, Any]:
        from playwright.sync_api import sync_playwright

        checks_source = CHECKS_JS.read_text(encoding="utf-8")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=self.headless)
            try:
                context = browser.new_context(
                    viewport={"width": viewport["w"], "height": viewport["h"]},
                    device_scale_factor=viewport["dpr"],
                    is_mobile=touch,
                    has_touch=touch,
                )
                page = context.new_page()
                page.set_default_timeout(ACTION_TIMEOUT_MS)
                page.goto(url, timeout=SHOT_TIMEOUT_MS, wait_until="load")
                page.wait_for_timeout(SETTLE_MS)
                arg = ("{ touch: " + str(touch).lower() + ", minTap: " + str(MIN_TAP)
                       + ", minFont: " + str(MIN_FONT) + ", deviceWidth: " + str(viewport["w"]) + " }")
                checks = page.evaluate(f"() => {{ {checks_source}\n return collectChecks({arg}); }}")
                shot = page.screenshot(type="png", timeout=SHOT_TIMEOUT_MS)
                context.close()
                return {"checks": checks, "shot": shot}
            finally:
                browser.close()
