# openpyxl Professional Reference — RTL, Print, Formatting

## 1. RTL at the right level

```python
ws.sheet_view.rightToLeft = True   # sheet-level: column A moves to the far RIGHT
```

- Sheet-level RTL affects display of the whole grid — correct default for Arabic worksheets.
- Cell-level: `Alignment(readingOrder=...)` — `0` = context (default), `1` = LTR, `2` = RTL. Excel restricts values to 0/1/2. Use per-cell overrides for embedded Latin content (emails, codes, URLs) inside an RTL sheet.
- Horizontal alignment does not auto-mirror in openpyxl — set `horizontal='right'` explicitly for Arabic text cells; do not assume general alignment follows reading order in exports.
- Charts, images, frozen panes are unaffected by rightToLeft — verify visually.

## 2. Number formats — including Arabic-Indic digits

Custom format structure: `positive;negative;zero;text` (up to 4 sections).

```python
cell.number_format = '#,##0.00;(#,##0.00)'      # negatives in parens — accounting style
cell.number_format = '[$-2000401]0'              # Arabic-Indic digits ٠١٢٣ (numeral shape 02, LCID 0401 Arabic-Saudi)
cell.number_format = '[$-2000C01]0'              # same digit shapes, Egypt LCID 0C01
```

The `[$-xxyyzzzz]` locale tag: `xx` = numeral shape (`01` Western, `02` Arabic-Indic/Hindi, `03` extended, `04` Devanagari), `zzzz` = LCID hex. The short form `[$-2000401]` zero-pads to `02000401`. Confirmed working in real Excel; LibreOffice honors common cases but verify.

Other essentials:

- Dates: write real `datetime` objects + `number_format='yyyy-mm-dd'` — never strings.
- Numbers as numbers — a stringified number breaks SUM() and sorting; this is a data-corruption-class bug in official reports.
- Thousands separator respects the viewer's locale at render time; the digit shape tag is what forces ٠١٢٣ explicitly.

## 3. Print setup — the fitToPage trap and friends

```python
from openpyxl.worksheet.properties import PageSetupProperties

ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)  # WITHOUT THIS fitToWidth/fitToHeight ARE IGNORED
ws.page_setup.fitToWidth = 1
ws.page_setup.fitToHeight = 0        # 0 = unlimited pages tall — width-only fitting
ws.page_setup.paperSize = 9          # A4 (integer constant, not a string)
ws.page_setup.orientation = 'landscape'
ws.print_area = 'A1:F60'
ws.print_title_rows = '1:1'          # header row repeats on every printed page
ws.print_title_cols = 'A:A'          # row-label column repeats on wide prints
ws.page_margins.left = ws.page_margins.right = 0.7   # inches
```

- **`copy_worksheet` drops page_setup entirely** — reapply everything after copying a sheet.
- `fitToHeight=0` means "as tall as needed" — omitting it defaults to 1 page tall and shrinks your report to unreadability.
- Print titles require print_area or explicit range consistency; verify in Excel's print preview when available.

## 4. Styles, merged cells, borders

```python
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

thin = Side(style='thin', color='000000')
border = Border(left=thin, right=thin, top=thin, bottom=thin)
```

- **Merged cells: style the TOP-LEFT cell** — values and most formats read from it. BUT border continuity across a merged range requires applying the border to the perimeter cells BEFORE merging (or style every underlying cell) — Excel renders gridlines per underlying cell.
- Use `NamedStyle` for institutional look consistency (header style, money style, date style) — reuse beats per-cell repetition and keeps files smaller.
- `wrap_text=True` + explicit `row_dimensions[n].height` for long Arabic text — auto-height does not always compute for merged/RTL cells when files are machine-generated.
- Column widths: `ws.column_dimensions['B'].width = 22` — Arabic glyphs often need wider columns than Latin equivalents; never leave data columns at default width in an official deliverable.

## 5. Structure & navigation

```python
ws.freeze_panes = 'A2'               # header row visible while scrolling
ws.auto_filter.ref = 'A1:F60'
```

## 6. Conditional formatting & validation

```python
from openpyxl.formatting.rule import ColorScaleRule, CellIsRule, FormulaRule

ws.conditional_formatting.add('D2:D100',
    CellIsRule(operator='lessThan', formula=['0'], fill=red_fill))
```

- FormulaRule formulas are written as if relative to the TOP-LEFT cell of the range — the classic off-by-one bug is anchoring with `$` incorrectly.
- Data validation survives round-trips but re-verify after editing existing files — openpyxl is lossy for some exotic validations.

## 7. Formulas and the data_only trap

- openpyxl **stores** formulas; it never **evaluates** them. `"=SUM(A1:A10)"` is text until Excel opens the file.
- `data_only=True` returns CACHED values — `None` for files never opened in Excel (including every file openpyxl itself wrote). Detect the None-vs-formula case and report it; never silently emit blanks into downstream pipelines.
- For machine-read output files, prefer writing computed values alongside (or instead of) formulas, and state which in delivery notes.

## 8. Performance & integrity

- >50k rows: `write_only=True` workbooks or reconsider format (csv) — memory grows fast with styled cells.
- `keep_vba=True` only for `.xlsm`; charts/images survive round-trips but ALWAYS spot-verify after editing a workbook you didn't create.
- Validate: reopen, assert sheet names, spot-check a formula cell (`str(cell.value).startswith('=')`), verify row counts, and — for print-critical deliverables — convert or open once in real Excel/LibreOffice to confirm print layout.
