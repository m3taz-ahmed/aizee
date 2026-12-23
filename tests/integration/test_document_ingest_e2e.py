"""End-to-end document ingestion through the REAL isolated markitdown venv.

Skipped hermetically when the tool venv is not installed on this machine
(``aizee deps install markitdown``) — unit tests in
tests/runtime/test_document_ingest.py carry the coverage floor; these tests
prove the actual subprocess wiring against the real dependency tree.

Fixtures are generated with stdlib only (no python-docx/reportlab needed):
a hand-rolled minimal text PDF, a scanned-like PDF with an empty content
stream, and a minimal OOXML docx zip.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

import runtime.document_ingest as di

pytestmark = [pytest.mark.integration, pytest.mark.slow]


def _make_pdf(path: Path, text: str) -> None:
    content = f"BT /F1 24 Tf 100 700 Td ({text}) Tj ET".encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length " + str(len(content)).encode() + b">>\nstream\n" + content + b"\nendstream",
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    _write_pdf(path, objects)


def _make_scanned_pdf(path: Path) -> None:
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length 0>>\nstream\n\nendstream",
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    _write_pdf(path, objects)


def _write_pdf(path: Path, objects: list[bytes]) -> None:
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref_pos = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode())
    out.write(b"0000000000 65535 f \n")
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{xref_pos}\n%%EOF".encode())
    path.write_bytes(out.getvalue())


def _make_docx(path: Path, text: str) -> None:
    ct = (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        b'<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        b'<Default Extension="xml" ContentType="application/xml"/>'
        b'<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        b"</Types>"
    )
    rels = (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        b'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        b"</Relationships>"
    )
    doc = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        f'<w:p><w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'
        "</w:body></w:document>"
    ).encode()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)


@pytest.fixture(scope="module")
def venv_ready() -> bool:
    status = di.probe()
    if not status.get("ok"):
        pytest.skip(f"markitdown tool venv not usable: {status.get('error')} — aizee deps install markitdown")
    return True


class TestRealConversion:
    def test_csv_roundtrip(self, tmp_path: Path, venv_ready: bool):
        p = tmp_path / "data.csv"
        p.write_text("name,role\nmoataz,admin\n", encoding="utf-8")
        r = di.convert_document(p, root=tmp_path)
        assert r.ok, f"conversion failed: {r.error} — {r.detail}"
        assert "| name | role |" in r.markdown
        assert "moataz" in r.markdown

    def test_pdf_text_extracted(self, tmp_path: Path, venv_ready: bool):
        p = tmp_path / "doc.pdf"
        _make_pdf(p, "Hello PDF World")
        r = di.convert_document(p, root=tmp_path)
        assert r.ok, f"conversion failed: {r.error} — {r.detail}"
        assert "Hello PDF World" in r.markdown

    def test_docx_text_extracted(self, tmp_path: Path, venv_ready: bool):
        p = tmp_path / "doc.docx"
        _make_docx(p, "Hello DOCX World")
        r = di.convert_document(p, root=tmp_path)
        assert r.ok, f"conversion failed: {r.error} — {r.detail}"
        assert "Hello DOCX World" in r.markdown

    def test_scanned_pdf_needs_ocr_never_silent(self, tmp_path: Path, venv_ready: bool):
        p = tmp_path / "scanned.pdf"
        _make_scanned_pdf(p)
        r = di.convert_document(p, root=tmp_path)
        assert r.ok is False
        assert r.error == "no_text_extracted"
        assert r.needs_ocr is True

    def test_zip_bomb_guard_holds(self, tmp_path: Path, venv_ready: bool):
        # archive limits trip inside the worker; the failure surfaces as a
        # structured error result — never a hang, never an exception.
        target = tmp_path / "bomb.zip"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("big.txt", "A" * 40_000_000)  # compresses tiny, expands past the member cap
        r = di.convert_document(target, root=tmp_path)
        assert r.ok is False
        assert r.error in {"conversion_failed", "empty_output", "protocol_error"}
