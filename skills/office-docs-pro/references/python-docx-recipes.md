# python-docx Recipes — Professional/RTL Implementation

Correct, ordered use of python-docx for institutional documents. All raw-XML insertions below respect the ordering rules in `ooxml-element-order.md` — do not "simplify" them into blind appends.

## 1. Template-driven creation (mandatory for institutional work)

```python
from docx import Document
doc = Document('template.docx')   # NOT Document() — the default template is Cambria 11pt LTR
```

Build `template.docx` once (manually in Word or programmatically):

- All styles defined: headings 1-3, body, subject line, salutation — with cs-font, szCs, bCs set inside each style's `w:rPr`.
- `w:docDefaults` in styles.xml carrying the institutional complex-script font/size so EVERY Arabic run inherits correctly even when you forget cs-props.
- Section setup: A4, margins, `w:sectPr/w:bidi`, `w:rtlGutter` if bound.
- Header/footer parts pre-wired.

A style applied by name but undefined in styles.xml is **silently ignored** by Word — python-docx will not warn you.

## 2. The complex-script run helper — the single most important recipe

```python
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

def make_rtl_run(run, font_cs='Traditional Arabic', size_pt=14, bold=False):
    """Set complex-script properties python-docx doesn't expose."""
    rPr = run._r.get_or_add_rPr()
    # rFonts — position 2 in rPr order: after rStyle (if any), before everything else
    rFonts = rPr.find(qn('w:rFonts'))
    if rFonts is None:
        rFonts = OxmlElement('w:rFonts')
        rStyle = rPr.find(qn('w:rStyle'))
        if rStyle is not None:
            rStyle.addnext(rFonts)
        else:
            rPr.insert(0, rFonts)
    rFonts.set(qn('w:cs'), font_cs)
    rFonts.set(qn('w:ascii'), font_cs)   # harmless consistency for mixed runs
    rFonts.set(qn('w:hAnsi'), font_cs)
    # bCs — after b, before i (order: b, bCs, i, iCs)
    if bold:
        bCs = OxmlElement('w:bCs')
        rPr.append(bCs)  # safe here ONLY if rPr has no i/iCs/sz yet; otherwise insert per order
    # szCs — MUST come after w:sz
    szCs = OxmlElement('w:szCs')
    szCs.set(qn('w:val'), str(int(size_pt * 2)))   # half-points
    rPr.append(szCs)   # correct only when nothing after szCs exists yet (u, vertAlign, rtl…)
    # rtl + cs — late positions (after vertAlign, before lang) → append is correct
    rtl = OxmlElement('w:rtl'); rPr.append(rtl)
    cs = OxmlElement('w:cs'); rPr.append(cs)
```

Discipline: when building a fresh run, append order happens to match schema order IF you add properties in schema sequence. When EDITING an existing run's rPr, you MUST insert at position — see ordering reference. The safest pattern: clear and rebuild the rPr children in order.

## 3. RTL paragraph helper

```python
def make_rtl_paragraph(paragraph, jc='both'):
    pPr = paragraph._p.get_or_add_pPr()
    # pPr order: ... autoSpaceDN, bidi, adjustRightInd, snapToGrid, spacing, ind, ..., jc ...
    # python-docx exposes spacing/ind/jc via API (ordered insertion) — prefer it:
    paragraph.paragraph_format.alignment  # use WD_ALIGN_PARAGRAPH.JUSTIFY etc. when possible
    # bidi has no API — insert BEFORE spacing/ind/jc positions.
    bidi = OxmlElement('w:bidi')
    # correct-position insertion: bidi goes after autoSpaceDN, before adjustRightInd/spacing
    anchor_tags = ('w:adjustRightInd','w:snapToGrid','w:spacing','w:ind',
                   'w:contextualSpacing','w:jc','w:rPr','w:sectPr')
    inserted = False
    for tag in anchor_tags:
        sib = pPr.find(qn(tag))
        if sib is not None:
            sib.addprevious(bidi); inserted = True; break
    if not inserted:
        pPr.append(bidi)
```

Note the `w:rPr` anchor — the paragraph-mark rPr sits near the END of pPr; inserting before it is exactly the fix for the classic "append-after-rPr" corruption.

For kashida justification, `w:jc w:val="mediumKashida"` has no python-docx enum — raw element, inserted before `w:textDirection`/`w:rPr` per order.

