"""Tests for runtime/document_ingest.py + runtime/document_ingest_worker.py.

Unit tests never touch the real tool venv: subprocess execution is always
behind injected runners, and ``tool_python`` is pinned to an existing file
(sys.executable) by the autouse fixture so validation passes hermetically on
any machine. The real end-to-end path lives in
tests/integration/test_document_ingest_e2e.py.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import runtime.document_ingest as di
import runtime.document_ingest_worker as worker
from runtime.document_ingest import ConversionResult


@pytest.fixture(autouse=True)
def _fake_tool_venv(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory):
    """Point the tools dir at a fake venv whose interpreter files exist.

    Validation only checks ``tool_python().is_file()``; runners are fake in
    unit tests, so the fake interpreter never actually executes. Both the
    Windows and POSIX layouts are created so tests stay platform-independent.
    """
    base = tmp_path_factory.mktemp("aizee-tools")
    venv = base / "markitdown-venv"
    (venv / "Scripts").mkdir(parents=True)
    (venv / "bin").mkdir(parents=True)
    (venv / "Scripts" / "python.exe").write_bytes(b"fake-interpreter")
    (venv / "bin" / "python").write_bytes(b"fake-interpreter")
    monkeypatch.setenv("AIZEE_TOOLS_DIR", str(base))


def make_runner(
    payload: dict | None = None,
    *,
    rc: int = 0,
    err: str = "",
    raw_out: str | None = None,
    record: dict | None = None,
):
    """Build a fake subprocess runner emitting the worker's JSON protocol."""
    def _run(argv: list[str], timeout_s: float) -> tuple[int, str, str]:
        if record is not None:
            record["argv"] = argv
            record["timeout_s"] = timeout_s
        if raw_out is not None:
            return rc, raw_out, err
        out = json.dumps(payload) + "\n" if payload is not None else ""
        return rc, out, err

    return _run


def _doc(tmp_path: Path, name: str = "doc.pdf", content: bytes = b"%PDF-fake") -> Path:
    p = tmp_path / name
    p.write_bytes(content)
    return p


# ---------------------------------------------------------------------------
# ConversionResult
# ---------------------------------------------------------------------------


class TestConversionResult:
    def test_to_dict_roundtrip(self):
        r = ConversionResult(ok=True, markdown="# hi", title="t", output_chars=4)
        d = r.to_dict()
        assert d["ok"] is True
        assert d["markdown"] == "# hi"
        assert d["title"] == "t"
        assert d["needs_ocr"] is False
        assert d["warnings"] == []


# ---------------------------------------------------------------------------
# venv resolution
# ---------------------------------------------------------------------------


