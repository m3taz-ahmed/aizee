"""pixel-grid-recover — recover the original low-resolution grid of scaled pixel art.

Clean-room implementation. The estimator is a within-cell edge-leak minimizer:
scaled pixel art is piecewise-constant on a regular grid, so correctly aligned
grid lines place almost all gradient energy ON cell boundaries. Misaligned or
coarse grids leak edge energy into cell interiors. The tool scans integer cell
counts per axis, refines period and phase continuously, samples cell centers,
and reports honest confidence instead of pretending success.

Design principles borrowed from production imaging tools:
- never overwrite existing files; write atomically (.partial then rename)
- bounded, explicit inputs; deterministic output for the same input
- machine-readable JSON provenance with the input's SHA-256
- no network access, ever; all processing is local

Dependencies: numpy + Pillow only.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import io
import json
import os
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, cast

import numpy as np
from PIL import Image

TOOL_VERSION = "1.1.0"
DEFAULT_MARGIN_PX = 1.5
DEFAULT_MIN_CELL_PX = 1.8
DEFAULT_MAX_CELL_PX = 128.0
DEFAULT_MAX_INPUT_PIXELS = 64_000_000
CENTER_INNER_FRAC = 0.5


class Confidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    FAILED = "failed"


class RecoveryError(RuntimeError):
    """Raised when a grid cannot be estimated at all."""


@dataclass
class AxisEstimate:
    cells: int
    period: float
    offset: float
    leak: float
    depth: float
    lines: list[float] = field(default_factory=list)

    def public_dict(self) -> dict[str, float | int]:
        return {
            "cells": self.cells,
            "period": round(self.period, 4),
            "offset": round(self.offset, 4),
            "edge_leak": round(self.leak, 4),
            "edge_concentration": round(self.depth, 4),
        }


@dataclass
class RecoveryResult:
    image: np.ndarray
    x_axis: AxisEstimate
    y_axis: AxisEstimate
    confidence: Confidence
    warnings: list[str]

    @property
    def width(self) -> int:
        return int(self.image.shape[1])

    @property
    def height(self) -> int:
        return int(self.image.shape[0])


@dataclass
class RecoverOptions:
    min_cell_px: float = DEFAULT_MIN_CELL_PX
    max_cell_px: float = DEFAULT_MAX_CELL_PX
    margin_px: float = DEFAULT_MARGIN_PX
    inner_frac: float = CENTER_INNER_FRAC
    max_input_pixels: int = DEFAULT_MAX_INPUT_PIXELS
    cells_x: int | None = None
    cells_y: int | None = None


# ---------------------------------------------------------------------------
# Image loading
# ---------------------------------------------------------------------------

def load_image(path: Path, max_input_pixels: int = DEFAULT_MAX_INPUT_PIXELS) -> np.ndarray:
    """Load any Pillow-supported image as float32 HxWxC in [0, 255].

    Keeps alpha when present (RGBA); otherwise RGB. GIFs use their first frame.
    """
    with Image.open(path) as opened:
        width, height = opened.size
        if width * height > max_input_pixels:
            raise RecoveryError(f"image exceeds the {max_input_pixels}-pixel input safety bound")
        if getattr(opened, "is_animated", False):
            opened.seek(0)
        if opened.mode == "RGBA":
            frame = opened.copy()
        elif opened.mode in ("LA", "PA") or "A" in opened.mode or "transparency" in opened.info:
            frame = opened.convert("RGBA")
        else:
            frame = opened.convert("RGB")
        arr = np.asarray(frame, dtype=np.float32)
    return cast(np.ndarray, arr.copy())


# ---------------------------------------------------------------------------
# Axis estimation
# ---------------------------------------------------------------------------

def diff_energy(image: np.ndarray, axis: int) -> np.ndarray:
    """Squared first-difference energy along one axis, averaged over the other.

    axis=1 (x): energy at vertical boundaries between columns; index i of the
    result sits at continuous boundary coordinate i+1.
    """
    channels = image
    if axis == 1:
        d = np.diff(channels, axis=1)
        e = np.mean(np.sum(d * d, axis=2), axis=0)
    else:
        d = np.diff(channels, axis=0)
        e = np.mean(np.sum(d * d, axis=2), axis=1)
    return cast(np.ndarray, e.astype(np.float64))


def diff2_energy(image: np.ndarray, axis: int) -> np.ndarray:
    """Squared second-difference energy along one axis.

    Second differences fire wherever the slope changes: at cell boundaries of
    nearest-neighbour-scaled art and at lattice sites of smoothly resampled
    art. That makes them a scaling-type-agnostic periodicity signal, which is
    what the scan needs; exact line placement is refined later on first
    differences.
    """
    channels = image
    if axis == 1:
        d = np.diff(channels, n=2, axis=1)
        e = np.mean(np.sum(d * d, axis=2), axis=0)
    else:
        d = np.diff(channels, n=2, axis=0)
        e = np.mean(np.sum(d * d, axis=2), axis=1)
    return cast(np.ndarray, e.astype(np.float64))


def edge_leak(energy: np.ndarray, period: float, offset: float, margin_px: float) -> float:
    """Fraction of diff energy falling inside cells, away from grid lines.

    Positions are boundary coordinates 1..L-1. A position is interior when its
    distance to the nearest grid line exceeds margin_px (capped at 30% of the
    period so tiny cells still have interior).
    """
    total = float(np.sum(energy))
    if total <= 0.0 or period <= 0.0:
        return 0.0
    length = len(energy) + 1
    pos = np.arange(1, length, dtype=np.float64)
    u = np.mod(pos - offset, period)
    dist = np.minimum(u, period - u)
    margin = min(margin_px, period * 0.3)
    interior = dist > margin
    if not np.any(interior):
        return 0.0
    return float(np.sum(energy[interior]) / total)


def scan_concentration(
    energy: np.ndarray,
    length: int,
    min_cell_px: float,
    max_cell_px: float,
) -> list[tuple[int, float, float]]:
    """Circular edge concentration for every integer cell count.

    For each candidate period the diff positions are projected onto the unit
    circle at that frequency. Edges of scaled pixel art sit on one periodic
    grid, so at the true period their phasors add up in phase; at wrong periods
    they drift apart, and at harmonics they split into opposing clusters that
    cancel. The measure needs no phase assumption and returns the phase too.

    Returns (cells, concentration, phase_offset) rows.
    """
    total = float(np.sum(energy))
    if total <= 0.0:
        return []
    pos = np.arange(1, len(energy) + 1, dtype=np.float64)
    nx_max = min(int(length / min_cell_px), length)
    nx_min = max(2, int(np.ceil(length / max_cell_px)))
    out: list[tuple[int, float, float]] = []
    for nx in range(nx_min, nx_max + 1):
        period = length / nx
        z = np.sum(energy * np.exp(2j * np.pi * pos / period))
        conc = float(np.abs(z) / total)
        phase = float((np.angle(z) * period / (2.0 * np.pi)) % period)
        out.append((nx, conc, phase))
    return out


def concentration_at_period(energy: np.ndarray, period: float) -> float:
    """Phase-free edge concentration at one continuous period."""
    total = float(np.sum(energy))
    if total <= 0.0 or period <= 0.0:
        return 0.0
    pos = np.arange(1, len(energy) + 1, dtype=np.float64)
    z = np.sum(energy * np.exp(2j * np.pi * pos / period))
    return float(np.abs(z) / total)


def circular_phase(energy: np.ndarray, period: float) -> float:
    """Phase at which the energy mass concentrates modulo period.

    The angle of the energy-weighted phasor mean points at the center of mass
    of the edge distribution within the period, so spread but symmetric edges
    still yield the true boundary phase.
    """
    total = float(np.sum(energy))
    if total <= 0.0 or period <= 0.0:
        return 0.0
    pos = np.arange(1, len(energy) + 1, dtype=np.float64)
    z = np.sum(energy * np.exp(2j * np.pi * pos / period))
    return float((np.angle(z) * period / (2.0 * np.pi)) % period)


def _best_concentration(signals: tuple[np.ndarray, ...], period: float) -> float:
    return max(concentration_at_period(signal, period) for signal in signals)


def refine_period(
    signals: tuple[np.ndarray, ...],
    initial_period: float,
    min_cell_px: float,
    max_cell_px: float,
) -> tuple[float, float]:
    """Continuously refine an integer-count period estimate near its scan peak."""
    best_period = initial_period
    best_conc = _best_concentration(signals, initial_period)
    for fraction in (0.04, 0.008, 0.0015):
        span = best_period * fraction
        lower = max(min_cell_px, best_period - span)
        upper = min(max_cell_px, best_period + span)
        if upper <= lower:
            break
        for candidate_value in np.linspace(lower, upper, 41):
            candidate = float(candidate_value)
            conc = _best_concentration(signals, candidate)
            if conc > best_conc + 1e-12:
                best_period = candidate
                best_conc = conc
    return best_period, best_conc


def prefer_fundamental_period(
    signals: tuple[np.ndarray, ...],
    period: float,
    conc: float,
    min_cell_px: float,
    max_cell_px: float,
) -> tuple[float, float]:
    """Prefer the coarsest credible integer multiple over exact harmonics."""
    best_period, best_conc = period, conc
    required = max(0.5, conc * 0.95)
    max_multiple = int(max_cell_px // period)
    for multiple in range(2, max_multiple + 1):
        coarser, coarser_conc = refine_period(
            signals,
            period * multiple,
            min_cell_px,
            max_cell_px,
        )
        if coarser_conc >= required:
            best_period, best_conc = coarser, coarser_conc
    return best_period, best_conc


def scan_maxima(scan: list[tuple[int, float, float]], limit: int = 6) -> list[tuple[int, float, float]]:
    """Local maxima of the concentration curve, strongest first.

    Returns (cells, concentration, phase) rows. Maxima below 0.08 absolute
    concentration are noise-floor artefacts and dropped.
    """
    if len(scan) < 3:
        return []
    conc = np.array([c for _, c, _ in scan], dtype=np.float64)
    counts = [n for n, _, _ in scan]
    phases = {n: ph for n, _, ph in scan}
    out: list[tuple[int, float, float]] = []
    for i in range(1, len(scan) - 1):
        center, left, right = conc[i], conc[i - 1], conc[i + 1]
        if center > left and center >= right and center >= 0.08:
            out.append((counts[i], float(center), phases[counts[i]]))
    out.sort(key=lambda row: -row[1])
    return out[:limit]


def grid_lines(length: int, period: float, offset: float) -> list[float]:
    """Continuous grid lines covering [0, length]; outer lines are the exact edges.

    Lines within a tiny margin of an edge are dropped: they are phase noise
    producing a sliver cell, never a real pixel column. Partial edge cells of
    meaningful width (cropped sources) survive.
    """
    edge_epsilon = min(1.0, period * 0.1)
    interior: list[float] = []
    x = offset % period
    if x <= 0.0:
        x += period
    while x < length:
        if x >= edge_epsilon and length - x >= edge_epsilon:
            interior.append(float(x))
        x += period
    return [0.0, *interior, float(length)]


def scan_axis(
    image: np.ndarray,
    axis: int,
    length: int,
    options: RecoverOptions,
) -> tuple[np.ndarray, np.ndarray, list[tuple[int, float, float]]]:
    """Diff energy plus pooled concentration maxima candidates for one axis.

    Scans both first and second differences: impulse-edged images (nearest-
    neighbour scaling, compression) peak cleanly in d1 while noise drowns
    their curvature; smoothly resampled images carry the lattice in curvature
    instead. Pooling covers both regimes.
    """
    energy = diff_energy(image, axis)
    if float(np.sum(energy)) <= 1e-9:
        raise RecoveryError("image has no gradient energy on this axis")
    curvature = diff2_energy(image, axis)
    if float(np.sum(curvature)) <= 1e-9:
        raise RecoveryError("image has no curvature energy on this axis")
    scan1 = scan_concentration(energy, length, options.min_cell_px, options.max_cell_px)
    scan2 = scan_concentration(curvature, length, options.min_cell_px, options.max_cell_px)
    pooled: dict[int, tuple[int, float, float]] = {}
    for row in scan_maxima(scan1) + scan_maxima(scan2):
        if row[0] not in pooled or row[1] > pooled[row[0]][1]:
            pooled[row[0]] = row
    maxima = sorted(pooled.values(), key=lambda row: -row[1])[:8]
    if not maxima:
        raise RecoveryError("no periodic grid structure found in this axis")
    return energy, curvature, maxima


def pick_candidate(maxima: list[tuple[int, float, float]]) -> tuple[int, float]:
    """Pick the lattice candidate: the fundamental concentrates ALL edges in
    one phase cluster, so it carries the highest concentration; harmonics and
    structure peaks split the mass and score lower. Near-ties break toward the
    coarsest period, the canonical interpretation."""
    top_conc = max(row[1] for row in maxima)
    near = [row for row in maxima if row[1] >= top_conc * 0.95]
    cells, conc, _phase = min(near, key=lambda row: row[0])
    return cells, conc


def estimate_candidate_period(
    energy: np.ndarray,
    curvature: np.ndarray,
    length: int,
    cells: int,
    options: RecoverOptions,
    *,
    fundamental: bool,
) -> tuple[float, float]:
    """Continuously refine a scan candidate, optionally suppressing harmonics."""
    signals = (energy, curvature)
    max_period = min(options.max_cell_px, length / 2.0)
    period, depth = refine_period(signals, length / cells, options.min_cell_px, max_period)
    if fundamental:
        period, depth = prefer_fundamental_period(
            signals,
            period,
            depth,
            options.min_cell_px,
            max_period,
        )
    return period, depth


def finalize_forced_axis(
    energy: np.ndarray,
    length: int,
    cells: int,
    conc: float,
    options: RecoverOptions,
    period: float,
) -> AxisEstimate:
    """Finalize a user-forced cell count, preserving cropped partial edge cells.

    The requested count is authoritative. A continuous lattice is used only
    when it yields exactly that count over the input; otherwise the safe
    fallback is the uniform length/cells grid.
    """
    offset = circular_phase(energy, period)
    lines = grid_lines(length, period, offset)
    if len(lines) - 1 == cells:
        final_period = period
        final_conc = conc
    else:
        final_period = length / cells
        final_conc = concentration_at_period(energy, final_period)
        offset = 0.0
        lines = [length * index / cells for index in range(cells + 1)]
    leak = edge_leak(energy, final_period, offset, options.margin_px)
    return AxisEstimate(
        cells=cells,
        period=final_period,
        offset=offset,
        leak=leak,
        depth=final_conc,
        lines=lines,
    )


def finalize_axis(
    energy: np.ndarray,
    length: int,
    cells: int,
    conc: float,
    options: RecoverOptions,
    *,
    period: float | None = None,
) -> AxisEstimate:
    """Finalize exact phase, grid lines, and leak for a chosen period."""
    final_period = length / cells if period is None else period
    offset = circular_phase(energy, final_period)
    lines = grid_lines(length, final_period, offset)
    cell_count = len(lines) - 1
    leak = edge_leak(energy, final_period, offset, options.margin_px)
    return AxisEstimate(
        cells=cell_count,
        period=final_period,
        offset=offset,
        leak=leak,
        depth=conc,
        lines=lines,
    )


# ---------------------------------------------------------------------------
# Cell sampling
# ---------------------------------------------------------------------------

def sample_cells(image: np.ndarray, x_lines: list[float], y_lines: list[float], inner_frac: float) -> np.ndarray:
    """Median of the central inner_frac region of every cell, per channel."""
    height, width, channels = image.shape
    out = np.zeros((len(y_lines) - 1, len(x_lines) - 1, channels), dtype=np.float32)
    col_centers = np.arange(width, dtype=np.float64) + 0.5
    row_centers = np.arange(height, dtype=np.float64) + 0.5
    for iy in range(len(y_lines) - 1):
        y0, y1 = y_lines[iy], y_lines[iy + 1]
        cy = (y0 + y1) / 2.0
        hy = (y1 - y0) * inner_frac / 2.0
        rows = np.abs(row_centers - cy) <= max(hy, 0.5)
        if not np.any(rows):
            rows = np.abs(row_centers - cy) <= 0.5
        for ix in range(len(x_lines) - 1):
            x0, x1 = x_lines[ix], x_lines[ix + 1]
            cx = (x0 + x1) / 2.0
            hx = (x1 - x0) * inner_frac / 2.0
            cols = np.abs(col_centers - cx) <= max(hx, 0.5)
            if not np.any(cols):
                cols = np.abs(col_centers - cx) <= 0.5
            block = image[np.ix_(rows, cols, np.arange(channels))]
            out[iy, ix] = np.median(block.reshape(-1, channels), axis=0)
    return out


# ---------------------------------------------------------------------------
# Confidence and top-level recovery
# ---------------------------------------------------------------------------

def score_confidence(x_axis: AxisEstimate, y_axis: AxisEstimate) -> tuple[Confidence, list[str]]:
    warnings: list[str] = []
    conc = min(x_axis.depth, y_axis.depth)
    leak = max(x_axis.leak, y_axis.leak)
    if conc <= 0.0:
        confidence = Confidence.LOW
    elif conc >= 0.5 and leak <= 0.55:
        confidence = Confidence.HIGH
    elif conc >= 0.25:
        confidence = Confidence.MEDIUM
    else:
        confidence = Confidence.LOW
    if x_axis.period < 2.2 or y_axis.period < 2.2:
        warnings.append("estimated cell size is very small; input may not be scaled pixel art")
    if x_axis.cells < 4 or y_axis.cells < 4:
        warnings.append("very few cells detected; verify the result visually")
    return confidence, warnings


def recover_pixels(image: np.ndarray, options: RecoverOptions | None = None) -> RecoveryResult:
    """Recover the original pixel grid of a scaled pixel-art image.

    Deterministic: the same input array and options always give the same result.
    """
    options = options or RecoverOptions()
    height, width = image.shape[0], image.shape[1]
    if width < 8 or height < 8:
        raise RecoveryError("image too small to contain a recoverable grid")
    if width * height > options.max_input_pixels:
        raise RecoveryError(f"image exceeds the {options.max_input_pixels}-pixel input safety bound")
    if options.cells_x and options.cells_y:
        x_energy = diff_energy(image, 1)
        y_energy = diff_energy(image, 0)
        x_curvature = diff2_energy(image, 1)
        y_curvature = diff2_energy(image, 0)
        x_period, x_conc = estimate_candidate_period(
            x_energy, x_curvature, width, options.cells_x, options, fundamental=False
        )
        y_period, y_conc = estimate_candidate_period(
            y_energy, y_curvature, height, options.cells_y, options, fundamental=False
        )
        x_axis = finalize_forced_axis(x_energy, width, options.cells_x, x_conc, options, x_period)
        y_axis = finalize_forced_axis(y_energy, height, options.cells_y, y_conc, options, y_period)
    else:
        x_energy, x_curvature, x_maxima = scan_axis(image, 1, width, options)
        y_energy, y_curvature, y_maxima = scan_axis(image, 0, height, options)
        x_cells, _x_scan_conc = pick_candidate(x_maxima)
        y_cells, _y_scan_conc = pick_candidate(y_maxima)
        x_period, x_conc = estimate_candidate_period(
            x_energy, x_curvature, width, x_cells, options, fundamental=True
        )
        y_period, y_conc = estimate_candidate_period(
            y_energy, y_curvature, height, y_cells, options, fundamental=True
        )
        # Squareness prior: pixel-art cells are square and scaling is almost
        # always uniform, so the two axes should agree on cell size. Resolve
        # harmonics before comparing; otherwise a perfect half-period can make
        # the trustworthy axis look wrong. A reconciled candidate is refined
        # but not harmonic-shifted again, because the trusted axis is the
        # evidence that selects its fundamental.
        ratio = max(x_period, y_period) / min(x_period, y_period)
        if ratio > 1.5:
            if x_conc >= y_conc:
                retry = reconcile_axis(y_maxima, height, x_period)
                if retry is not None:
                    y_cells, _y_scan_conc = retry
                    y_period, y_conc = estimate_candidate_period(
                        y_energy, y_curvature, height, y_cells, options, fundamental=False
                    )
            else:
                retry = reconcile_axis(x_maxima, width, y_period)
                if retry is not None:
                    x_cells, _x_scan_conc = retry
                    x_period, x_conc = estimate_candidate_period(
                        x_energy, x_curvature, width, x_cells, options, fundamental=False
                    )
        x_axis = finalize_axis(x_energy, width, x_cells, x_conc, options, period=x_period)
        y_axis = finalize_axis(y_energy, height, y_cells, y_conc, options, period=y_period)
    confidence, warnings = score_confidence(x_axis, y_axis)
    recovered = sample_cells(image, x_axis.lines, y_axis.lines, options.inner_frac)
    return RecoveryResult(image=recovered, x_axis=x_axis, y_axis=y_axis, confidence=confidence, warnings=warnings)


def reconcile_axis(
    maxima: list[tuple[int, float, float]],
    length: int,
    target_period: float,
) -> tuple[int, float] | None:
    """Strongest candidate whose period is square-compatible with the trusted
    axis, or None when the axis has no such candidate."""
    compatible = [row for row in maxima if 0.75 <= (length / row[0]) / target_period <= 1.33]
    if not compatible:
        return None
    cells, conc, _phase = max(compatible, key=lambda row: row[1])
    return cells, conc


# ---------------------------------------------------------------------------
# Atomic, never-overwriting output
# ---------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_bytes(target: Path, data: bytes) -> None:
    """Write data atomically with no-overwrite publication of a complete temporary file."""
    if target.exists():
        raise RecoveryError(f"refusing to overwrite existing file: {target.name}")
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=target.stem + ".", suffix=".partial")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        try:
            os.link(tmp, target)
        except FileExistsError as exc:
            raise RecoveryError(f"refusing to overwrite existing file: {target.name}") from exc
        except OSError as exc:
            raise RecoveryError(f"filesystem cannot publish atomic no-overwrite output: {exc}") from exc
        tmp.unlink()
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        finally:
            raise


def unique_path(folder: Path, stem: str, suffix: str) -> Path:
    """First free name among stem<suffix>, stem-1<suffix>, ... never an existing file."""
    candidate = folder / f"{stem}{suffix}"
    counter = 1
    while candidate.exists() or candidate.with_suffix(".partial").exists():
        candidate = folder / f"{stem}-{counter}{suffix}"
        counter += 1
    return candidate


def unique_output_paths(folder: Path, stem: str, want_overlay: bool) -> tuple[Path, Path, Path | None]:
    """First free image/json/overlay group sharing one numbered output stem."""
    counter = 0
    while True:
        tag = "" if counter == 0 else f"-{counter}"
        image = folder / f"{stem}.recovered{tag}.png"
        sidecar = folder / f"{stem}.recovered{tag}.json"
        overlay = folder / f"{stem}.grid{tag}.png" if want_overlay else None
        candidates = [image, sidecar]
        if overlay is not None:
            candidates.append(overlay)
        if all(not candidate.exists() for candidate in candidates):
            return image, sidecar, overlay
        counter += 1


def save_png_atomic(image_array: np.ndarray, target: Path) -> None:
    arr = np.clip(np.round(image_array), 0, 255).astype(np.uint8)
    mode = "RGBA" if arr.shape[2] == 4 else "RGB"
    buffer = io.BytesIO()
    Image.fromarray(arr, mode=mode).save(buffer, format="PNG", optimize=True)
    atomic_write_bytes(target, buffer.getvalue())


def save_json_atomic(payload: dict[str, Any], target: Path) -> None:
    data = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    atomic_write_bytes(target, data)


# ---------------------------------------------------------------------------
# Overlay rendering
# ---------------------------------------------------------------------------

def render_overlay(source: np.ndarray, x_lines: list[float], y_lines: list[float]) -> np.ndarray:
    """Input copy with red vertical / cyan horizontal grid lines blended in."""
    out = source[:, :, :3].copy()
    height, width = out.shape[0], out.shape[1]
    for x in x_lines:
        col = round(x - 0.5)
        if 0 <= col < width:
            out[:, col, 0] = np.minimum(out[:, col, 0] * 0.4 + 180.0, 255.0)
            out[:, col, 1:] *= 0.5
    for y in y_lines:
        row = round(y - 0.5)
        if 0 <= row < height:
            out[row, :, 1] = np.minimum(out[row, :, 1] * 0.4 + 180.0, 255.0)
            out[row, :, 2] = np.minimum(out[row, :, 2] * 0.4 + 180.0, 255.0)
            out[row, :, 0] *= 0.5
    return cast(np.ndarray, out)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def process_one(path: Path, out_dir: Path, options: RecoverOptions, want_overlay: bool) -> dict[str, Any]:
    source = load_image(path, options.max_input_pixels)
    result = recover_pixels(source, options)
    stem = path.stem
    image_target, json_target, overlay_target = unique_output_paths(out_dir, stem, want_overlay)
    save_png_atomic(result.image, image_target)
    if want_overlay and overlay_target is not None:
        overlay = render_overlay(source, result.x_axis.lines, result.y_axis.lines)
        save_png_atomic(overlay, overlay_target)
    report = {
        "tool": "pixel-grid-recover",
        "version": TOOL_VERSION,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "input": {
            "file": path.name,
            "sha256": sha256_file(path),
            "width": int(source.shape[1]),
            "height": int(source.shape[0]),
            "channels": int(source.shape[2]),
        },
        "parameters": {
            "min_cell_px": options.min_cell_px,
            "max_cell_px": options.max_cell_px,
            "margin_px": options.margin_px,
            "inner_frac": options.inner_frac,
            "max_input_pixels": options.max_input_pixels,
            "cells_x_forced": options.cells_x,
            "cells_y_forced": options.cells_y,
        },
        "result": {
            "width": result.width,
            "height": result.height,
            "confidence": result.confidence.value,
            "x_axis": result.x_axis.public_dict(),
            "y_axis": result.y_axis.public_dict(),
        },
        "outputs": {
            "image": image_target.name,
            "overlay": overlay_target.name if overlay_target else None,
        },
        "warnings": result.warnings,
        "notes": "deterministic local recovery; no AI model, no network access",
    }
    save_json_atomic(report, json_target)
    return report


def expand_input_paths(inputs: list[Path]) -> list[Path]:
    """Expand literal wildcard inputs ourselves so PowerShell batch usage works."""
    expanded: list[Path] = []
    for path in inputs:
        text = str(path)
        if glob.has_magic(text):
            matches = sorted(Path(match) for match in glob.glob(text, recursive=True))
            expanded.extend(matches or [path])
        else:
            expanded.append(path)
    return expanded


def run_self_test() -> dict[str, Any]:
    """Run deterministic embedded clean and bad fixtures."""
    palette = np.array(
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
    rng = np.random.default_rng(7)
    art = palette[rng.integers(0, len(palette), size=(12, 16))]
    scaled = np.repeat(np.repeat(art, 4, axis=0), 4, axis=1).astype(np.float32)
    try:
        clean_result = recover_pixels(scaled)
    except RecoveryError as exc:
        clean_passed = False
        clean = {
            "passed": False,
            "expected_size": f"{art.shape[1]}x{art.shape[0]}",
            "outcome": "rejected",
            "detail": str(exc),
        }
    else:
        recovered = np.clip(np.round(clean_result.image[:, :, :3]), 0, 255).astype(np.uint8)
        colors_exact = bool(np.array_equal(recovered, art))
        clean_passed = (
            clean_result.width == art.shape[1]
            and clean_result.height == art.shape[0]
            and colors_exact
            and clean_result.confidence in (Confidence.HIGH, Confidence.MEDIUM)
        )
        clean = {
            "passed": clean_passed,
            "expected_size": f"{art.shape[1]}x{art.shape[0]}",
            "actual_size": f"{clean_result.width}x{clean_result.height}",
            "colors_exact": colors_exact,
            "confidence": clean_result.confidence.value,
        }

    noise_rng = np.random.default_rng(42)
    noise = noise_rng.integers(0, 255, size=(72, 96, 3)).astype(np.float32)
    try:
        bad_result = recover_pixels(noise)
    except RecoveryError as exc:
        bad_passed = True
        bad = {"passed": True, "outcome": "rejected", "detail": str(exc)}
    else:
        bad_passed = bad_result.confidence != Confidence.HIGH
        bad = {
            "passed": bad_passed,
            "outcome": "confidence",
            "confidence": bad_result.confidence.value,
            "actual_size": f"{bad_result.width}x{bad_result.height}",
        }
    return {
        "tool": "pixel-grid-recover",
        "version": TOOL_VERSION,
        "self_test": {
            "passed": bool(clean_passed and bad_passed),
            "clean": clean,
            "bad": bad,
        },
        "notes": "embedded deterministic fixtures; no files written, no network access",
    }


def parse_cells(value: str) -> tuple[int, int]:
    parts = value.lower().replace("\u00d7", "x").split("x")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("cells must be WxH, e.g. 253x141")
    try:
        w, h = int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise argparse.ArgumentTypeError("cells must be integers") from exc
    if w < 1 or h < 1:
        raise argparse.ArgumentTypeError("cells must be positive")
    return w, h


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pixel-grid-recover",
        description="Recover the original low-resolution pixel grid of scaled pixel art. Local, deterministic, no AI.",
        epilog="Limits: cannot reconstruct photographs, natural images, missing detail, or OCR content destroyed before scaling; low confidence means do not trust the grid.",
    )
    parser.add_argument("inputs", nargs="*", type=Path, help="image file(s) or wildcard pattern(s) to recover")
    parser.add_argument("-o", "--out", type=Path, help="output folder (default: beside each input)")
    parser.add_argument("--overlay", action="store_true", help="also write a grid-overlay review image")
    parser.add_argument("--cells", type=parse_cells, help="force the grid size as WxH (skips auto-detection)")
    parser.add_argument("--min-cell", type=float, default=DEFAULT_MIN_CELL_PX, help="smallest pixel-cell size in px (default 1.8)")
    parser.add_argument("--max-cell", type=float, default=DEFAULT_MAX_CELL_PX, help="largest pixel-cell size in px (default 128)")
    parser.add_argument("--margin", type=float, default=DEFAULT_MARGIN_PX, help="edge margin in px (default 1.5)")
    parser.add_argument("--max-input-pixels", type=int, default=DEFAULT_MAX_INPUT_PIXELS, help="input safety bound in pixels (default 64000000)")
    parser.add_argument("--strict", action="store_true", help="exit 1 when any result is low confidence")
    parser.add_argument("--json", action="store_true", dest="print_json", help="print each report JSON to stdout")
    parser.add_argument("--self-test", action="store_true", help="run embedded deterministic fixtures and exit")
    parser.add_argument("--version", action="version", version=f"%(prog)s {TOOL_VERSION}")
    parser.add_argument("-q", "--quiet", action="store_true", help="suppress progress output")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        report = run_self_test()
        if args.print_json:
            print(json.dumps(report, ensure_ascii=False))
        else:
            status = "pass" if report["self_test"]["passed"] else "fail"
            print(f"self-test: {status}")
        return 0 if report["self_test"]["passed"] else 1
    if not args.inputs:
        parser.error("inputs are required unless --self-test is used")
    options = RecoverOptions(
        min_cell_px=args.min_cell,
        max_cell_px=args.max_cell,
        margin_px=args.margin,
        max_input_pixels=args.max_input_pixels,
        cells_x=args.cells[0] if args.cells else None,
        cells_y=args.cells[1] if args.cells else None,
    )
    failures = 0
    low_confidence = 0
    for path in expand_input_paths(args.inputs):
        if not path.is_file():
            print(f"error: not a file: {path}", file=sys.stderr)
            failures += 1
            continue
        out_dir = args.out or path.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        try:
            report = process_one(path, out_dir, options, args.overlay)
        except (RecoveryError, OSError, ValueError) as exc:
            print(f"error: {path.name}: {exc}", file=sys.stderr)
            failures += 1
            continue
        confidence = report["result"]["confidence"]
        if confidence == Confidence.LOW.value:
            low_confidence += 1
        if args.print_json:
            print(json.dumps(report, ensure_ascii=False))
        elif not args.quiet:
            size = f"{report['result']['width']}x{report['result']['height']}"
            print(f"{path.name}: {size} ({confidence}) -> {report['outputs']['image']}")
    if failures:
        return 1
    if args.strict and low_confidence:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
