#!/usr/bin/env python3
"""Image inspection: decode headers and detect blank screenshots.

Ported from the 100x-engineer-skill study (``lib/image.mjs``): a screenshot
is evidence only when it is real — decodable, large enough, and not one
flat color. Pure stdlib PNG decoding (zlib + unfiltering) so proof
receipts and visual verification need no imaging dependency.

- :func:`inspect_image` — type, dimensions, problems for PNG/JPEG/WebP/GIF.
- :func:`decode_png` — pixels of an 8-bit non-interlaced PNG, or a reason
  it could not be decoded.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}
SAMPLE_BUDGET = 60000
MIN_SIDE = 200
BLANK_SHARE = 0.99


@dataclass
class ImageInfo:
    """Inspection result: ``problems`` empty means the image is usable."""

    type: str | None
    width: int | None = None
    height: int | None = None
    dominant_share: float = 0.0
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _unfilter(raw: bytes, width: int, height: int, bpp: int) -> bytearray | None:
    stride = width * bpp
    out = bytearray(stride * height)
    for y in range(height):
        filter_type = raw[y * (stride + 1)]
        line = y * (stride + 1) + 1
        row = y * stride
        for x in range(stride):
            left = out[row + x - bpp] if x >= bpp else 0
            up = out[row - stride + x] if y > 0 else 0
            up_left = out[row - stride + x - bpp] if x >= bpp and y > 0 else 0
            value = raw[line + x]
            if filter_type == 0:
                result = value
            elif filter_type == 1:
                result = value + left
            elif filter_type == 2:
                result = value + up
            elif filter_type == 3:
                result = value + ((left + up) >> 1)
            elif filter_type == 4:
                result = value + _paeth(left, up, up_left)
            else:
                return None
            out[row + x] = result & 255
    return out


def _chunks_of(buffer: bytes) -> list[tuple[str, bytes]]:
    chunks: list[tuple[str, bytes]] = []
    offset = 8
    while offset + 12 <= len(buffer):
        length = struct.unpack_from(">I", buffer, offset)[0]
        ctype = buffer[offset + 4 : offset + 8].decode("latin1")
        end = offset + 8 + length
        if end + 4 > len(buffer):
            break
        chunks.append((ctype, buffer[offset + 8 : end]))
        offset = end + 4
        if ctype == "IEND":
            break
    return chunks


def decode_png(buffer: bytes) -> dict[str, object]:
    """Pixels of an 8-bit non-interlaced PNG, or a ``problem`` reason."""
    chunks = _chunks_of(buffer)
    header = next((data for ctype, data in chunks if ctype == "IHDR"), None)
    if header is None or len(header) < 13:
        return {"problem": "has no PNG header"}
    width, height = struct.unpack_from(">II", header, 0)
    depth, color_type = header[8], header[9]
    interlaced = header[12] == 1
    found: dict[str, object] = {"width": width, "height": height}
    if not any(ctype == "IEND" for ctype, _ in chunks):
        return {**found, "problem": "is cut off before the end of the file"}
    try:
        raw = zlib.decompress(b"".join(data for ctype, data in chunks if ctype == "IDAT"))
    except zlib.error:
        return {**found, "problem": "has damaged pixel data"}
    channels = CHANNELS.get(color_type)
    if depth != 8 or interlaced or channels is None:
        return found
    if len(raw) != (width * channels + 1) * height:
        return {**found, "problem": "has damaged pixel data"}
    pixels = _unfilter(raw, width, height, channels)
    if pixels is None:
        return {**found, "problem": "has damaged pixel data"}
    return {**found, "channels": channels, "pixels": pixels}


def _dominant_share(pixels: bytes | bytearray, channels: int, width: int, height: int) -> float:
    total = width * height
    step = max(1, total // SAMPLE_BUDGET)
    counts: dict[int, int] = {}
    sampled = 0
    for index in range(0, total, step):
        start = index * channels
        key = int.from_bytes(pixels[start : start + channels], "big")
        counts[key] = counts.get(key, 0) + 1
        sampled += 1
    return max(counts.values()) / sampled if sampled else 0.0


def _inspect_png(buffer: bytes) -> ImageInfo:
    decoded = decode_png(buffer)
    width = decoded.get("width")
    height = decoded.get("height")
    info = ImageInfo(
        type="png",
        width=width if isinstance(width, int) else None,
        height=height if isinstance(height, int) else None,
    )
    problem = decoded.get("problem")
    if isinstance(problem, str):
        info.problems.append(problem)
    pixels = decoded.get("pixels")
    channels = decoded.get("channels")
    if isinstance(pixels, bytearray) and isinstance(channels, int) and info.width and info.height:
        info.dominant_share = _dominant_share(pixels, channels, info.width, info.height)
    return info


def _inspect_jpeg(buffer: bytes) -> ImageInfo:
    offset = 2
    while offset + 9 < len(buffer):
        if buffer[offset] != 0xFF:
            return ImageInfo(type="jpeg", problems=["has a damaged JPEG header"])
        marker = buffer[offset + 1]
        length = struct.unpack_from(">H", buffer, offset + 2)[0]
        is_frame = 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC)
        if is_frame:
            height, width = struct.unpack_from(">HH", buffer, offset + 5)
            return ImageInfo(type="jpeg", width=width, height=height)
        offset += 2 + length
    return ImageInfo(type="jpeg", problems=["has no JPEG frame header"])


def _inspect_webp(buffer: bytes) -> ImageInfo:
    kind = buffer[12:16].decode("latin1")
    info = ImageInfo(type="webp")
    if kind == "VP8 " and len(buffer) >= 30:
        info.width = struct.unpack_from("<H", buffer, 26)[0] & 0x3FFF
        info.height = struct.unpack_from("<H", buffer, 28)[0] & 0x3FFF
    elif kind == "VP8L" and len(buffer) >= 25:
        bits = struct.unpack_from("<I", buffer, 21)[0]
        info.width = (bits & 0x3FFF) + 1
        info.height = ((bits >> 14) & 0x3FFF) + 1
    elif kind == "VP8X" and len(buffer) >= 30:
        info.width = int.from_bytes(buffer[24:27], "little") + 1
        info.height = int.from_bytes(buffer[27:30], "little") + 1
    else:
        info.problems.append("has no WebP frame header")
    return info


def inspect_image(path: Path) -> ImageInfo:
    """Inspect an image file: type, dimensions, and usability problems.

    Problems cover unreadable/truncated files, images smaller than
    ``MIN_SIDE``, and blank screenshots where one color covers at least
    ``BLANK_SHARE`` of the pixels (the page was probably not up).
    """
    try:
        buffer = path.read_bytes()
    except OSError:
        return ImageInfo(type=None, problems=["cannot be read"])
    if len(buffer) < 30:
        return ImageInfo(type=None, problems=["is too small to be an image"])
    if buffer[:8] == PNG_SIGNATURE:
        info = _inspect_png(buffer)
    elif buffer[0] == 0xFF and buffer[1] == 0xD8:
        info = _inspect_jpeg(buffer)
    elif buffer[:4] == b"RIFF" and buffer[8:12] == b"WEBP":
        info = _inspect_webp(buffer)
    elif buffer[:3] == b"GIF":
        width, height = struct.unpack_from("<HH", buffer, 6)
        info = ImageInfo(type="gif", width=width, height=height)
    else:
        return ImageInfo(type=None, problems=["is not a PNG, JPEG, WebP or GIF image"])
    if (
        info.width is not None
        and info.height is not None
        and (info.width < MIN_SIDE or info.height < MIN_SIDE)
    ):
        info.problems.append(
            f"is only {info.width} by {info.height} pixels — "
            f"a real screenshot is at least {MIN_SIDE} by {MIN_SIDE}"
        )
    if info.dominant_share >= BLANK_SHARE:
        percent = round(info.dominant_share * 100)
        info.problems.append(
            f"looks blank — {percent}% of it is one color; "
            "the page was probably not up when it was taken"
        )
    return info
