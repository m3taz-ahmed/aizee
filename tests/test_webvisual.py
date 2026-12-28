#!/usr/bin/env python3
"""Tests for the web visual verification matrix."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from runtime.webvisual import MATRICES, VIEWPORTS, MatrixResult, VisualVerifier
from runtime.webvisual.runner import (
    CHECKS_JS,
    ViewportResult,
    is_touch,
    playwright_missing,
    viewport_verdict,
    worst_verdict,
)
from runtime.webvisual.viewports import MIN_FONT, MIN_TAP

# ---- matrices -------------------------------------------------------------------


def test_standard_matrix_covers_phone_tablet_desktop() -> None:
    standard = MATRICES["standard"]
    assert any("phone" in name for name in standard)
    assert any("tablet" in name for name in standard)
    assert any("desktop" in name for name in standard)
    assert len(standard) == 6


def test_every_matrix_entry_exists() -> None:
    for matrix, names in MATRICES.items():
        for name in names:
            assert name in VIEWPORTS, f"{matrix} names unknown viewport {name}"


def test_viewport_dimensions_sane() -> None:
    for name, viewport in VIEWPORTS.items():
        assert 200 <= viewport["w"] <= 4000, name
        assert 300 <= viewport["h"] <= 4000, name
        assert viewport["dpr"] >= 1, name


def test_touch_detection() -> None:
    assert is_touch(VIEWPORTS["phone"]) is True
    assert is_touch(VIEWPORTS["desktop"]) is False
    assert MIN_TAP == 44
    assert MIN_FONT == 12


# ---- verdict logic ------------------------------------------------------------------


def test_verdict_worst_wins() -> None:
    assert viewport_verdict([]) == "info"
    assert viewport_verdict([{"severity": "weak"}]) == "weak"
    assert viewport_verdict([{"severity": "info"}, {"severity": "broken"}]) == "broken"
    assert worst_verdict(["weak", "info"]) == "weak"
    assert worst_verdict([]) == "info"


def test_matrix_counts() -> None:
    result = MatrixResult(
        url="http://x", matrix="standard", verdict="broken",
        viewports=[
            ViewportResult(name="phone", verdict="broken", findings=[{"severity": "broken"}, {"severity": "weak"}]),
            ViewportResult(name="desktop", verdict="weak", findings=[{"severity": "weak"}]),
        ],
    )
    counts = result.counts()
    assert counts["broken"] == 1 and counts["weak"] == 2
    as_dict = result.to_dict()
    assert as_dict["viewports"][0]["name"] == "phone"


# ---- the in-page checks asset ---------------------------------------------------------


def test_checks_asset_exists_and_is_self_contained() -> None:
    assert CHECKS_JS.exists()
    source = CHECKS_JS.read_text(encoding="utf-8")
    assert "collectChecks" in source
    for check in ("blank", "zoomedOut", "overflowX", "tapTargets", "tinyText", "truncated", "overlap", "viewportMeta"):
        assert f"'{check}'" in source, f"missing check {check}"
    assert "require(" not in source, "in-page code must not reference anything outside itself"


def test_unknown_matrix_refused(tmp_path: Path) -> None:
    # Input validation precedes the browser-availability check by design —
    # this test is browserless on every platform.
    verifier = VisualVerifier()
    with pytest.raises(ValueError, match="unknown matrix"):
        verifier.check("http://localhost", matrix="bogus")


# ---- live matrix run (needs playwright + chromium) ---------------------------------------


def playwright_ready() -> bool:
    if playwright_missing():
        return False
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            browser.close()
        return True
    except Exception:
        return False


@pytest.mark.slow
@pytest.mark.skipif(not playwright_ready(), reason="playwright chromium not installed")
def test_matrix_run_against_local_page(tmp_path: Path) -> None:
    page = tmp_path / "page.html"
    page.write_text(
        "<!doctype html><html><head><meta name=\"viewport\" content=\"width=device-width\">"
        "<title>t</title></head><body style=\"margin:0;background:#fff\">"
        "<h1 style=\"font-size:20px\">hello visual world</h1>"
        "<button style=\"width:100px;height:50px\">tap here</button>"
        "</body></html>",
        encoding="utf-8",
    )
    verifier = VisualVerifier()
    result = verifier.check(page.as_uri(), viewport_names=["phone", "desktop"])
    assert result.viewports and len(result.viewports) == 2
    phone = result.viewports[0]
    assert not phone.error
    assert phone.examined.get("elements", 0) >= 1
    checks = {f["check"] for f in phone.findings}
    assert "blank" not in checks, "a page with real content must not read as blank"


@pytest.mark.slow
@pytest.mark.skipif(not playwright_ready(), reason="playwright chromium not installed")
def test_blank_page_detected(tmp_path: Path) -> None:
    page = tmp_path / "blank.html"
    page.write_text("<!doctype html><html><body style=\"background:#fff\"></body></html>", encoding="utf-8")
    verifier = VisualVerifier()
    result = verifier.check(page.as_uri(), viewport_names=["desktop"])
    desktop = result.viewports[0]
    checks = {f["check"] for f in desktop.findings}
    assert "blank" in checks or desktop.shot_blank, "an empty page must not pass as seen"
    assert result.verdict == "broken"


# ---------------------------------------------------------------------------
# coverage: missing playwright, dead viewports, shot validation paths
# ---------------------------------------------------------------------------


def _png_bytes() -> bytes:
    """A small valid PNG with varied content — passes inspect_image."""
    import struct
    import zlib

    width, height = 220, 220
    rows = b""
    for y in range(height):
        rows += b"\x00" + bytes((x * 7 + y * 13) % 256 for x in range(width * 3))
    compressed = zlib.compress(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")


class TestPlaywrightMissing:
    def test_playwright_missing_message(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import builtins

        real_import = builtins.__import__

        def fake_import(name: str, *args: object, **kwargs: object) -> object:
            if name == "playwright":
                raise ImportError("no module named playwright")
            return real_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", fake_import)
        message = playwright_missing()
        assert message is not None and "playwright" in message

    def test_check_raises_without_playwright(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("runtime.webvisual.runner.playwright_missing", lambda: "playwright is not installed")
        with pytest.raises(RuntimeError, match="playwright"):
            VisualVerifier().check("http://x", viewport_names=["desktop"])


class TestViewportValidation:
    def test_unknown_viewport_refused(self) -> None:
        # Browserless like test_unknown_matrix_refused — validation first.
        with pytest.raises(ValueError, match="unknown viewport"):
            VisualVerifier().check("http://x", viewport_names=["hologram"])


class TestCheckOneBranches:
    def test_dying_viewport_is_broken_not_fatal(self, monkeypatch: pytest.MonkeyPatch) -> None:
        verifier = VisualVerifier()

        def boom(url: str, name: str, viewport: dict, touch: bool) -> dict:
            raise RuntimeError("browser crashed")

        monkeypatch.setattr(verifier, "_drive", boom)
        result = verifier._check_one("http://x", "desktop", None)
        assert result.verdict == "broken"
        assert "browser crashed" in (result.error or "")

    def test_no_screenshot_skips_validation(self, monkeypatch: pytest.MonkeyPatch) -> None:
        verifier = VisualVerifier()
        monkeypatch.setattr(verifier, "_drive", lambda *a: {"checks": {"findings": [], "examined": {}}, "shot": None})
        result = verifier._check_one("http://x", "desktop", None)
        assert result.verdict == "info"
        assert result.shot_blank is False

    def test_shot_written_to_shots_dir(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        verifier = VisualVerifier()
        monkeypatch.setattr(
            verifier, "_drive",
            lambda *a: {"checks": {"findings": [], "examined": {}}, "shot": _png_bytes()},
        )
        shots = tmp_path / "shots"
        result = verifier._check_one("http://x", "phone", shots)
        assert (shots / "phone.png").exists()
        assert result.verdict == "info"

    def test_invalid_screenshot_becomes_broken_finding(self, monkeypatch: pytest.MonkeyPatch) -> None:
        verifier = VisualVerifier()
        monkeypatch.setattr(
            verifier, "_drive",
            lambda *a: {"checks": {"findings": [], "examined": {}}, "shot": b"not a png at all"},
        )
        result = verifier._check_one("http://x", "desktop", None)
        screenshot_findings = [f for f in result.findings if f["check"] == "screenshot"]
        assert screenshot_findings, "an invalid capture must be named as not-proof"
        assert result.verdict == "broken"

    def test_one_color_screenshot_marks_blank(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import struct
        import zlib

        width, height = 32, 32
        rows = b"".join(b"\x00" + b"\xff\xff\xff" * width for _ in range(height))
        compressed = zlib.compress(rows)

        def chunk(tag: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        white = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")
        verifier = VisualVerifier()
        monkeypatch.setattr(
            verifier, "_drive",
            lambda *a: {"checks": {"findings": [], "examined": {}}, "shot": white},
        )
        result = verifier._check_one("http://x", "desktop", None)
        assert result.shot_blank is True
        assert result.verdict == "broken"


# ---------------------------------------------------------------------------
# fake playwright driver — _drive + the matrix loop, browser-free and
# deterministic on every platform (the live tests above stay as integration)
# ---------------------------------------------------------------------------


def _install_fake_playwright(monkeypatch: pytest.MonkeyPatch, script: dict) -> None:
    """A minimal playwright.sync_api stand-in driven by *script*.

    Keys: ``checks`` (evaluate result), ``shot`` (screenshot bytes),
    ``goto_error``/``evaluate_error``/``shot_error`` (exception messages).
    """
    import types

    class FakePage:
        def set_default_timeout(self, ms: int) -> None:
            pass

        def goto(self, url: str, timeout: int, wait_until: str) -> None:
            if script.get("goto_error"):
                raise RuntimeError(script["goto_error"])

        def wait_for_timeout(self, ms: int) -> None:
            pass

        def evaluate(self, js: str) -> dict:
            if script.get("evaluate_error"):
                raise RuntimeError(script["evaluate_error"])
            assert "collectChecks" in js, "the in-page checks source must be embedded"
            return script.get("checks", {"findings": [], "examined": {}})

        def screenshot(self, type: str, timeout: int) -> bytes:
            if script.get("shot_error"):
                raise RuntimeError(script["shot_error"])
            return script.get("shot", _png_bytes())

    class FakeContext:
        def new_page(self) -> FakePage:
            return FakePage()

        def close(self) -> None:
            pass

    class FakeBrowser:
        def __init__(self) -> None:
            self.closed = False

        def new_context(self, **kwargs: object) -> FakeContext:
            return FakeContext()

        def close(self) -> None:
            self.closed = True

    class FakeChromium:
        def launch(self, headless: bool) -> FakeBrowser:
            return FakeBrowser()

    class FakePlaywright:
        chromium = FakeChromium()

    class FakeCM:
        def __enter__(self) -> FakePlaywright:
            return FakePlaywright()

        def __exit__(self, *exc: object) -> None:
            pass

    fake_module = types.ModuleType("playwright.sync_api")
    fake_module.sync_playwright = lambda: FakeCM()  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "playwright.sync_api", fake_module)
    if "playwright" not in sys.modules:
        # CI runners have no real playwright at all — the parent package must
        # also import, or playwright_missing() short-circuits before the fake.
        monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))


class TestFakeDriverMatrix:
    def test_full_loop_with_shots_dir(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        _install_fake_playwright(monkeypatch, {
            "checks": {"findings": [], "examined": {"elements": 5}},
            "shot": _png_bytes(),
        })
        shots = tmp_path / "shots"
        result = VisualVerifier().check("http://x", viewport_names=["phone", "desktop"], shots_dir=shots)
        assert len(result.viewports) == 2
        assert result.verdict == "info"
        assert (shots / "phone.png").exists() and (shots / "desktop.png").exists()
        assert result.viewports[0].examined.get("elements") == 5

    def test_loop_without_shots_dir_cleans_up(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        import tempfile as tf

        _install_fake_playwright(monkeypatch, {"shot": _png_bytes()})
        before = set(Path(tf.gettempdir()).glob("aizee-shot-*.png"))
        result = VisualVerifier().check("http://x", viewport_names=["desktop"])
        after = set(Path(tf.gettempdir()).glob("aizee-shot-*.png"))
        assert result.verdict == "info"
        assert after - before == set(), "the temp screenshot must be unlinked after inspection"

    def test_goto_death_is_one_broken_viewport_not_a_crash(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _install_fake_playwright(monkeypatch, {"goto_error": "net::ERR_CONNECTION_REFUSED"})
        result = VisualVerifier().check("http://x", viewport_names=["desktop", "phone"])
        assert all(v.error and "ERR_CONNECTION_REFUSED" in v.error for v in result.viewports)
        assert result.verdict == "broken"

    def test_findings_merge_with_screenshot_problems(self, monkeypatch: pytest.MonkeyPatch) -> None:
        width, height = 32, 32
        import struct
        import zlib

        rows = b"".join(b"\x00" + b"\xff\xff\xff" * width for _ in range(height))

        def chunk(tag: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        white = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                 + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
        _install_fake_playwright(monkeypatch, {
            "checks": {"findings": [{"check": "tinyText", "severity": "weak", "sel": "p", "text": "x", "detail": "small"}], "examined": {}},
            "shot": white,
        })
        result = VisualVerifier().check("http://x", viewport_names=["desktop"])
        desktop = result.viewports[0]
        kinds = {f["check"] for f in desktop.findings}
        assert "tinyText" in kinds and "screenshot" in kinds
        assert desktop.shot_blank is True
        assert result.verdict == "broken"
