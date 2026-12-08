# OOXML Element Ordering — Exact Sequences (ECMA-376 / MS-OI29500)

Primary source: ECMA-376 5th edition schemas (`wml.xsd`, transitional) + Microsoft implementer notes MS-OI29500/MS-OE376. Word's real parser is stricter than the XSD in some places and more permissive in others — both documented here.

## 1. The core fact

WordprocessingML property containers are **ordered sequences**. Inserting a valid child at a valid-but-wrong position produces a file that:

- **Microsoft Word**: refuses — "unreadable content" repair dialog, or silent property loss.
- **LibreOffice / Google Docs / OnlyOffice**: often opens it fine, silently normalizing — which is why bugs reach production undetected.

python-docx's generated classes carry `_tag_seq` tuples and insert children at the correct position automatically — **only when you use its API surface**. `element.append(child)` bypasses that entirely.

## 2. `w:pPr` — paragraph properties (`CT_PPr`)

`CT_PPr` = `CT_PPrBase` sequence, then extensions. Exact order (transitional):

```
pStyle, keepNext, keepLines, pageBreakBefore, framePr, widowControl,
numPr, suppressLineNumbers, pBdr, shd, tabs, suppressAutoHyphens,
kinsoku, wordWrap, overflowPunct, topLinePunct, autoSpaceDE, autoSpaceDN,
bidi, adjustRightInd, snapToGrid, spacing, ind, contextualSpacing,
mirrorIndents, suppressOverlap, jc, textDirection, textAlignment,
textboxTightWrap, outlineLvl, divId, cnfStyle,
--- CT_PPr extension, AFTER all base props ---
rPr  (paragraph-mark run properties),
sectPr, pPrChange
```

Practical consequences:

- `w:bidi` comes BEFORE `w:spacing`, `w:ind`, `w:jc`. `w:spacing` before `w:ind` before `w:jc`.
- `w:pStyle` is always first; `w:numPr` comes before `w:spacing`.
- The paragraph-mark `w:rPr` is near the END — after `w:jc`. **The classic corruption: appending `w:jc` (or `w:bidi`, `w:ind`) to a `w:pPr` that already has its trailing `w:rPr` → out-of-order → Word repair.** Insert before the `w:rPr`, or use python-docx properties.
- `w:sectPr` (section break inside the last paragraph of a section) sits after the paragraph-mark `w:rPr`.

## 3. `w:rPr` — run properties (`CT_RPr` / `EG_RPrBase`)

Canonical order:

```
rStyle, rFonts, b, bCs, i, iCs, caps, smallCaps, strike, dstrike,
outline, shadow, emboss, imprint, noProof, snapToGrid, vanish,
webHidden, color, spacing, w, kern, position, sz, szCs, highlight,
u, effect, bdr, shd, fitText, vertAlign, rtl, cs, em, lang,
eastAsianLayout, specVanish, oMath,
--- then ---
rPrChange
```

Key positions to memorize:

- `w:rFonts` is 2nd, right after `w:rStyle`.
- `w:b` BEFORE `w:bCs` BEFORE `w:i` BEFORE `w:iCs`. Microsoft's own documentation example notes `b` must precede `i` or the document is schema-invalid (the XSD formally uses `xsd:choice` with maxOccurs, but Word treats it as an ordered sequence — generate in this order, always).
- `w:sz` BEFORE `w:szCs`.
- `w:rtl` and `w:cs` are LATE in the sequence — after `w:vertAlign`, before `w:lang`. Appending them is *usually* safe only because little follows them; inserting `w:color` or `w:sz` after them is NOT.
- `w:lang` is near the end.

## 4. Tables

`CT_TblPrBase` (in `w:tblPr`):

```
tblStyle, tblpPr, tblOverlap, bidiVisual, tblStyleRowBandSize,
tblStyleColBandSize, tblW, jc, tblCellSpacing, tblInd, tblBorders,
shd, tblLayout, tblCellMar, tblLook, tblCaption, tblDescription
```

