# Study — microsoft/markitdown (document → Markdown ingestion)

**Date:** 2026-12-23
**Scope:** user-submitted repo `microsoft/markitdown`; determine current aiZee usage, fitness, and adoption shape for document ingestion
**Studied version:** v0.1.10 (released 2026-12-03); main at `3ad018d` (2026-12-14); clone purged after study
**Personas:** ARCH primary; DATA lens
**Outcome:** ADOPTED as governed, isolated tool — `runtime/document_ingest.py` + `runtime/document_ingest_worker.py`, deps-registered (`aizee deps install markitdown`)

---

## Executive verdict

markitdown was **not used anywhere** in aiZee before this study: zero references in source or mirror, not pip-installed, not in `deps.yaml`, not in `tech-stack/useful-repos.md`. The gap it fills is real: `memory/ingest.py` ingests only `*.md`, and `workflows/30-skill-generation.md` assumed document extraction that had no working implementation (its `runtime/text_sanitize.py` reference is documented drift — see `docs/studies/workflow-library-audit-2026-12-05.md`).

markitdown is a strong fit **as an optional, isolated ingestion provider** — never a core dependency (measured ~232 MB venv footprint from magika/onnxruntime/pandas/Pillow), never the raw upstream MCP server (accepts `file/http/data` URIs, no authentication), and never in-process (parser exploit/hang blast radius).

## What the library is

- MIT, Python 3.10–3.14, v0.1.10; ~204k stars. Breadth-first document→Markdown for LLM pipelines (explicitly not high-fidelity human-consumption conversion).
- `MarkItDown(enable_plugins=False, archive_limits=ArchiveLimits(), pdf_limits=PdfLimits())` + `convert_local()` is the narrow secure API — upstream's own security guidance says call the narrowest conversion method.
- Real resource governance: `ArchiveLimits` (32 MB member / 128 MB total / 10k entries / depth 16 / ratio 100), `PdfLimits` (128 MB input / 2M total chars), defusedxml throughout.
- Plugins are entry-point arbitrary code — disabled by default and kept disabled.
- Empirically verified on Windows/Python 3.14: DOCX/PPTX/XLSX/EPUB/HTML/CSV convert well; PDF output is linear LLM-oriented text; **scanned PDFs return empty text silently** upstream.

## Competitor snapshot

| Tool | Best for | Friction for aiZee |
|------|----------|--------------------|
| **markitdown** | lightweight broad-format LLM ingestion, MIT | scanned-PDF silence; medium dep footprint |
| docling | deep PDF layout/tables/OCR, local models, MIT | torch-heavy; evaluate when PDF-heavy ingestion becomes canonical |
| unstructured | RAG ETL element partitioning, Apache-2.0 | heavier platform complexity |
| pymupdf4llm | strong PDF-only markdown | AGPL-3.0 + non-open layout add-on — license friction with aiZee MIT |
| textract | simple legacy text extraction | low maintenance, weak structure |

## Adoption architecture (as implemented)

```
caller (CLI/MCP/workflow)
  → runtime/document_ingest.py     validation: ext allowlist, size cap (128 MB),
                                   trust registry (when enforced), sha256, audit
    → subprocess: tool-venv python  timeout kill guaranteed, stdin closed
      → runtime/document_ingest_worker.py   MarkItDown(enable_plugins=False,
                                          ArchiveLimits(), PdfLimits())
          convert_local() only — no URIs, no plugins, no cloud
    ← one-line ascii-safe JSON protocol   output capped worker-side AND parent-side
```

- Tool venv at `~/.aizee/tools/markitdown-venv` (`AIZEE_TOOLS_DIR` override), pinned `markitdown[pdf,docx,pptx,xlsx]>=0.1.10,<0.2`. Installed via `aizee deps install markitdown`; `deps.py` `check_cmd` gained placeholder expansion for machine-level probes.
- Empty-text PDFs fail closed as `needs_ocr` (mirrors `skills/pdf.md` doctrine) — the key correctness fix over upstream behavior.
- Audit: hash-chained `document_ingest.convert` events carry sha256/size/outcome/duration — never content.
- Surfaces: `aizee docs convert <file> [--out] [--json]`, MCP tools `convert_document` / `document_converter_status` (MCP default cap 100k chars to protect agent context).
- OCR stays opt-out: upstream `markitdown-ocr` sends pages to a cloud LLM — requires explicit future budget/consent design or a local OCR alternative.

## Test evidence

- 63 unit tests + MCP/deps tests, **100% branch coverage** on `document_ingest.py`, `document_ingest_worker.py`, `document_tools.py`.
- 5 end-to-end integration tests against the real venv: CSV/PDF/DOCX roundtrip, scanned-PDF `needs_ocr`, and a 40 MB zip-bomb member stopped by `ArchiveLimitExceeded` inside the worker — surfaced as structured error, no hang.
- Real-file smoke matrix: PDF/DOCX/PPTX/XLSX/HTML/CSV all convert; audit chain verified.

## Rejected alternatives

- **In-process optional extra** — simpler but loads onnxruntime/magika into the MCP host, no enforceable timeout, parser crashes hit the control plane.
- **Raw `markitdown-mcp`** — URI-fetching unauthenticated server; contradicts SEC-01/SEC-13.
- **`[all]` extras** — pulls audio/cloud-caption dependencies aiZee does not need offline.

## Follow-ups (not done)

- Benchmark vs docling on a fixed corpus before any PDF-heavy canonical ingestion (memory ingest of PDFs, large book→skill runs).
- Optional OCR path: local Tesseract/plugin or budget-gated vision — explicit user consent design required.
- `memory/ingest.py` document support: convert-then-ingest pipeline is now possible but deliberately out of scope here.
