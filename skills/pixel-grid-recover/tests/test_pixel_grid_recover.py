"""Synthetic and end-to-end tests for pixel_grid_recover."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import pixel_grid_recover as pgr

PALETTE = np.array(
    [
        [20, 24, 32],
        [235, 235, 220],
        [210, 60, 60],
        [40, 160, 90],
        [60, 100, 220],
        [240, 190, 60],
    ],
    dtype=np.uint8,
)


def make_random_art(width: int = 16, height: int = 12, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(PALETTE), size=(height, width))
    return PALETTE[idx]


def make_sprite() -> np.ndarray:
    """Structured pixel art with large flat regions (few internal edges)."""
    sprite = np.zeros((12, 16, 3), dtype=np.uint8) + PALETTE[1]
    sprite[2:6, 3:12] = PALETTE[4]
    sprite[6:10, 6:14] = PALETTE[2]
    sprite[4:8, 4:6] = PALETTE[3]
    sprite[1:3, 12:15] = PALETTE[5]
    return sprite


def upscale_nearest(art: np.ndarray, factor: int) -> np.ndarray:
    return np.repeat(np.repeat(art, factor, axis=0), factor, axis=1)


def resize_bilinear(art: np.ndarray, width: int, height: int) -> np.ndarray:
    pil = Image.fromarray(art, mode="RGB")
    return np.asarray(pil.resize((width, height), Image.BILINEAR), dtype=np.uint8)


def save_image(path: Path, arr: np.ndarray) -> None:
    Image.fromarray(arr, mode="RGB").save(path)


def save_jpeg(path: Path, arr: np.ndarray, quality: int) -> None:
    Image.fromarray(arr, mode="RGB").save(path, quality=quality)


# ---------------------------------------------------------------------------
# Core recovery behaviour
# ---------------------------------------------------------------------------

class TestNearestIntegerRecovery:
    def test_dimensions_exact(self):
        art = make_random_art()
        scaled = upscale_nearest(art, 4).astype(np.float32)
        result = pgr.recover_pixels(scaled)
        assert result.width == art.shape[1]
        assert result.height == art.shape[0]

    def test_colors_exact(self):
        art = make_random_art()
        scaled = upscale_nearest(art, 4).astype(np.float32)
        result = pgr.recover_pixels(scaled)
        recovered = np.clip(np.round(result.image[:, :, :3]), 0, 255).astype(np.uint8)
        assert recovered.shape == art.shape
        assert np.array_equal(recovered, art)

    def test_sprite_flat_regions(self):
        art = make_sprite()
        scaled = upscale_nearest(art, 5).astype(np.float32)
        result = pgr.recover_pixels(scaled)
        assert result.width == art.shape[1]
        assert result.height == art.shape[0]
        assert result.confidence in (pgr.Confidence.HIGH, pgr.Confidence.MEDIUM)
        recovered = np.clip(np.round(result.image[:, :, :3]), 0, 255).astype(np.uint8)
        assert np.array_equal(recovered, art)

    def test_large_scale_factor(self):
        art = make_random_art(width=10, height=8)
        scaled = upscale_nearest(art, 15).astype(np.float32)
        result = pgr.recover_pixels(scaled)
        assert result.width == art.shape[1]
        assert result.height == art.shape[0]

    def test_cropped_nearest_recovers_original_grid(self):
        art = make_random_art()
        scaled = upscale_nearest(art, 4).astype(np.float32)
        cropped = scaled[1:, 2:, :]
        result = pgr.recover_pixels(cropped)
        assert result.width == art.shape[1]
        assert result.height == art.shape[0]
        recovered = np.clip(np.round(result.image[:, :, :3]), 0, 255).astype(np.uint8)
        assert np.array_equal(recovered, art)

    def test_cropped_large_scale_rejects_third_harmonic(self):
        art = make_random_art()
        scaled = upscale_nearest(art, 8).astype(np.float32)
        cropped = scaled[1:, 2:, :]
        result = pgr.recover_pixels(cropped)
        assert result.width == art.shape[1]
        assert result.height == art.shape[0]
        recovered = np.clip(np.round(result.image[:, :, :3]), 0, 255).astype(np.uint8)
        assert np.array_equal(recovered, art)


class TestSmoothScaling:
    def test_bilinear_noninteger(self):
        art = make_random_art()
        scaled = resize_bilinear(art, 151, 113).astype(np.float32)
        result = pgr.recover_pixels(scaled)
        assert abs(result.width - art.shape[1]) <= 1
        assert abs(result.height - art.shape[0]) <= 1

    def test_bilinear_colors_close(self):
        art = make_random_art()
        scaled = resize_bilinear(art, 200, 150).astype(np.float32)
        result = pgr.recover_pixels(scaled)
        assert result.width == art.shape[1]
        assert result.height == art.shape[0]
        recovered = result.image[:, :, :3]
        mae = float(np.mean(np.abs(recovered - art.astype(np.float32))))
        assert mae < 60.0


class TestJpegNoise:
    def test_jpeg_compressed(self, tmp_path: Path):
        art = make_random_art()
        scaled = upscale_nearest(art, 4)
        jpeg_path = tmp_path / "art.jpg"
        save_jpeg(jpeg_path, scaled, quality=75)
        loaded = pgr.load_image(jpeg_path)
        result = pgr.recover_pixels(loaded)
        assert abs(result.width - art.shape[1]) <= 1
        assert abs(result.height - art.shape[0]) <= 1


class TestHonestFailureModes:
    def test_noise_image_low_confidence_or_failure(self):
        rng = np.random.default_rng(42)
        noise = rng.integers(0, 255, size=(120, 160, 3)).astype(np.float32)
        try:
            result = pgr.recover_pixels(noise)
        except pgr.RecoveryError:
            return
        assert result.confidence in (pgr.Confidence.LOW, pgr.Confidence.MEDIUM)

    def test_tiny_image_raises(self):
        tiny = np.zeros((6, 6, 3), dtype=np.float32)
        with pytest.raises(pgr.RecoveryError):
            pgr.recover_pixels(tiny)

    def test_flat_single_color_fails_honestly(self):
        flat = np.full((100, 100, 3), 128.0, dtype=np.float32)
        with pytest.raises(pgr.RecoveryError):
            pgr.recover_pixels(flat)

    def test_input_pixel_bound_fails_closed(self):
        image = np.zeros((20, 20, 3), dtype=np.float32)
        options = pgr.RecoverOptions(max_input_pixels=100)
        with pytest.raises(pgr.RecoveryError, match="input safety bound"):
            pgr.recover_pixels(image, options)

    def test_load_image_enforces_pixel_bound_before_decode(self, tmp_path: Path):
        path = tmp_path / "small.png"
        save_image(path, np.zeros((20, 20, 3), dtype=np.uint8))
        with pytest.raises(pgr.RecoveryError, match="input safety bound"):
            pgr.load_image(path, max_input_pixels=100)


class TestAlphaGridRecovery:
    def test_alpha_only_edges_contribute_to_grid_detection(self):
        art = np.zeros((6, 8, 3), dtype=np.uint8) + 200
        alpha = np.zeros((6, 8, 1), dtype=np.uint8)
        yy, xx = np.indices((6, 8))
        alpha[:, :, 0] = ((xx + yy) % 2 == 0).astype(np.uint8) * 255
        rgba_art = np.concatenate([art, alpha], axis=2)
        scaled = upscale_nearest(rgba_art, 4).astype(np.float32)
        result = pgr.recover_pixels(scaled)
        assert result.width == rgba_art.shape[1]
        assert result.height == rgba_art.shape[0]


class TestForcedCells:
    def test_forced_grid_size(self):
        art = make_random_art()
        scaled = upscale_nearest(art, 4).astype(np.float32)
        options = pgr.RecoverOptions(cells_x=16, cells_y=12)
        result = pgr.recover_pixels(scaled, options)
        assert result.width == 16
        assert result.height == 12
        assert result.confidence == pgr.Confidence.HIGH

    def test_forced_grid_skips_detection(self):
        flat = np.full((40, 40, 3), 128.0, dtype=np.float32)
        options = pgr.RecoverOptions(cells_x=10, cells_y=10)
        result = pgr.recover_pixels(flat, options)
        assert result.width == 10
        assert result.height == 10
        assert result.confidence == pgr.Confidence.LOW

    def test_forced_grid_honors_requested_dimensions_with_offset_phase(self):
        art = make_random_art()
        scaled = upscale_nearest(art, 4).astype(np.float32)
        cropped = scaled[1:, 2:, :]
        options = pgr.RecoverOptions(cells_x=16, cells_y=12)
        result = pgr.recover_pixels(cropped, options)
        assert result.width == 16
        assert result.height == 12
        recovered = np.clip(np.round(result.image[:, :, :3]), 0, 255).astype(np.uint8)
        assert np.array_equal(recovered, art)

    def test_parse_cells_accepts_multiplication_sign(self):
        assert pgr.parse_cells("16\u00d712") == (16, 12)


# ---------------------------------------------------------------------------
# Output safety
# ---------------------------------------------------------------------------

class TestOutputSafety:
    def test_atomic_write_never_overwrites(self, tmp_path: Path):
        target = tmp_path / "file.txt"
        pgr.atomic_write_bytes(target, b"first")
        with pytest.raises(pgr.RecoveryError):
            pgr.atomic_write_bytes(target, b"second")
        assert target.read_bytes() == b"first"

    def test_unique_path_numbering(self, tmp_path: Path):
        first = pgr.unique_path(tmp_path, "stem.recovered", ".png")
        first.write_bytes(b"x")
        second = pgr.unique_path(tmp_path, "stem.recovered", ".png")
        assert second.name == "stem.recovered-1.png"

    def test_no_partial_left_on_success(self, tmp_path: Path):
        target = tmp_path / "out.bin"
        pgr.atomic_write_bytes(target, b"data")
        assert not list(tmp_path.glob("*.partial"))

    def test_atomic_write_cleans_up_when_no_overwrite_publish_fails(self, tmp_path: Path, monkeypatch):
        target = tmp_path / "file.txt"

        def publish_collision(src: Path, dst: Path) -> None:
            raise FileExistsError(dst)

        monkeypatch.setattr(pgr.os, "link", publish_collision)
        with pytest.raises(pgr.RecoveryError):
            pgr.atomic_write_bytes(target, b"data")
        assert not target.exists()
        assert not list(tmp_path.glob("*.partial"))


# ---------------------------------------------------------------------------
# CLI end-to-end
# ---------------------------------------------------------------------------

class TestSelfTest:
    def test_self_test_reports_estimator_failure_without_raising(self, monkeypatch):
        def fail_recovery(image, options=None):
            raise pgr.RecoveryError("boom")

        monkeypatch.setattr(pgr, "recover_pixels", fail_recovery)
        report = pgr.run_self_test()
        assert report["self_test"]["passed"] is False
        assert report["self_test"]["clean"]["passed"] is False


class TestCli:
    def run_cli(self, *cli_args: str) -> subprocess.CompletedProcess:
        script = Path(__file__).resolve().parent.parent / "scripts" / "pixel_grid_recover.py"
        return subprocess.run(
            [sys.executable, str(script), *cli_args],
            capture_output=True,
            text=True,
            timeout=120,
        )

    def test_cli_recovers_and_writes_outputs(self, tmp_path: Path):
        art = make_random_art()
        scaled = upscale_nearest(art, 4)
        src = tmp_path / "art.png"
        save_image(src, scaled)
        proc = self.run_cli(str(src), "-o", str(tmp_path / "out"), "--overlay", "--json")
        assert proc.returncode == 0, proc.stderr
        report = json.loads(proc.stdout.strip().splitlines()[-1])
        assert report["result"]["width"] == 16
        assert report["result"]["height"] == 12
        assert report["input"]["sha256"]
        assert report["tool"] == "pixel-grid-recover"
        out_files = list((tmp_path / "out").iterdir())
        assert any(f.name.endswith(".recovered.png") for f in out_files)
        assert any(f.name.endswith(".recovered.json") for f in out_files)
        assert any(f.name.endswith(".grid.png") for f in out_files)

    def test_cli_second_run_does_not_overwrite(self, tmp_path: Path):
        art = make_random_art()
        scaled = upscale_nearest(art, 4)
        src = tmp_path / "art.png"
        save_image(src, scaled)
        out = tmp_path / "out"
        assert self.run_cli(str(src), "-o", str(out)).returncode == 0
        assert self.run_cli(str(src), "-o", str(out)).returncode == 0
        recovered = sorted(out.glob("*.recovered*.png"))
        assert len(recovered) == 2
        names = {f.name for f in recovered}
        assert "art.recovered.png" in names
        assert "art.recovered-1.png" in names

    def test_cli_output_sidecars_share_numbered_stem(self, tmp_path: Path):
        art = make_random_art()
        scaled = upscale_nearest(art, 4)
        src = tmp_path / "art.png"
        save_image(src, scaled)
        out = tmp_path / "out"
        out.mkdir()
        (out / "art.recovered.png").write_bytes(b"pre-existing")
        proc = self.run_cli(str(src), "-o", str(out), "--overlay")
        assert proc.returncode == 0, proc.stderr
        assert (out / "art.recovered-1.png").is_file()
        assert (out / "art.recovered-1.json").is_file()
        assert (out / "art.grid-1.png").is_file()
        assert not (out / "art.recovered.json").exists()

    def test_cli_missing_file_exit_1(self, tmp_path: Path):
        proc = self.run_cli(str(tmp_path / "missing.png"))
        assert proc.returncode == 1

    def test_cli_usage_error_exit_2(self):
        proc = self.run_cli()
        assert proc.returncode == 2

    def test_cli_expands_literal_wildcard_inputs(self, tmp_path: Path):
        frames = tmp_path / "frames"
        frames.mkdir()
        art = make_random_art()
        scaled = upscale_nearest(art, 4)
        save_image(frames / "a.png", scaled)
        save_image(frames / "b.png", scaled)
        out = tmp_path / "out"
        proc = self.run_cli(str(frames / "*.png"), "-o", str(out), "--json")
        assert proc.returncode == 0, proc.stderr
        reports = [json.loads(line) for line in proc.stdout.strip().splitlines()]
        assert len(reports) == 2
        assert {report["input"]["file"] for report in reports} == {"a.png", "b.png"}

    def test_cli_version(self):
        proc = self.run_cli("--version")
        assert proc.returncode == 0
        assert pgr.TOOL_VERSION in proc.stdout

    def test_cli_self_test(self):
        proc = self.run_cli("--self-test", "--json")
        assert proc.returncode == 0, proc.stderr
        report = json.loads(proc.stdout.strip())
        assert report["self_test"]["passed"] is True
        assert report["self_test"]["clean"]["passed"] is True
        assert report["self_test"]["bad"]["passed"] is True