- `w:bidiVisual` is 4th — before `w:tblW`. It flips the table to RTL: column 1 renders at the RIGHT edge.
- `w:jc` here is table alignment (position of the table on the page), not text justification.

`CT_TrPrBase` — `xsd:choice` in schema, but emit in canonical order:

```
cnfStyle, divId, gridBefore, gridAfter, wBefore, wAfter,
cantSplit, trHeight, tblHeader, tblCellSpacing, jc, hidden
```

`CT_TcPrBase` (in `w:tcPr`):

```
cnfStyle, tcW, gridSpan, hMerge, vMerge, tcBorders, shd, noWrap,
tcMar, textDirection, tcFitText, vAlign, hideMark, headers
```

- `w:vAlign` is near the end — appending it after `w:shd` is fine, but inserting `w:tcW` after `w:shd` is invalid order.

## 5. Hard structural rules Word enforces (MS-OI29500 / MS-OE376 implementer notes)

- **`w:tc` must contain at least one block-level element, and a table inside a cell must be followed by a `w:p`** — the cell cannot END with a nested `w:tbl`. Word fails to open the file otherwise. (python-docx's `add_table` inside cells does not add the trailing paragraph for you — add an empty `w:p`.)
- **Max 63 cells per table row** — Word refuses beyond that.
- **Word ignores `widowControl` inside tables.**
- **`w:tblHeader`** (repeat header row) only works on contiguous rows starting at row 1; a gap silently disables repetition.
- In **style-context** `w:pPr`/`w:rPr` (inside `w:style`), Word disallows certain children — `cnfStyle`, `divId`, `pStyle`, `rPr`, `sectPr` in pPr; `cs`, `highlight`, `oMath`, `rPrChange`, `rStyle`, `rtl` in rPr — "and may fail to load such a file". Note `w:rtl` is banned in style-level rPr in strict reading, though Word in practice round-trips it for complex-script styles; prefer setting RTL at paragraph/run level and test in real Word.
- **Excel (SpreadsheetML) `rPr` is a strict sequence**: `b, i, strike, condense, extend, outline, shadow, u, vertAlign, sz, color, rFont, family, charset, scheme` — wrong order = Excel repair.

## 6. Strict vs transitional — know which you generate

python-docx emits **transitional**. Differences that bite:

| Feature | Transitional | Strict |
|---|---|---|
| Indent attr | `w:left` / `w:right` | `w:start` / `w:end` |
| Alignment val | `left` / `right` (+ `start`/`end` added in Office 2010+ extension) | `start` / `end` only |

Prefer logical `start`/`end` for `w:jc` when targeting Word 2010+ — they mirror automatically in RTL paragraphs and survive direction flips. With physical `left`/`right` in a `w:bidi` paragraph, Word MIRRORS them (left-aligned becomes visually right — a perennial source of confusion: in RTL, `jc="both"` + direction handles most needs).

## 7. Known schema erratum

Published `ST_Hint` lacks the `cs` enumeration value that the spec text describes — affects validators and some Java/POI tooling. Practical effect: a document using `w:hint="cs"` is correct per spec but may fail naive XSD validation. Don't "fix" the document to satisfy the broken schema.

## 8. Safe raw-XML insertion procedure

1. Prefer the python-docx property/method if it exists — it inserts in order.
2. If raw insertion is unavoidable: build the element with `OxmlElement('w:xyz')`, then find the correct successor sibling per the sequences above and use `successor.addprevious(new)` — or use `insert_element_before` helper patterns with the full ordered tag list.
3. Reopen the output; if Word is available, smoke-test with COM (`Documents.Open` + `Close`) — a repair prompt means ordering is wrong somewhere.
4. When debugging a repair prompt: unzip the docx, diff your generated XML against the sequences above — the first out-of-order child is what Word reports (often cryptically, as a line number in document.xml).