## 4. Page-number fields (PAGE / NUMPAGES) — python-docx has no field API

```python
def add_page_field(paragraph, instr='PAGE'):
    run = paragraph.add_run()
    fldBegin = OxmlElement('w:fldChar'); fldBegin.set(qn('w:fldCharType'), 'begin')
    instrText = OxmlElement('w:instrText'); instrText.set(qn('xml:space'), 'preserve')
    instrText.text = f' {instr} '
    fldEnd = OxmlElement('w:fldChar'); fldEnd.set(qn('w:fldCharType'), 'end')
    run._r.append(fldBegin); run._r.append(instrText); run._r.append(fldEnd)
    return run
```

- "Page X of Y" = two runs: PAGE field + literal text + NUMPAGES field.
- The digit shape of rendered page numbers comes from `w:pgNumType/@w:fmt` in the section — set `hindiCounting`/etc. per the digits decision (arabic-rtl-word.md §4).
- Word updates fields on open; LibreOffice sometimes needs explicit update. Never type literal numbers.

## 5. Headers, footers, sections

```python
section = doc.sections[0]
section.different_first_page_header_footer = True   # cover pages
hdr = section.header
hdr.is_linked_to_previous = False                   # break inheritance when content differs
p = hdr.paragraphs[0]
```

- Even-page headers require the DOCUMENT-LEVEL setting `w:evenAndOddHeaders` in `word/settings.xml` — not exposed by python-docx; add via `doc.settings.element`:

```python
settings = doc.settings.element
if settings.find(qn('w:evenAndOddHeaders')) is None:
    settings.append(OxmlElement('w:evenAndOddHeaders'))
```

- New section: `doc.add_section(WD_SECTION.NEW_PAGE)` — types: `NEW_PAGE`, `CONTINUOUS`, `ODD_PAGE`, `EVEN_PAGE`. The previous section's sectPr lives in the LAST paragraph of that section; the final section's is the body-level sectPr. Copying margins/direction between sections is your job — python-docx clones some, verify all.
- `w:sectPr` in pPr is disallowed inside tables/headers/footnotes/textboxes (MS-OI29500) — Word may fail to load.

## 6. Tables that survive real Word

```python
tbl = doc.add_table(rows=1, cols=4)
tbl.style = 'Table Grid'   # must exist in styles.xml!
```

- **RTL**: insert `w:bidiVisual` into `w:tblPr` at position 4 (before `w:tblW`) — see ordering reference. Do NOT reverse column order manually.
- **Repeat header rows** across page breaks — raw XML in `w:trPr` of each header row (contiguous from row 1):

```python
trPr = tbl.rows[0]._tr.get_or_add_trPr()
tblHeader = OxmlElement('w:tblHeader')
tblHeader.set(qn('w:val'), 'true')
trPr.append(tblHeader)   # late position in trPr canonical order — check ordering ref if other props present
```

- **Prevent row splitting**: `w:cantSplit` in trPr.
- **Column widths**: set width on EVERY cell of the column, not just the header — Word's autofit otherwise overrides per-cell.
- **Nested tables**: after a nested `w:tbl` inside a cell, the cell must still END with a `w:p` — add an empty paragraph or Word refuses the file.
- Keep headings with their tables: `keepNext` on the heading paragraph; `keepLines`/`widowControl` for body paragraphs (widowControl ignored inside table cells — use cantSplit instead).

## 7. Font embedding for portable Arabic output

Recipients without your Arabic font get substitution (often ugly). Word supports embedding:

```python
settings = doc.settings.element
embed = OxmlElement('w:embedTrueTypeFonts')
settings.append(embed)
```

Requires the fonts to be embeddable-licensed and actually referenced; embedding bits live in fontTable. Verify file size grows and test on a machine lacking the font. Also improves PDF conversion fidelity downstream.

## 8. Validation loop — non-negotiable

```python
doc.save('out.docx')
check = Document('out.docx')           # 1. reopen
assert len(check.paragraphs) > 0       # 2. content reads back
# 3. XML order spot-check on modified parts:
#    unzip and confirm pPr children match ordering reference
# 4. if Word available: COM smoke test (see docx-to-pdf.md) — catches what python-docx can't
```

Remember: python-docx reopening proves zip/XML well-formedness, NOT Word-acceptance. Only real Word proves Word-acceptance.
