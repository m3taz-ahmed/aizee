#!/usr/bin/env python3
"""Tests for the blinded evaluation protocol."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from runtime.blindeval import BlindEval, mulberry32, scan_for_leaks, shuffle
from runtime.blindeval.leaks import leak_patterns, not_product

PROTOCOL = "# Protocol v1\nThe rules of this bake-off, frozen.\n"


@pytest.fixture()
def bakeoff(tmp_path: Path) -> BlindEval:
    return BlindEval(tmp_path)


def build_draw(be: BlindEval) -> None:
    be.init(["skill-off", "skill-on"], ["brief-one", "brief-two"], 7, PROTOCOL)
    be.build()


# ---- rng ---------------------------------------------------------------------


def test_mulberry32_deterministic() -> None:
    a, b = mulberry32(42), mulberry32(42)
    assert [a() for _ in range(5)] == [b() for _ in range(5)]
    c = mulberry32(43)
    assert [mulberry32(42)() for _ in range(5)] != [c() for _ in range(5)]


def test_mulberry32_in_range() -> None:
    rng = mulberry32(1)
    assert all(0.0 <= rng() < 1.0 for _ in range(200))


def test_shuffle_is_permutation() -> None:
    out = shuffle([1, 2, 3, 4, 5, 6], mulberry32(9))
    assert sorted(out) == [1, 2, 3, 4, 5, 6]


# ---- leak scanning ---------------------------------------------------------------


def test_scan_text_hit(tmp_path: Path) -> None:
    (tmp_path / "page.html").write_text("<p>built with skill-on inside</p>\n", encoding="utf-8")
    out = scan_for_leaks(tmp_path, leak_patterns(["skill-on"]))
    assert len(out["hits"]) == 1 and out["hits"][0]["line"] == 1
    assert out["scanned"] == 1


def test_scan_filename_hit(tmp_path: Path) -> None:
    (tmp_path / "skill-off-notes.txt").write_text("nothing in the body\n", encoding="utf-8")
    out = scan_for_leaks(tmp_path, leak_patterns(["skill-off"]))
    assert any("file name" in h["text"] for h in out["hits"])


def test_scan_binary_hit(tmp_path: Path) -> None:
    (tmp_path / "data.bin").write_bytes(b"\x00\x01\x02 skill-on-secret \x00" + b"x" * 100)
    out = scan_for_leaks(tmp_path, leak_patterns(["skill-on-secret"]))
    assert out["binary"] == 1
    assert any("binary file" in h["text"] for h in out["hits"])


def test_scan_short_word_in_picture_skipped(tmp_path: Path) -> None:
    data = b"\x89PNG" + b"\x00" * 30 + b"100x" + b"\x00" * 30
    (tmp_path / "shot.png").write_bytes(data)
    out = scan_for_leaks(tmp_path, leak_patterns(["100x"]))
    assert out["hits"] == [], "four bytes in a compressed picture match by chance"
    long_out = scan_for_leaks(tmp_path, leak_patterns(["100x-longer-name"]))
    assert long_out["binary"] == 1


def test_scan_clean_folder(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<p>plain words</p>\n", encoding="utf-8")
    out = scan_for_leaks(tmp_path, leak_patterns(["skill-on", "skill-off"]))
    assert out["hits"] == [] and out["scanned"] == 1


def test_scan_symlink_unscanned(tmp_path: Path) -> None:
    target = tmp_path / "real.txt"
    target.write_text("x\n", encoding="utf-8")
    link = tmp_path / "link.txt"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks need privilege on this Windows machine")
    out = scan_for_leaks(tmp_path, leak_patterns(["skill-on"]))
    assert any("symbolic link" in u["why"] for u in out["unscanned"])


def test_not_product_filtering() -> None:
    assert not_product("RUN.md", False) is True
    assert not_product("debug.log", False) is True
    assert not_product(".git", True) is True
    assert not_product("index.html", False) is False
    assert not_product("src", True) is False


# ---- protocol: init -----------------------------------------------------------------


def test_init_validation(bakeoff: BlindEval) -> None:
    out = bakeoff.init(["only-one"], ["b"], 1, PROTOCOL)
    assert any("exactly two" in e for e in out["errors"])
    out = bakeoff.init(["same", "same"], ["b"], 1, PROTOCOL)
    assert any("must differ" in e for e in out["errors"])
    out = bakeoff.init(["skill-off", "skill-on"], [], 1, PROTOCOL)
    assert any("no briefs" in e for e in out["errors"])
    out = bakeoff.init(["short", "also-short"], ["b"], 1, PROTOCOL)
    assert any("too short" in e for e in out["errors"])
    out = bakeoff.init(["Bad Name", "skill-on"], ["b"], 1, PROTOCOL)
    assert any("lowercase" in e for e in out["errors"])


def test_init_freezes_and_refuses_second(bakeoff: BlindEval) -> None:
    out = bakeoff.init(["skill-off", "skill-on"], ["brief-one"], 7, PROTOCOL)
    assert out["errors"] == []
    again = bakeoff.init(["skill-off", "skill-on"], ["brief-one"], 7, PROTOCOL)
    assert any("already set up" in e for e in again["errors"])


# ---- protocol: build and seal ------------------------------------------------------------


def test_build_flips_orders(bakeoff: BlindEval) -> None:
    bakeoff.init(["skill-off", "skill-on"], ["brief-one"], 7, PROTOCOL)
    out = bakeoff.build()
    assert out["errors"] == []
    import json
    key = json.loads(bakeoff.key_file.read_text(encoding="utf-8"))
    pair = key["pairs"]["brief-one"]
    assert pair["o1"]["A"] == pair["o2"]["B"]
    assert pair["o1"]["B"] == pair["o2"]["A"]
    assert bakeoff.sealed() is not None
    assert bakeoff.key_intact() is True


def test_build_refuses_second_draw(bakeoff: BlindEval) -> None:
    build_draw(bakeoff)
    again = bakeoff.build()
    assert any("second draw" in e for e in again["errors"])


def test_key_tampering_detected(bakeoff: BlindEval) -> None:
    build_draw(bakeoff)
    import json
    key = json.loads(bakeoff.key_file.read_text(encoding="utf-8"))
    key["pairs"]["brief-one"]["o1"]["A"], key["pairs"]["brief-one"]["o1"]["B"] = (
        key["pairs"]["brief-one"]["o1"]["B"], key["pairs"]["brief-one"]["o1"]["A"],
    )
    bakeoff.key_file.write_text(json.dumps(key), encoding="utf-8")
    assert bakeoff.key_intact() is False


def test_seed_reproduces_draw(bakeoff: BlindEval, tmp_path: Path) -> None:
    import json
    build_draw(bakeoff)
    first = json.loads(bakeoff.key_file.read_text(encoding="utf-8"))
    other = BlindEval(tmp_path / "second")
    build_draw(other)
    second = json.loads(other.key_file.read_text(encoding="utf-8"))
    assert first == second, "same seed, same draw — a reviewer can redraw it"


# ---- verdicts ------------------------------------------------------------------------------


def test_verdict_needs_sealed_quote(bakeoff: BlindEval) -> None:
    build_draw(bakeoff)
    out = bakeoff.record_verdict("brief-one", "o1", "A", "the better one had a working checkout", "wrong-seal")
    assert any("not on this draw" in e for e in out["errors"])
    sealed = bakeoff.sealed()
    assert sealed is not None
    ok = bakeoff.record_verdict("brief-one", "o1", "A", "the better one had a working checkout", sealed)
    assert ok["errors"] == []


def test_verdict_validation(bakeoff: BlindEval) -> None:
    build_draw(bakeoff)
    sealed = bakeoff.sealed() or ""
    assert any('winner is' in e for e in bakeoff.record_verdict("brief-one", "o1", "C", "some longer reason here", sealed)["errors"])
    assert any("unknown brief" in e for e in bakeoff.record_verdict("nope", "o1", "A", "some longer reason here", sealed)["errors"])
    assert any("order is one of" in e for e in bakeoff.record_verdict("brief-one", "o3", "A", "some longer reason here", sealed)["errors"])
    assert any("two plain sentences" in e for e in bakeoff.record_verdict("brief-one", "o1", "A", "short", sealed)["errors"])


def test_verdict_before_build_refused(bakeoff: BlindEval) -> None:
    bakeoff.init(["skill-off", "skill-on"], ["brief-one"], 7, PROTOCOL)
    out = bakeoff.record_verdict("brief-one", "o1", "A", "some longer reason here", "x")
    assert any("not sealed" in e for e in out["errors"])


# ---- tally -----------------------------------------------------------------------------------


def test_tally_counts_arms_not_positions(bakeoff: BlindEval) -> None:
    build_draw(bakeoff)
    import json
    key = json.loads(bakeoff.key_file.read_text(encoding="utf-8"))
    sealed = bakeoff.sealed() or ""
    # pick arm "skill-on" in both orders — positions differ per draw
    for brief in ("brief-one", "brief-two"):
        for order in ("o1", "o2"):
            pair = key["pairs"][brief][order]
            position = "A" if pair["A"] == "skill-on" else "B"
            bakeoff.record_verdict(brief, order, position, "the better one had a working checkout", sealed)
    out = bakeoff.tally()
    assert out["errors"] == []
    assert out["wins"]["skill-on"] == 4
    assert out["wins"]["skill-off"] == 0
    assert out["counted"] == 4


def test_tally_voids_tampered_key(bakeoff: BlindEval) -> None:
    build_draw(bakeoff)
    bakeoff.key_file.write_text("{}", encoding="utf-8")
    out = bakeoff.tally()
    assert any("edited which arm is which" in e for e in out["errors"])


def test_tally_leaks_void(bakeoff: BlindEval, tmp_path: Path) -> None:
    build_draw(bakeoff)
    judge = tmp_path / "judgepair"
    judge.mkdir()
    (judge / "page.html").write_text("made by skill-on obviously\n", encoding="utf-8")
    out = bakeoff.tally({("brief-one", "o1"): judge})
    assert any("leak" in e for e in out["errors"])
    assert out["leak_scan"]["hits"]


def test_tally_ties_and_position_exposure(bakeoff: BlindEval) -> None:
    build_draw(bakeoff)
    sealed = bakeoff.sealed() or ""
    bakeoff.record_verdict("brief-one", "o1", "tie", "cannot tell them apart honestly", sealed)
    bakeoff.record_verdict("brief-one", "o2", "A", "the first one felt much faster", sealed)
    out = bakeoff.tally()
    assert out["ties"] == 1
    assert out["position_picks_a"] == 1


# ---- confirmatory / exploratory -----------------------------------------------------------------


def test_confirmatory_protocol_frozen(bakeoff: BlindEval) -> None:
    build_draw(bakeoff)
    assert bakeoff.confirmatory(PROTOCOL) is True
    assert bakeoff.confirmatory(PROTOCOL + "\nedited later\n") is False


def test_confirmatory_missing_config(tmp_path: Path) -> None:
    assert BlindEval(tmp_path).confirmatory(PROTOCOL) is False


# ---------------------------------------------------------------------------
# coverage: recursion, skipping, oversize, key integrity, tally edge paths
# ---------------------------------------------------------------------------


class TestLeakScanEdges:
    def test_product_mode_skips_non_product_files(self, tmp_path: Path) -> None:
        (tmp_path / "node_modules").mkdir()
        (tmp_path / "node_modules" / "dep.js").write_text("skill-on inside\n", encoding="utf-8")
        (tmp_path / "index.html").write_text("clean\n", encoding="utf-8")
        out = scan_for_leaks(tmp_path, leak_patterns(["skill-on"]), product=True)
        assert out["hits"] == []

    def test_recursion_into_subdirectories(self, tmp_path: Path) -> None:
        deep = tmp_path / "assets" / "img"
        deep.mkdir(parents=True)
        (deep / "notes.txt").write_text("skill-on leaked deep\n", encoding="utf-8")
        out = scan_for_leaks(tmp_path, leak_patterns(["skill-on"]))
        assert len(out["hits"]) == 1
        assert "assets/img/notes.txt" in out["hits"][0]["file"]

    def test_oversize_file_is_unscanned_not_read(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        import runtime.blindeval.leaks as leaks_mod

        monkeypatch.setattr(leaks_mod, "MAX_SCAN_BYTES", 1024)
        big = tmp_path / "huge.bin"
        big.write_bytes(b"x" * 4096)
        out = scan_for_leaks(tmp_path, leak_patterns(["skill-on"]))
        assert len(out["unscanned"]) == 1
        assert "the scan reads" in out["unscanned"][0]["why"]


class TestKeyIntegrity:
    def test_no_key_no_integrity(self, bakeoff: BlindEval) -> None:
        assert bakeoff.key_intact() is False

    def test_corrupt_key_is_not_intact(self, bakeoff: BlindEval) -> None:
        build_draw(bakeoff)
        bakeoff.key_file.write_text("{corrupt json", encoding="utf-8")
        assert bakeoff.key_intact() is False

    def test_edited_key_is_not_intact(self, bakeoff: BlindEval) -> None:
        build_draw(bakeoff)
        import json

        key = json.loads(bakeoff.key_file.read_text(encoding="utf-8"))
        key["pairs"]["brief-one"]["o1"]["A"] = "skill-off"  # rig the draw
        bakeoff.key_file.write_text(json.dumps(key), encoding="utf-8")
        assert bakeoff.key_intact() is False


class TestTallyEdges:
    def test_verdict_for_unknown_pair_is_skipped(self, bakeoff: BlindEval) -> None:
        build_draw(bakeoff)
        sealed = bakeoff.sealed()
        assert sealed is not None
        # a verdict file written out-of-band can name a pair the draw never had
        import json

        bakeoff.verdicts_file.write_text(
            json.dumps([{"brief": "no-such-brief", "order": "o1", "winner": "A", "why": "imagined", "sealed": sealed}]),
            encoding="utf-8",
        )
        tally = bakeoff.tally()
        assert tally["counted"] == 0

    def test_rigged_key_arm_counts_no_win(self, bakeoff: BlindEval) -> None:
        """A key edited after sealing can point at an arm the draw never had —
        the tally counts the verdict but no arm scores, and the tampering is
        reported through key_intact."""
        build_draw(bakeoff)
        import json

        key = json.loads(bakeoff.key_file.read_text(encoding="utf-8"))
        key["pairs"]["brief-one"]["o1"]["A"] = "skill-zzz"  # rigged after sealing
        bakeoff.key_file.write_text(json.dumps(key), encoding="utf-8")
        sealed = bakeoff.sealed()
        bakeoff.verdicts_file.write_text(
            json.dumps([{"brief": "brief-one", "order": "o1", "winner": "A", "why": "saw it", "sealed": sealed}]),
            encoding="utf-8",
        )
        tally = bakeoff.tally()
        assert tally["counted"] == 1
        assert sum(tally["wins"].values()) == 0

    def test_scan_judge_dirs_collects_unscanned(self, bakeoff: BlindEval, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        build_draw(bakeoff)
        folder = tmp_path / "judge-o1"
        folder.mkdir()
        (folder / "huge.bin").write_bytes(b"x" * 4096)
        import runtime.blindeval.leaks as leaks_mod

        monkeypatch.setattr(leaks_mod, "MAX_SCAN_BYTES", 1024)
        report = bakeoff._scan_judge_dirs(
            bakeoff.load_config(), {("brief-one", "o1"): folder},
        )
        assert len(report["unscanned"]) == 1
        assert report["unscanned"][0]["brief"] == "brief-one"