class TestToolResolution:
    def test_tools_root_default(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.delenv("AIZEE_TOOLS_DIR", raising=False)
        assert di.tools_root() == Path.home() / ".aizee" / "tools"

    def test_tools_root_env_override(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
        monkeypatch.setenv("AIZEE_TOOLS_DIR", str(tmp_path))
        assert di.tools_root() == tmp_path

    def test_venv_dir(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
        monkeypatch.setenv("AIZEE_TOOLS_DIR", str(tmp_path))
        assert di.venv_dir() == tmp_path / "markitdown-venv"

    def test_tool_python_windows(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
        monkeypatch.setenv("AIZEE_TOOLS_DIR", str(tmp_path))
        monkeypatch.setattr(sys, "platform", "win32")
        assert di.tool_python() == tmp_path / "markitdown-venv" / "Scripts" / "python.exe"

    def test_tool_python_posix(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
        monkeypatch.setenv("AIZEE_TOOLS_DIR", str(tmp_path))
        monkeypatch.setattr(sys, "platform", "linux")
        assert di.tool_python() == tmp_path / "markitdown-venv" / "bin" / "python"


# ---------------------------------------------------------------------------
# probe / tool_status / install_tool
# ---------------------------------------------------------------------------


class TestProbe:
    def test_venv_missing(self, monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory):
        # point at a tools dir with no venv inside it at all
        monkeypatch.setenv("AIZEE_TOOLS_DIR", str(tmp_path_factory.mktemp("empty-tools")))
        out = di.probe()
        assert out["ok"] is False
        assert out["error"] == "venv_missing"

    def test_probe_ok(self):
        out = di.probe(runner=make_runner(raw_out="ok\n"))
        assert out["ok"] is True

    def test_probe_rc_nonzero(self):
        out = di.probe(runner=make_runner(rc=1, raw_out="", err="boom"))
        assert out["ok"] is False
        assert out["error"] == "import_failed"
        assert "boom" in out["detail"]

    def test_probe_rc_zero_without_marker(self):
        out = di.probe(runner=make_runner(raw_out="nothing useful\n"))
        assert out["ok"] is False
        assert out["error"] == "import_failed"

    def test_probe_timeout(self):
        def _timeout(argv, timeout_s):
            raise subprocess.TimeoutExpired(argv, timeout_s)

        out = di.probe(runner=_timeout)
        assert out["error"] == "probe_timeout"

    def test_probe_oserror(self):
        def _raise(argv, timeout_s):
            raise OSError("no spawn")

        out = di.probe(runner=_raise)
        assert out["error"] == "probe_failed"

    def test_tool_status_shape(self):
        out = di.tool_status(runner=make_runner(raw_out="ok\n"))
        assert out["ok"] is True
        assert "venv" in out and "pin" in out


class TestInstallTool:
    def test_already_installed(self):
        out = di.install_tool(runner=make_runner(raw_out="ok\n"))
        assert out["ok"] is True
        assert out["detail"] == "already installed"

    def test_success(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
        monkeypatch.setattr(di.venv, "create", lambda *a, **k: None)
        calls = {"n": 0}

        def _run(argv, timeout_s):
            calls["n"] += 1
            # probe calls (import check) fail before install, succeed after pip
            if calls["n"] >= 2:
                return 0, "ok\n", ""
            return 1, "", "missing"

        out = di.install_tool(runner=_run)
        assert out["ok"] is True
        assert out["detail"] == "installed"

    def test_venv_create_failure(self, monkeypatch: pytest.MonkeyPatch):
        def _create(*a, **k):
            raise OSError("disk full")

        monkeypatch.setattr(di.venv, "create", _create)
        out = di.install_tool(runner=make_runner(rc=1, raw_out="", err="x"))
        assert out["error"] == "venv_create_failed"

    def test_pip_timeout(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(di.venv, "create", lambda *a, **k: None)
        calls = {"n": 0}

        def _run(argv, timeout_s):
            calls["n"] += 1
            if calls["n"] == 1:
                return 1, "", "missing"  # initial probe fails -> install proceeds
            raise subprocess.TimeoutExpired(argv, timeout_s)

        out = di.install_tool(runner=_run)
        assert out["error"] == "install_timeout"

    def test_pip_oserror(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(di.venv, "create", lambda *a, **k: None)
        calls = {"n": 0}

        def _run(argv, timeout_s):
            calls["n"] += 1
            if calls["n"] == 1:
                return 1, "", "missing"
            raise OSError("spawn fail")

        out = di.install_tool(runner=_run)
        assert out["error"] == "install_failed"

    def test_pip_rc_nonzero(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(di.venv, "create", lambda *a, **k: None)
        calls = {"n": 0}

        def _run(argv, timeout_s):
            calls["n"] += 1
            return (1, "", "missing") if calls["n"] == 1 else (1, "", "pip exploded")

        out = di.install_tool(runner=_run)
        assert out["error"] == "pip_failed"
        assert "pip exploded" in out["detail"]

    def test_verify_failed(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(di.venv, "create", lambda *a, **k: None)
        # every probe fails; pip itself "succeeds"
        seq = iter([(1, "", "missing"), (0, "installed\n", ""), (1, "", "still broken")])

        def _run(argv, timeout_s):
            return next(seq)

        out = di.install_tool(runner=_run)
        assert out["error"] == "verify_failed"


# ---------------------------------------------------------------------------
# convert_document — validation
# ---------------------------------------------------------------------------


class TestValidation:
    def test_bad_path(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
        def _raise(self, *a, **k):
            raise OSError("bad resolution")

        monkeypatch.setattr(Path, "resolve", _raise)
        r = di.convert_document("whatever", root=tmp_path)
        assert r.error == "bad_path"

    def test_file_not_found(self, tmp_path: Path):
        r = di.convert_document(tmp_path / "missing.pdf", root=tmp_path)
        assert r.error == "file_not_found"
        assert r.ok is False

    def test_unsupported_extension(self, tmp_path: Path):
        p = _doc(tmp_path, "evil.exe", b"MZ")
        r = di.convert_document(p, root=tmp_path)
        assert r.error == "unsupported_extension"
        assert ".exe" in r.detail

    def test_stat_failed(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
        p = _doc(tmp_path)
        resolved = p.resolve()  # validation stats the resolved path, not the raw one
        real_stat = Path.stat

        def flaky(self, *a, **k):
            if self == resolved:
                raise OSError("gone")
            return real_stat(self, *a, **k)

        # is_file() routes through Path.stat on Python <=3.13 (swallowing the
        # OSError into file_not_found) but bypasses it on 3.14 — pin it True so
        # the explicit-stat failure path is exercised identically everywhere.
        monkeypatch.setattr(Path, "is_file", lambda self: True)
        monkeypatch.setattr(Path, "stat", flaky)
        runner = make_runner({"ok": True, "markdown": "x", "truncated": False})
        r = di.convert_document(p, root=tmp_path, runner=runner)
        assert r.error == "stat_failed"

    def test_file_too_large(self, tmp_path: Path):
        p = _doc(tmp_path)
        r = di.convert_document(p, root=tmp_path, max_file_bytes=2)
        assert r.error == "file_too_large"
        assert r.file_bytes == len(b"%PDF-fake")

    def test_untrusted_path(self, tmp_path: Path, tmp_path_factory: pytest.TempPathFactory):
        root = tmp_path_factory.mktemp("osroot")
        state = root / "state"
        state.mkdir()
        (state / "trusted-folders.json").write_text(
            json.dumps({"enforce": True, "folders": []}), encoding="utf-8"
        )
        p = _doc(tmp_path)  # outside the enforced root and no trusted folders
        r = di.convert_document(p, root=root)
        assert r.error == "untrusted_path"

    def test_tool_missing(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tmp_path_factory: pytest.TempPathFactory):
        monkeypatch.setenv("AIZEE_TOOLS_DIR", str(tmp_path_factory.mktemp("empty-tools")))
        p = _doc(tmp_path)
        r = di.convert_document(p, root=tmp_path)
        assert r.error == "tool_missing"
        assert "deps install markitdown" in r.detail

    def test_read_failed(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
        def _raise(path):
            raise OSError("io dead")

        monkeypatch.setattr(di, "_sha256_file", _raise)
        p = _doc(tmp_path)
        r = di.convert_document(p, root=tmp_path)
        assert r.error == "read_failed"


# ---------------------------------------------------------------------------
# convert_document — worker protocol
# ---------------------------------------------------------------------------


class TestWorkerProtocol:
    def test_success(self, tmp_path: Path):
        p = _doc(tmp_path)
        runner = make_runner({"ok": True, "markdown": "# Hello", "title": "T", "truncated": False})
        r = di.convert_document(p, root=tmp_path, runner=runner)
        assert r.ok is True
        assert r.markdown == "# Hello"
        assert r.title == "T"
        assert r.output_chars == 7
        assert r.duration_ms >= 0
        assert len(r.file_sha256) == 64

    def test_success_without_title(self, tmp_path: Path):
        p = _doc(tmp_path)
        runner = make_runner({"ok": True, "markdown": "text", "truncated": False})
        r = di.convert_document(p, root=tmp_path, runner=runner)
        assert r.ok and r.title == ""

    def test_timeout(self, tmp_path: Path):
        def _timeout(argv, timeout_s):
            raise subprocess.TimeoutExpired(argv, timeout_s)

        p = _doc(tmp_path)
        r = di.convert_document(p, root=tmp_path, runner=_timeout)
        assert r.error == "timeout"
        assert "killed" in r.detail

    def test_spawn_oserror(self, tmp_path: Path):
        def _raise(argv, timeout_s):
            raise OSError("spawn dead")

        p = _doc(tmp_path)
        r = di.convert_document(p, root=tmp_path, runner=_raise)
        assert r.error == "spawn_failed"

    def test_protocol_error_empty_stdout(self, tmp_path: Path):
        p = _doc(tmp_path)
        r = di.convert_document(p, root=tmp_path, runner=make_runner(raw_out="", err="traceback"))
        assert r.error == "protocol_error"
        assert "traceback" in r.detail

    def test_protocol_error_invalid_json(self, tmp_path: Path):
        p = _doc(tmp_path)
        r = di.convert_document(p, root=tmp_path, runner=make_runner(raw_out="not json\n"))
        assert r.error == "protocol_error"

    def test_protocol_error_non_dict_json(self, tmp_path: Path):
        p = _doc(tmp_path)
        r = di.convert_document(p, root=tmp_path, runner=make_runner(raw_out="[1, 2]\n"))
        assert r.error == "protocol_error"

    def test_worker_error_payload(self, tmp_path: Path):
        p = _doc(tmp_path)
        runner = make_runner({"ok": False, "error": "conversion_failed", "detail": "ValueError: boom"}, rc=1)
        r = di.convert_document(p, root=tmp_path, runner=runner)
        assert r.error == "conversion_failed"
        assert "boom" in r.detail

    def test_worker_error_payload_defaults(self, tmp_path: Path):
        p = _doc(tmp_path)
        runner = make_runner({"ok": False}, rc=1)
        r = di.convert_document(p, root=tmp_path, runner=runner)
        assert r.error == "conversion_failed"
        assert r.detail == ""

    def test_scanned_pdf_needs_ocr(self, tmp_path: Path):
        p = _doc(tmp_path, "scan.pdf")
        runner = make_runner({"ok": True, "markdown": "   \n  ", "truncated": False})
        r = di.convert_document(p, root=tmp_path, runner=runner)
        assert r.ok is False
        assert r.error == "no_text_extracted"
        assert r.needs_ocr is True

    def test_empty_output_non_pdf(self, tmp_path: Path):
        p = _doc(tmp_path, "data.csv", b"a,b\n")
        runner = make_runner({"ok": True, "markdown": "", "truncated": False})
        r = di.convert_document(p, root=tmp_path, runner=runner)
        assert r.error == "empty_output"
        assert r.needs_ocr is False

    def test_parent_enforces_output_cap(self, tmp_path: Path):
        p = _doc(tmp_path)
        big = "x" * 1500
        runner = make_runner({"ok": True, "markdown": big, "truncated": False})
        r = di.convert_document(p, root=tmp_path, runner=runner, max_output_chars=1024)
        assert r.ok is True
        assert r.truncated is True
        assert len(r.markdown) == 1024
        assert any("truncated" in w for w in r.warnings)

    def test_worker_truncation_flag_warns(self, tmp_path: Path):
        p = _doc(tmp_path)
        runner = make_runner({"ok": True, "markdown": "abc", "truncated": True})
        r = di.convert_document(p, root=tmp_path, runner=runner)
        assert r.truncated is True
        assert r.warnings

    def test_timeout_clamped_low(self, tmp_path: Path):
        rec: dict = {}
        p = _doc(tmp_path)
        runner = make_runner({"ok": True, "markdown": "x", "truncated": False}, record=rec)
        di.convert_document(p, root=tmp_path, runner=runner, timeout_s=1.0)
        assert rec["timeout_s"] == 5.0

    def test_timeout_clamped_high(self, tmp_path: Path):
        rec: dict = {}
        p = _doc(tmp_path)
        runner = make_runner({"ok": True, "markdown": "x", "truncated": False}, record=rec)
        di.convert_document(p, root=tmp_path, runner=runner, timeout_s=99999.0)
        assert rec["timeout_s"] == 600.0

    def test_max_chars_floor_in_argv(self, tmp_path: Path):
        rec: dict = {}
        p = _doc(tmp_path)
        runner = make_runner({"ok": True, "markdown": "x", "truncated": False}, record=rec)
        di.convert_document(p, root=tmp_path, runner=runner, max_output_chars=3)
        idx = rec["argv"].index("--max-output-chars")
        assert rec["argv"][idx + 1] == "1024"

    def test_default_root_resolution(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("AIZEE_ROOT", str(tmp_path))
        p = _doc(tmp_path)
        runner = make_runner({"ok": True, "markdown": "x", "truncated": False})
        r = di.convert_document(p, runner=runner)
        assert r.ok is True


# ---------------------------------------------------------------------------
# audit behavior
# ---------------------------------------------------------------------------


class TestAudit:
    def test_audit_event_written(self, tmp_path: Path):
        p = _doc(tmp_path)
        runner = make_runner({"ok": True, "markdown": "x", "truncated": False})
        di.convert_document(p, root=tmp_path, runner=runner)
        log = tmp_path / "state" / "audit.log"
        assert log.is_file()
        entries = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
        conv = [e for e in entries if e.get("type") == "document_ingest.convert"]
        assert conv, "conversion event missing from audit log"
        assert conv[-1]["details"]["ok"] is True
        assert "sha256" in conv[-1]["details"]
        assert "markdown" not in conv[-1]["details"], "content must never enter the audit log"

    def test_audit_failure_never_blocks(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
        import runtime.audit as audit_mod

        class _Boom:
            def __init__(self, *a, **k):
                raise RuntimeError("audit dead")

        monkeypatch.setattr(audit_mod, "AuditLogger", _Boom)
        p = _doc(tmp_path)
        runner = make_runner({"ok": True, "markdown": "x", "truncated": False})
        r = di.convert_document(p, root=tmp_path, runner=runner)
        assert r.ok is True


# ---------------------------------------------------------------------------
# default runner (one real cheap subprocess)
# ---------------------------------------------------------------------------


class TestDefaultRunner:
    def test_real_subprocess_echo(self):
        rc, out, _err = di._default_runner([sys.executable, "-c", "print('hi')"], 10.0)
        assert rc == 0
        assert "hi" in out


# ---------------------------------------------------------------------------
# main() — deps.yaml probe/install entry
# ---------------------------------------------------------------------------


class TestMain:
    def test_probe_ok_prints_marker(self, monkeypatch: pytest.MonkeyPatch, capsys):
        monkeypatch.setattr(di, "probe", lambda: {"ok": True})
        rc = di.main(["probe"])
        assert rc == 0
        assert capsys.readouterr().out.strip() == "ok"

    def test_probe_failure_json(self, monkeypatch: pytest.MonkeyPatch, capsys):
        monkeypatch.setattr(di, "probe", lambda: {"ok": False, "error": "venv_missing"})
        rc = di.main(["probe"])
        assert rc == 1
        assert "venv_missing" in capsys.readouterr().out

    def test_install_routing(self, monkeypatch: pytest.MonkeyPatch, capsys):
        monkeypatch.setattr(di, "install_tool", lambda: {"ok": True, "detail": "installed"})
        rc = di.main(["install"])
        assert rc == 0
        assert "installed" in capsys.readouterr().out

    def test_status_default(self, monkeypatch: pytest.MonkeyPatch, capsys):
        monkeypatch.setattr(di, "tool_status", lambda: {"ok": True, "venv": "x"})
        rc = di.main([])
        assert rc == 0
        assert "venv" in capsys.readouterr().out

    def test_argv_none_uses_sys_argv(self, monkeypatch: pytest.MonkeyPatch, capsys):
        monkeypatch.setattr(di, "probe", lambda: {"ok": True})
        monkeypatch.setattr(sys, "argv", ["prog", "probe"])
        rc = di.main(None)
        assert rc == 0


# ---------------------------------------------------------------------------
# worker script (in-process with fakes — no markitdown needed)
# ---------------------------------------------------------------------------


class _FakeConverter:
    def __init__(self, result=None, exc: Exception | None = None):
        self._result = result
        self._exc = exc
        self.calls: list[str] = []

    def convert_local(self, path: str):
        self.calls.append(path)
        if self._exc is not None:
            raise self._exc
        return self._result


class TestWorkerConvertFile:
    def test_success(self, tmp_path: Path):
        p = _doc(tmp_path)
        conv = _FakeConverter(SimpleNamespace(markdown="# md", title="Title"))
        out = worker.convert_file(p, conv, 2000)
        assert out["ok"] is True
        assert out["markdown"] == "# md"
        assert out["title"] == "Title"
        assert out["truncated"] is False
        assert conv.calls == [str(p)]

    def test_missing_attrs_default(self, tmp_path: Path):
        p = _doc(tmp_path)
        conv = _FakeConverter(SimpleNamespace())
        out = worker.convert_file(p, conv, 2000)
        assert out["markdown"] == ""
        assert out["title"] == ""

    def test_none_markdown(self, tmp_path: Path):
        p = _doc(tmp_path)
        conv = _FakeConverter(SimpleNamespace(markdown=None, title=None))
        out = worker.convert_file(p, conv, 2000)
        assert out["markdown"] == ""
        assert out["title"] == ""

    def test_truncation(self, tmp_path: Path):
        p = _doc(tmp_path)
        conv = _FakeConverter(SimpleNamespace(markdown="x" * 100, title="t"))
        out = worker.convert_file(p, conv, 50)
        assert out["truncated"] is True
        assert len(out["markdown"]) == 50

    def test_exception_is_data(self, tmp_path: Path):
        p = _doc(tmp_path)
        conv = _FakeConverter(exc=ValueError("parse exploded"))
        out = worker.convert_file(p, conv, 2000)
        assert out["ok"] is False
        assert out["error"] == "conversion_failed"
        assert "ValueError" in out["detail"]
        assert "parse exploded" in out["detail"]


class TestWorkerMain:
    def test_file_not_found(self, capsys):
        rc = worker.main(["--file", "definitely/missing/file.pdf"])
        assert rc == 1
        payload = json.loads(capsys.readouterr().out.strip())
        assert payload["error"] == "file_not_found"

    def test_success(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys):
        p = _doc(tmp_path)
        monkeypatch.setattr(
            worker, "build_converter", lambda: _FakeConverter(SimpleNamespace(markdown="# x", title="t"))
        )
        rc = worker.main(["--file", str(p)])
        assert rc == 0
        payload = json.loads(capsys.readouterr().out.strip())
        assert payload["ok"] is True
        assert payload["markdown"] == "# x"

    def test_converter_unavailable(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys):
        p = _doc(tmp_path)

        def _raise():
            raise ImportError("no markitdown")

        monkeypatch.setattr(worker, "build_converter", _raise)
        rc = worker.main(["--file", str(p)])
        assert rc == 1
        payload = json.loads(capsys.readouterr().out.strip())
        assert payload["error"] == "converter_unavailable"
        assert "ImportError" in payload["detail"]

    def test_max_chars_floor(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys):
        p = _doc(tmp_path)
        conv = _FakeConverter(SimpleNamespace(markdown="x" * 2000, title=""))
        monkeypatch.setattr(worker, "build_converter", lambda: conv)
        worker.main(["--file", str(p), "--max-output-chars", "5"])
        payload = json.loads(capsys.readouterr().out.strip())
        # floor is 1024, so 2000 chars truncate at 1024 — never at the tiny input
        assert payload["truncated"] is True
        assert len(payload["markdown"]) == 1024


class TestWorkerBuildConverter:
    def test_constructs_hardened_instance(self, monkeypatch: pytest.MonkeyPatch):
        import types

        captured: dict = {}

        class _FakeMarkItDown:
            def __init__(self, **kwargs):
                captured.update(kwargs)

        class _FakeLimits:
            def __init__(self):
                pass

        fake_mod = types.ModuleType("markitdown")
        fake_mod.MarkItDown = _FakeMarkItDown  # type: ignore[attr-defined]
        fake_mod.ArchiveLimits = _FakeLimits  # type: ignore[attr-defined]
        fake_mod.PdfLimits = _FakeLimits  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "markitdown", fake_mod)

        conv = worker.build_converter()
        assert isinstance(conv, _FakeMarkItDown)
        assert captured["enable_plugins"] is False
        assert isinstance(captured["archive_limits"], _FakeLimits)
        assert isinstance(captured["pdf_limits"], _FakeLimits)
