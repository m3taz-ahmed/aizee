"""Tests for runtime/image_inspect — PNG decoding and blank detection."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

from runtime.image_inspect import decode_png, inspect_image


def _png_chunk(ctype: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


def make_png(width: int, height: int, rgb: tuple[int, int, int] | None = None, noisy: bool = False) -> bytes:
    """A valid non-interlaced 8-bit RGB PNG; solid color or per-pixel noise."""
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    rows = bytearray()
    for y in range(height):
        rows.append(0)  # filter type 0
        for x in range(width):
            if noisy:
                rows.extend(((x * 7 + y) % 256, (x + y * 13) % 256, (x * y + 3) % 256))
            else:
                rows.extend(rgb or (255, 255, 255))
    data = zlib.compress(bytes(rows))
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", data)
        + _png_chunk(b"IEND", b"")
    )


def make_jpeg(width: int = 640, height: int = 480) -> bytes:
    frame = bytes([0xFF, 0xC0]) + struct.pack(">H", 8 + 3) + bytes([8]) + struct.pack(">HH", height, width) + bytes([3])
    return bytes([0xFF, 0xD8]) + frame + b"\x00" * 40


class TestDecodePng:
    def test_decodes_valid_rgb(self) -> None:
        decoded = decode_png(make_png(4, 4, noisy=True))
        assert decoded.get("width") == 4
        assert "pixels" in decoded
        assert decoded.get("channels") == 3

    def test_no_header(self) -> None:
        assert decode_png(b"\x89PNG\r\n\x1a\n" + b"x" * 4)["problem"] == "has no PNG header"

    def test_cut_off_before_iend(self) -> None:
        png = make_png(4, 4)
        iend = png.rfind(b"IEND") - 4
        png[:iend] + png[iend + 12 :]
        # remove the IEND chunk bytes entirely
        cut = png[: iend - 4] if iend > 4 else png[:8]
        result = decode_png(cut + b"\x00" * 2)
        assert "problem" in result

    def test_damaged_idat(self) -> None:
        header = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
        png = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", header)
            + _png_chunk(b"IDAT", b"not-zlib-data!!")
            + _png_chunk(b"IEND", b"")
        )
        assert decode_png(png)["problem"] == "has damaged pixel data"

    def test_wrong_length_pixel_data(self) -> None:
        header = struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)
        data = zlib.compress(b"\x00" * 10)
        png = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", header)
            + _png_chunk(b"IDAT", data)
            + _png_chunk(b"IEND", b"")
        )
        assert decode_png(png)["problem"] == "has damaged pixel data"

    def test_16bit_returns_dimensions_only(self) -> None:
        header = struct.pack(">IIBBBBB", 4, 4, 16, 2, 0, 0, 0)
        data = zlib.compress(b"\x00" * 100)
        png = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", header)
            + _png_chunk(b"IDAT", data)
            + _png_chunk(b"IEND", b"")
        )
        decoded = decode_png(png)
        assert "pixels" not in decoded
        assert decoded.get("width") == 4

    def test_bad_filter_byte(self) -> None:
        width, height = 2, 2
        header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        rows = bytearray()
        for _ in range(height):
            rows.append(9)  # invalid filter type
            rows.extend(b"\x00" * (width * 3))
        png = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", header)
            + _png_chunk(b"IDAT", zlib.compress(bytes(rows)))
            + _png_chunk(b"IEND", b"")
        )
        assert decode_png(png)["problem"] == "has damaged pixel data"

    def test_sub_filter_pixels(self) -> None:
        width, height = 2, 2
        header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        for filter_type in (1, 2, 3, 4):
            rows = bytearray()
            for _ in range(height):
                rows.append(filter_type)
                rows.extend(bytes([10, 20, 30, 40, 50, 60]))
            png = (
                b"\x89PNG\r\n\x1a\n"
                + _png_chunk(b"IHDR", header)
                + _png_chunk(b"IDAT", zlib.compress(bytes(rows)))
                + _png_chunk(b"IEND", b"")
            )
            assert "pixels" in decode_png(png), f"filter {filter_type}"


class TestInspectImage:
    def test_missing_file(self, tmp_path: Path) -> None:
        info = inspect_image(tmp_path / "nope.png")
        assert "cannot be read" in info.problems

    def test_too_small_file(self, tmp_path: Path) -> None:
        tiny = tmp_path / "tiny.png"
        tiny.write_bytes(b"\x89PNG")
        assert "is too small to be an image" in inspect_image(tiny).problems[0]

    def test_unknown_format(self, tmp_path: Path) -> None:
        f = tmp_path / "x.bin"
        f.write_bytes(b"\x00" * 40)
        assert "not a PNG, JPEG, WebP or GIF" in inspect_image(f).problems[0]

    def test_blank_png_flagged(self, tmp_path: Path) -> None:
        f = tmp_path / "blank.png"
        f.write_bytes(make_png(300, 300, rgb=(255, 255, 255)))
        info = inspect_image(f)
        assert any("looks blank" in p for p in info.problems)

    def test_noisy_png_clean(self, tmp_path: Path) -> None:
        f = tmp_path / "noisy.png"
        f.write_bytes(make_png(300, 300, noisy=True))
        info = inspect_image(f)
        assert info.problems == []
        assert info.ok

    def test_small_dimensions_flagged(self, tmp_path: Path) -> None:
        f = tmp_path / "small.png"
        f.write_bytes(make_png(100, 100, noisy=True))
        info = inspect_image(f)
        assert any("is only 100 by 100" in p for p in info.problems)

    def test_png_with_problem_still_reports_size(self, tmp_path: Path) -> None:
        f = tmp_path / "cut.png"
        data = make_png(300, 300, noisy=True)
        iend_at = data.rfind(b"IEND")
        f.write_bytes(data[: iend_at - 4])
        info = inspect_image(f)
        assert info.type == "png"

    def test_jpeg_dimensions(self, tmp_path: Path) -> None:
        f = tmp_path / "shot.jpg"
        f.write_bytes(make_jpeg(640, 480))
        info = inspect_image(f)
        assert info.type == "jpeg"
        assert info.width == 640
        assert info.height == 480

    def test_jpeg_damaged_header(self, tmp_path: Path) -> None:
        f = tmp_path / "bad.jpg"
        f.write_bytes(bytes([0xFF, 0xD8, 0x00]) + b"\x00" * 40)
        info = inspect_image(f)
        assert any("damaged JPEG header" in p for p in info.problems)

    def test_jpeg_no_frame(self, tmp_path: Path) -> None:
        f = tmp_path / "nf.jpg"
        # valid markers but no frame marker before EOF
        f.write_bytes(bytes([0xFF, 0xD8, 0xFF, 0xE0]) + struct.pack(">H", 38) + b"\x00" * 38)
        info = inspect_image(f)
        assert any("no JPEG frame header" in p for p in info.problems)

    def test_gif_dimensions(self, tmp_path: Path) -> None:
        f = tmp_path / "anim.gif"
        f.write_bytes(b"GIF89a" + struct.pack("<HH", 320, 240) + b"\x00" * 30)
        info = inspect_image(f)
        assert info.width == 320
        assert info.height == 240

    def test_webp_vp8(self, tmp_path: Path) -> None:
        f = tmp_path / "img.webp"
        body = b"RIFF" + b"\x00" * 4 + b"WEBP" + b"VP8 " + b"\x00" * 10
        body += struct.pack("<HH", 640 | 0x0000, 480)
        f.write_bytes(body + b"\x00" * 20)
        info = inspect_image(f)
        assert info.type == "webp"
        assert info.width == 640

    def test_webp_vp8l(self, tmp_path: Path) -> None:
        f = tmp_path / "img.webp"
        bits = (100 - 1) | ((200 - 1) << 14)
        body = b"RIFF" + b"\x00" * 4 + b"WEBP" + b"VP8L" + b"\x00" * 5 + struct.pack("<I", bits)
        f.write_bytes(body + b"\x00" * 20)
        info = inspect_image(f)
        assert info.width == 100
        assert info.height == 200

    def test_webp_vp8x(self, tmp_path: Path) -> None:
        f = tmp_path / "img.webp"
        w = (300 - 1).to_bytes(3, "little")
        h = (150 - 1).to_bytes(3, "little")
        body = b"RIFF" + b"\x00" * 4 + b"WEBP" + b"VP8X" + b"\x00" * 8 + w + h
        f.write_bytes(body + b"\x00" * 20)
        info = inspect_image(f)
        assert info.width == 300
        assert info.height == 150

    def test_webp_unknown_kind(self, tmp_path: Path) -> None:
        f = tmp_path / "img.webp"
        f.write_bytes(b"RIFF" + b"\x00" * 4 + b"WEBP" + b"XXXX" + b"\x00" * 30)
        info = inspect_image(f)
        assert any("no WebP frame header" in p for p in info.problems)
