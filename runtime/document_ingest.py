#!/usr/bin/env python3
"""Governed document-to-Markdown ingestion via an isolated MarkItDown venv.

Turns the ``microsoft/markitdown`` capability into an enforceable aiZee
primitive — the document counterpart of :mod:`runtime.tunnel_manager`:

  * **Process isolation** — conversion never runs in-process. It executes in
    a dedicated tool venv (``~/.aizee/tools/markitdown-venv``) so parser
    exploits, hangs, and the heavy dependency tree (magika/onnxruntime/
    pandas/Pillow) stay out of the aiZee/MCP host process, and core installs
    keep their lean footprint.
  * **Narrow API** — only ``convert_local`` reaches the library, per upstream
    security guidance. No URI fetching, no ``convert()`` permissive entry,
    no plugins (entry-point plugins are arbitrary code execution).
  * **Bounded everything** — extension allowlist, input size cap, subprocess
    timeout (guaranteed kill), worker-side + parent-side output caps, and
    upstream archive/PDF resource limits (zip-bomb/PDF budgets).
  * **Honest failure** — a scanned/image-only PDF yields ``needs_ocr`` with
    a clear error instead of silent empty output (mirrors ``skills/pdf.md``).
  * **Audited** — every conversion appends a hash-chained audit event with
    the input sha256, size, outcome, and duration. Document *content* is
    never written to the audit log.

Install the tool venv with ``aizee deps install markitdown`` (or
``python -m runtime.document_ingest install``); check with
``aizee deps check`` / ``... probe``.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import venv
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import config
from runtime.trusted_folders import TrustedFolders

# Formats that convert meaningfully offline. Images without an LLM captioner
# yield only EXIF noise and audio transcription needs a cloud service, so
# both stay out of the allowlist — tight surface, no confusing empty output.
SUPPORTED_EXTENSIONS = frozenset(
    {
        ".pdf",
        ".docx",
        ".pptx",
        ".xlsx",
        ".xls",
        ".epub",
        ".html",
        ".htm",
        ".csv",
        ".json",
        ".xml",
        ".msg",
        ".zip",
    }
)

PIN_SPEC = "markitdown[pdf,docx,pptx,xlsx]>=0.1.10,<0.2"
VENV_NAME = "markitdown-venv"

DEFAULT_TIMEOUT_S = 120.0
MAX_TIMEOUT_S = 600.0
# Input cap rides at the upstream PDF input budget — there is no document
# conversion use-case above it that should not be chunked instead.
DEFAULT_MAX_FILE_BYTES = 128 * 1024 * 1024
# Output cap matches the upstream PDF total-chars budget; the worker
# truncates at this size and the parent re-enforces it (defense in depth).
DEFAULT_MAX_OUTPUT_CHARS = 2_000_000
_PROBE_TIMEOUT_S = 30.0
_INSTALL_TIMEOUT_S = 1800.0
_STDERR_TAIL = 500

_WORKER_NAME = "document_ingest_worker.py"

# (argv, timeout_s) -> (rc, stdout, stderr); may raise TimeoutExpired.
Runner = Callable[[list[str], float], tuple[int, str, str]]


@dataclass
class ConversionResult:
    """Outcome of one governed conversion."""

    ok: bool
    markdown: str = ""
    title: str = ""
    error: str = ""
    detail: str = ""
    needs_ocr: bool = False
    truncated: bool = False
    warnings: list[str] = field(default_factory=list)
    file_sha256: str = ""
    file_bytes: int = 0
    output_chars: int = 0
    duration_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "markdown": self.markdown,
            "title": self.title,
            "error": self.error,
            "detail": self.detail,
            "needs_ocr": self.needs_ocr,
            "truncated": self.truncated,
            "warnings": list(self.warnings),
            "file_sha256": self.file_sha256,
            "file_bytes": self.file_bytes,
            "output_chars": self.output_chars,
            "duration_ms": self.duration_ms,
        }


# ---------------------------------------------------------------------------
# Tool venv resolution / lifecycle
# ---------------------------------------------------------------------------


def tools_root() -> Path:
    """Machine-level tools dir: ``AIZEE_TOOLS_DIR`` override, else ``~/.aizee/tools``."""
    env = os.environ.get("AIZEE_TOOLS_DIR", "").strip()
    if env:
        return Path(env).expanduser()
    return Path.home() / ".aizee" / "tools"


def venv_dir() -> Path:
    return tools_root() / VENV_NAME


def tool_python() -> Path:
    """The venv interpreter, per-OS layout."""
    base = venv_dir()
    if sys.platform == "win32":
        return base / "Scripts" / "python.exe"
    return base / "bin" / "python"


def _default_runner(argv: list[str], timeout_s: float) -> tuple[int, str, str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        argv,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
        check=False,
        stdin=subprocess.DEVNULL,
        env=env,
    )
    return proc.returncode, proc.stdout, proc.stderr


def probe(runner: Runner | None = None) -> dict[str, Any]:
    """Verify the tool venv exists and markitdown imports inside it."""
    run = runner or _default_runner
    py = tool_python()
    if not py.is_file():
        return {
            "ok": False,
            "error": "venv_missing",
            "detail": f"{py} not found — install with: aizee deps install markitdown",
        }
    try:
        rc, out, err = run([str(py), "-c", "import markitdown; print('ok')"], _PROBE_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "probe_timeout", "detail": "venv probe timed out"}
    except OSError as exc:
        return {"ok": False, "error": "probe_failed", "detail": str(exc)}
    if rc == 0 and "ok" in out:
        return {"ok": True, "python": str(py)}
    return {
        "ok": False,
        "error": "import_failed",
        "detail": (err or out)[-_STDERR_TAIL:],
    }


def tool_status(runner: Runner | None = None) -> dict[str, Any]:
    """Status report for CLI/doctor: venv presence plus probe outcome."""
    status = probe(runner=runner)
    status["venv"] = str(venv_dir())
    status["pin"] = PIN_SPEC
    return status


def install_tool(runner: Runner | None = None) -> dict[str, Any]:
    """Create the isolated venv and install the pinned MarkItDown extra set.

    Idempotent: an existing healthy venv is a no-op; a broken one is
    recreated in place (the venv holds no user data — it IS the tool).
    """
    run = runner or _default_runner
    if probe(runner=run).get("ok"):
        return {"ok": True, "detail": "already installed", "venv": str(venv_dir())}

    target = venv_dir()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        venv.create(target, with_pip=True, clear=target.exists())
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": "venv_create_failed", "detail": str(exc)}

    try:
        rc, out, err = run(
            [str(tool_python()), "-m", "pip", "install", "--disable-pip-version-check", PIN_SPEC],
            _INSTALL_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "install_timeout", "detail": "pip install timed out"}
    except OSError as exc:
        return {"ok": False, "error": "install_failed", "detail": str(exc)}
    if rc != 0:
        return {"ok": False, "error": "pip_failed", "detail": (err or out)[-_STDERR_TAIL:]}

    final = probe(runner=run)
    if not final.get("ok"):
        return {"ok": False, "error": "verify_failed", "detail": str(final.get("detail", ""))}
    return {"ok": True, "detail": "installed", "venv": str(target)}


# ---------------------------------------------------------------------------
# Conversion pipeline
# ---------------------------------------------------------------------------


def _audit(root: Path, kind: str, payload: dict[str, Any]) -> None:
    """Fail-open audit append — conversion must never break on audit I/O.

    The AuditLogger itself counts dropped writes (never silent); this guard
    matches runtime.tunnel_manager's pattern exactly.
    """
    try:
        from runtime.audit import AuditLogger

        AuditLogger(root).log(kind, payload)
    except Exception:
        pass


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _worker_path() -> Path:
    return Path(__file__).resolve().with_name(_WORKER_NAME)


def _is_trusted(root: Path, path: Path) -> bool:
    """Honor the trusted-folder registry (permissive unless enforce is on)."""
    registry = TrustedFolders(root / "state" / "trusted-folders.json", os_root=root)
    return registry.is_trusted(path)


@dataclass
class _Validated:
    """Pre-flight validation outcome: either an error result or the facts."""

    error: str = ""
    detail: str = ""
    path: Path | None = None
    ext: str = ""
    size: int = 0
    sha256: str = ""


def _validate_target(path: str | Path, root: Path, max_file_bytes: int) -> _Validated:
    """Resolve, existence, allowlist, size, trust, hash — before any spawn."""
    try:
        target = Path(path).expanduser().resolve()
    except OSError as exc:
        return _Validated(error="bad_path", detail=str(exc))
    if not target.is_file():
        return _Validated(error="file_not_found", detail=str(target))
    ext = target.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        return _Validated(
            error="unsupported_extension",
            detail=f"{ext or '(none)'} not in {sorted(SUPPORTED_EXTENSIONS)}",
        )
    try:
        size = target.stat().st_size
    except OSError as exc:
        return _Validated(error="stat_failed", detail=str(exc))
    if size > max_file_bytes:
        return _Validated(error="file_too_large", detail=f"{size} bytes > cap {max_file_bytes}", size=size)
    if not _is_trusted(root, target):
        return _Validated(
            error="untrusted_path",
            detail="path outside trusted folders (aizee trust add <folder> to allow)",
            size=size,
        )
    if not tool_python().is_file():
        return _Validated(
            error="tool_missing",
            detail="markitdown venv not installed — run: aizee deps install markitdown",
            size=size,
        )
    try:
        file_hash = _sha256_file(target)
    except OSError as exc:
        return _Validated(error="read_failed", detail=str(exc), size=size)
    return _Validated(path=target, ext=ext, size=size, sha256=file_hash)


def _run_worker(
    target: Path,
    max_output_chars: int,
    timeout_s: float,
    run: Runner,
) -> tuple[dict[str, Any], str, str]:
    """Spawn the isolated worker and parse its single-line JSON protocol.

    Returns (payload, error, detail) — payload is non-empty on protocol
    success; otherwise error/detail classify the process-level failure.
    """
    argv = [
        str(tool_python()),
        str(_worker_path()),
        "--file",
        str(target),
        "--max-output-chars",
        str(max_output_chars),
    ]
    try:
        rc, out, err = run(argv, timeout_s)
    except subprocess.TimeoutExpired:
        return {}, "timeout", f"conversion exceeded {timeout_s:.0f}s — process killed"
    except OSError as exc:
        return {}, "spawn_failed", str(exc)

    line = out.strip().splitlines()[0] if out.strip() else ""
    payload: Any = {}
    if line:
        try:
            payload = json.loads(line)
        except ValueError:
            payload = {}
    if not isinstance(payload, dict) or not payload:
        return {}, "protocol_error", f"worker emitted no JSON (rc={rc}): {(err or out)[-_STDERR_TAIL:]}"
    return payload, "", ""


def convert_document(
    path: str | Path,
    root: Path | None = None,
    *,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    runner: Runner | None = None,
) -> ConversionResult:
    """Convert a local document to Markdown under full governance.

    ``root`` anchors trust + audit state (defaults to the discovered OS
    root). Never raises for conversion problems — every failure is a
    structured result; callers branch on ``ok``/``error``.
    """
    root = root or config.discover_root()
    run = runner or _default_runner
    started = time.monotonic()

    def _finish(result: ConversionResult) -> ConversionResult:
        result.duration_ms = int((time.monotonic() - started) * 1000)
        _audit(
            root,
            "document_ingest.convert",
            {
                "ok": result.ok,
                "error": result.error,
                "sha256": result.file_sha256,
                "file_bytes": result.file_bytes,
                "output_chars": result.output_chars,
                "needs_ocr": result.needs_ocr,
                "truncated": result.truncated,
                "duration_ms": result.duration_ms,
            },
        )
        return result

    validated = _validate_target(path, root, max_file_bytes)
    if validated.error:
        return _finish(
            ConversionResult(ok=False, error=validated.error, detail=validated.detail, file_bytes=validated.size)
        )

    timeout_s = max(5.0, min(float(timeout_s), MAX_TIMEOUT_S))
    max_output_chars = max(1024, int(max_output_chars))
    # cast: _validate_target only returns errorless results with path set —
    # the invariant is structural, so there is nothing to check at runtime.
    target = cast(Path, validated.path)
    payload, error, detail = _run_worker(target, max_output_chars, timeout_s, run)
    sha = validated.sha256
    size = validated.size
    if error:
        return _finish(
            ConversionResult(ok=False, error=error, detail=detail, file_sha256=sha, file_bytes=size)
        )

    if not payload.get("ok"):
        return _finish(
            ConversionResult(
                ok=False,
                error=str(payload.get("error", "conversion_failed")),
                detail=str(payload.get("detail", "")),
                file_sha256=sha,
                file_bytes=size,
            )
        )

    markdown = str(payload.get("markdown", ""))
    truncated = bool(payload.get("truncated"))
    if len(markdown) > max_output_chars:
        # Defense in depth: the worker truncates, but the parent is the
        # enforcement boundary — never trust the child with memory safety.
        markdown = markdown[:max_output_chars]
        truncated = True

    if not markdown.strip():
        if validated.ext == ".pdf":
            return _finish(
                ConversionResult(
                    ok=False,
                    error="no_text_extracted",
                    detail="scanned or image-only PDF — no text layer. OCR is opt-in and not installed",
                    needs_ocr=True,
                    file_sha256=sha,
                    file_bytes=size,
                )
            )
        return _finish(
            ConversionResult(
                ok=False,
                error="empty_output",
                detail="conversion produced no text",
                file_sha256=sha,
                file_bytes=size,
            )
        )

    warnings: list[str] = []
    if truncated:
        warnings.append(f"output truncated at {max_output_chars} chars")
    return _finish(
        ConversionResult(
            ok=True,
            markdown=markdown,
            title=str(payload.get("title", "") or ""),
            truncated=truncated,
            warnings=warnings,
            output_chars=len(markdown),
            file_sha256=sha,
            file_bytes=size,
        )
    )


# ---------------------------------------------------------------------------
# CLI probe/install entry (deps.yaml integration)
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    """``python -m runtime.document_ingest probe|install|status``."""
    args = argv if argv is not None else sys.argv[1:]
    action = args[0] if args else "status"
    if action == "install":
        result = install_tool()
    elif action == "probe":
        result = probe()
    else:
        result = tool_status()
    if action == "probe":
        # probe output doubles as the deps.yaml capability check: the bare
        # word "ok" on stdout means genuinely usable, anything else is not —
        # and the exit code carries the same verdict.
        print("ok" if result.get("ok") else json.dumps(result))
    else:
        print(json.dumps(result, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
