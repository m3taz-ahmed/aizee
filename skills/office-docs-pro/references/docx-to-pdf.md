# DOCX → PDF Conversion — Reliable Recipes & Decision Matrix

## 1. Decision matrix

| Criterion | Word COM / docx2pdf | LibreOffice headless |
|---|---|---|
| Fidelity | Pixel-faithful — the SAME layout engine that renders in Word. Correct Arabic complex-script shaping, kashida, pagination | Approximate — different layout/spacing engine. Documented gaps: AutoShapes, revision marks, OLE objects, form fields, indexes, some tables/frames/multi-column, WordArt |
| Arabic RTL | Correct — use this when the document is Arabic/official | Usually acceptable for simple docs, but complex-script spacing/justification differences can shift line breaks and page counts |
| Platform | Windows/macOS only, requires installed Microsoft Office + interactive session | Cross-platform, no Office needed |
| Server/unattended | **NOT supported by Microsoft** (KB 257757: non-interactive automation of Office is unsupported — expect hangs on dialogs, profile issues) | Designed for it — `soffice` headless is the standard server path |
| Speed/concurrency | Slow, single-instance-ish, dialog-prone | Fast; parallelizable with isolated user profiles |
| License cost | Requires Office licenses | Free |

Rule of thumb: **Arabic official documents where pagination/fidelity matter → Word COM on a Windows workstation/batch VM. High-volume server pipelines where ±1 line of spacing is acceptable → LibreOffice.** When in doubt, convert one representative document both ways and diff page counts/rendering.

## 2. Word COM from Python — correct cleanup discipline

Microsoft KB guidance: one object per variable, release in reverse order, or WINWORD.EXE lingers forever and eventually locks files/blocks future conversions.

```python
import pythoncom, win32com.client as win32
import gc

def docx_to_pdf_com(src, dst):
    pythoncom.CoInitialize()
    word = None
    doc = None
    try:
        word = win32.DispatchEx('Word.Application')   # DispatchEx = isolated instance
        word.Visible = False
        word.DisplayAlerts = 0                        # wdAlertsNone — no dialog can hang the batch
        # Open params: ReadOnly + no repair dialogs. OpenAndRepair available if needed.
        doc = word.Documents.Open(str(src), ReadOnly=True, Visible=False)
        # ExportAsFixedFormat: ExportFormat 17 = wdExportFormatPDF
        doc.ExportAsFixedFormat(
            OutputFileName=str(dst),
            ExportFormat=17,
            OpenAfterExport=False,
            OptimizeFor=0,          # wdExportOptimizeForPrint — better fidelity than screen
            Range=0,                # wdExportAllDocument
            Item=0, IncludeDocProps=True,
            CreateBookmarks=0,      # 1 = headings become PDF bookmarks — desirable for reports
        )
        doc.Close(False)            # False = don't save changes
        doc = None
        word.Quit()
        word = None
    finally:
        if doc is not None:
            try: doc.Close(False)
            except Exception: pass
        if word is not None:
            try: word.Quit()
            except Exception: pass
        gc.collect()                # force-release COM objects — the documented fix for lingering WINWORD.EXE
        pythoncom.CoUninitialize()
```

Cleanup rules (Microsoft KB — violate them and processes leak):

- **One object per variable** — never chain `word.Documents.Open(...)` without holding `Documents`/document refs you can release.
- Call `Close`/`Quit` explicitly, then `gc.collect()` (and in .NET: `Marshal.ReleaseComObject` in a loop until 0 + `GC.WaitForPendingFinalizers()`).
- `DisplayAlerts = 0` BEFORE opening — a modal prompt in invisible Word hangs forever.
- Batch loop: reuse ONE Word instance across documents (create/quit per-file is 10x slower), but quit-and-recreate after N files or any exception — COM state degrades.
- After batch completion, verify no `WINWORD.EXE` remains owned by your user (it may legitimately exist if the user has Word open — check start time/ownership, don't blind-kill).

Common COM failure signatures: `RPC server unavailable` (Word crashed mid-batch — recreate instance), conversion stalls (a dialog got through — missing DisplayAlerts), PDF missing pages/fonts (font missing on conversion machine — embed fonts in the docx, see python-docx-recipes.md §7).

## 3. docx2pdf — the thin convenient wrapper

```python
from docx2pdf import convert
convert('in.docx', 'out.pdf')     # or convert('folder/') batch mode
```

- Windows: drives Word COM (same engine as §2 — same fidelity, same requirements). macOS: uses AppleScript/JXA. **Linux: raises NotImplementedError** — no fallback.
- Fine for workstation batch jobs; you inherit all COM constraints. For long production pipelines, the explicit COM recipe above gives you the control you need (instance reuse, alert suppression, cleanup).

## 4. LibreOffice headless — the server path

```powershell
# PowerShell: single-quote the filter spec; use the call operator
& "C:\Program Files\LibreOffice\program\soffice.exe" --headless --convert-to 'pdf:writer_pdf_Export' --outdir out in.docx
```

- `--convert-to` implies headless; adding `--headless` explicitly is harmless documentation.
- **Concurrency/isolation**: LibreOffice is effectively single-instance per user profile — parallel conversions or a user with LO open will collide. Give each worker its own profile:

```
soffice -env:UserInstallation=file:///tmp/lo-worker-3 --headless --convert-to pdf ...
```

- Wait for process exit AND output file stability; a zero-byte PDF means the conversion failed (disc instance collision or crash) — detect and retry with a fresh profile.
- Fidelity gaps (officially documented): AutoShapes, revision marks, OLE, form fields, indexes, some table/frame/multi-column layouts, WordArt — plus a different text-spacing model. For simple Arabic letters it often does fine; for kashida-justified dense official text expect line-break drift and occasionally different page counts.
- Font availability on the server decides everything — install the document's fonts on the conversion host (or embed them in the docx). Missing Arabic fonts = tofu or substitution, and text extraction can't tell you — verify visually.

## 5. Verification of converted PDFs

Never trust exit code alone:

1. Output exists, non-zero size, opens with pypdf (`len(reader.pages)` plausible vs expectations).
2. Render page 1 (PyMuPDF `page.get_pixmap`) to PNG and inspect — Arabic shaping, kashida justification, table alignment, header/footer presence. Text extraction alone CANNOT confirm correct Arabic visual shaping (shaping is glyph-level).
3. For batch conversions: compare page count distribution against a Word-COM reference conversion on a sample — systematic ±1 page differences reveal a layout-engine mismatch before clients do.
4. Spot-check the LAST page too — footer/pagination fields are the first casualty of engine differences.

## 6. What not to do

- Never automate Word on a web server/service account in production and call it supported — KB 257757 means you own the risk; if you must, isolate it in a batch VM with watchdog restarts.
- Never convert with the source file open elsewhere — Word locks yield partial opens.
- Never pipe ten parallel conversions through one LibreOffice profile.
- Never report "converted successfully" for a PDF you haven't reopened.
