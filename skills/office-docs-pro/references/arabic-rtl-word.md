# Arabic RTL Word Documents — Deep Reference

## 1. The three independent RTL levels — all required

| Level | Element | What it controls |
|---|---|---|
| Section | `w:sectPr/w:bidi` | Page layout direction: column flow, margin mirroring, gutter side. Does NOT reorder text. |
| Paragraph | `w:pPr/w:bidi` | Paragraph base direction: indentation side, tab measurement, alignment mirroring, paragraph-mark side. Does NOT reorder characters within runs. |
| Run | `w:rPr/w:rtl` | Character-level direction of the run; activates complex-script shaping and the cs-font/szCs properties. |

Plus for run scripts: `w:rPr/w:cs` marks the run as complex-script for formatting purposes.

Missing-level symptoms you will recognize:

- Text reads correctly but numbers/punctuation jump to wrong positions → paragraph `w:bidi` missing.
- Paragraph right-aligned but Arabic letters render LTR/disconnected → run `w:rtl` missing.
- Page columns/headers mirror incorrectly in duplex print → section `w:sectPr/w:bidi` and/or `w:rtlGutter` missing.

## 2. Complex-script formatting — the cs family

Arabic text reads ONLY the cs-variants in `w:rPr`:

| Latin prop | Complex-script prop | Notes |
|---|---|---|
| `w:rFonts/@w:ascii` + `@w:hAnsi` | `w:rFonts/@w:cs` | Font for Arabic characters |
| `w:sz` | `w:szCs` | Half-points (28 = 14pt) |
| `w:b` | `w:bCs` | Bold |
| `w:i` | `w:iCs` | Italic (rarely used in Arabic — avoid) |

**python-docx trap**: `run.font.name = 'Arial'` writes only `w:ascii`/`w:hAnsi`; `run.font.size` writes only `w:sz`. Arabic characters in the run silently keep whatever cs-font/szCs the style hierarchy says — the #1 Arabic python-docx bug. Always set cs-variants by raw XML (recipe in python-docx-recipes.md).

Order reminder: in `w:rPr` the sequence positions are `rFonts` (2nd) … `sz` before `szCs` … `rtl`, `cs` late (after `vertAlign`, before `lang`).

Language tagging: `<w:lang w:val="en-US" w:bidi="ar-EG"/>` — `w:bidi` attribute carries the complex-script language. Matters for spell-check and digit context behavior.

## 3. Mixed-direction text (Arabic + English/numbers in one paragraph)

The Unicode Bidirectional Algorithm (UAX#9) does the visual reordering; OOXML only supplies base direction. Rules:

1. **Split runs at script boundaries.** Arabic characters → run with `w:rtl`+`w:cs`. Latin/digits-for-English → plain run. Never put `w:rtl` on strongly-LTR text (undefined behavior per spec); never leave strong Arabic without it.
2. Neutral characters (spaces, punctuation, digits) take direction from SURROUNDING strong characters — they belong in the run of their logical context. When a neutral lands at a boundary and renders wrong (classic: parentheses, quotes, trailing period jumping to the wrong end), first try re-assigning it to the correct run.
3. Unicode control characters `U+200F` (RLM) / `U+200E` (LRM) are the LAST resort for isolated punctuation that no run boundary can fix — W3C guidance: use markup (run boundaries) over control codes wherever possible; controls don't survive editing well.
4. Numbers inside Arabic text: digits are weakly-directional — Western digits (U+0030+) render LTR within RTL flow (correct for phone numbers, dates like 2024). Arabic-Indic digits (U+0660–U+0669) behave as Arabic-script characters. Multi-digit numbers never reverse internally — the bidi algorithm keeps digit sequences LTR in both cases.

## 4. Digits — the decision you must make explicitly

Word's File→Options→Advanced→Numerals setting (Arabic/Context/Hindi/System) is a **USER-LEVEL display preference — it is not stored per-run in the document**. You cannot rely on it for an official deliverable. Instead:

- Write the digit characters you actually want rendered: Western `0-9` (U+0030+) or Arabic-Indic `٠-٩` (U+0660–U+0669).
- Egyptian government/official correspondence traditionally uses Arabic-Indic digits (٠١٢٣٤٥٦٧٨٩) in body text; many modern institutions use Western digits for amounts/statistics. Decide per the organization's standard and apply CONSISTENTLY — including in page numbers, dates, and tables.
- Page-number digit shape: controlled by `w:pgNumType/@w:fmt` in `w:sectPr`. Relevant `ST_NumberFormat` values: `decimal` (Western), `hindiCounting`, `hindiNumbers`, `arabicAbjad` (alphabetic abjad order — used for ordinal-style numbering in some official documents). Verify in real Word — renderer support for exotic formats varies.
- Do not confuse "Arabic numerals" in Western parlance (= 123) with Arabic-Indic digits (١٢٣). In Egyptian official context "الأرقام العربية" usually means ١٢٣.

## 5. Kashida and justification

- `w:jc` values for Arabic justification: `lowKashida`, `mediumKashida`, `highKashida` — justify by elongating letters with kashida curves instead of stretching inter-word spaces. `both` (plain justify) stretches whitespace only and looks foreign/institutional-cheap in Arabic.
- Official/traditional Arabic typography strongly prefers kashida justification (`mediumKashida` is the common choice; Quran-classical typesetting uses `highKashida`).
- **Never insert tatweel characters (U+0640 ـ) manually to force justification or alignment in flowing text** — they break under reflow, font change, and search/indexing. Tatweel is acceptable ONLY in fixed-width forms/underscore-style blanks where the institution's template demands fill-in lines — and even then, prefer tab-leader underscores or bottom-bordered empty runs.
- `w:jc` position in `w:pPr`: after `w:ind`-family props, before `w:textDirection` — see ordering reference.

## 6. Arabic punctuation in official documents

Use the real Arabic punctuation codepoints, inside RTL runs:

| Char | Codepoint | Name |
|---|---|---|
| ، | U+060C | Arabic comma — NOT the ASCII `,` |
| ؛ | U+061B | Arabic semicolon |
| ؟ | U+061F | Arabic question mark — NOT mirrored `?` |
| ٫ | U+066B | Arabic decimal separator |
| ٪ | U+066A | Arabic percent sign |
| « » | U+00AB/BB | Guillemets — standard quoting in formal Arabic |

Colons, parentheses, and periods are shared/neutral — direction resolution per §3. Never use the ASCII question mark `?` or comma in Arabic official text; mixing is the most visible amateur tell. Word does NOT auto-substitute them.

## 7. RTL tables

- `w:bidiVisual` in `w:tblPr` — flips column order so the logical first column renders at the right. Without it you must physically reverse column order, which corrupts data semantics (never do that).
- Cell paragraphs still need their own `w:bidi` + runs need `w:rtl` — table direction does not cascade into paragraph direction.
- `w:textDirection` in `w:tcPr` exists for vertical text (e.g., `btLr`) — unrelated to RTL.

## 8. Page setup for Arabic official documents

- A4: `w:pgSz w:w="11906" w:h="16838"` (twips). Margins in `w:pgMar` (twips: 1440 = 1 inch = 2.54cm; 2.5cm ≈ 1417).
- `w:rtlGutter` in `w:sectPr` — gutter on the right side for bound RTL documents (Arabic books bind on the right). Pair with document-level mirror-margins setting when duplex.
- Page numbers: center-bottom footer with a real PAGE field is the Egyptian-institutional default; some bodies use top-corner. Confirm per template.
- Section breaks control: different first page (cover pages without numbers), restart numbering per section via `w:pgNumType/@w:start`.

## 9. Egyptian/Arab official correspondence conventions (content structure)

The conventional memorandum/letter skeleton (مذكرة / خطاب رسمي) — implement as template styles, not hardcoded paragraphs:

1. **ترويسة الجهة** — entity name centered, often with logo; sometimes الهوية البصرية lines top-right/left.
2. **التاريخ والرقم** — serial number and date, e.g. "رقم: ١٢٣/٢٠٢٤" — frequently positioned right, sometimes in a bordered box.
3. **الموضوع:** — subject line, bold, often after "السيد الموقر / ..." addressee block.
4. **تحية طيبة وبعد،** — the standard opening salutation, its own paragraph.
5. Body paragraphs — first-line indent or block style per institution; kashida-justified.
6. **وتفضلوا بقبول فائق الاحترام والتقدير،** — standard closing.
7. Signature block — name/title, right-aligned or centered per template; space for stamp/signature.
8. **المرفقات:** — attachments list if any.

Fonts in Egyptian government practice: Traditional Arabic and Simplified Arabic are the historical institutional pair (headings often bold Traditional Arabic); modern bodies increasingly use Sakkal Majalla or Arial. Classical high-formality documents (treaties, decrees) may use Amiri/Scheherazade-class faces. **There is no single binding national standard** — adopt the organization's template, embed fonts (`EmbedTrueTypeFonts`) when the recipient may lack them.

## 10. Common failure gallery

| Symptom in Word | Root cause |
|---|---|
| Arabic shows at wrong size/font despite `font.size` set | sz/szCs confusion — set `w:szCs` + `rFonts/@w:cs` |
| Numbers jump to line start/end unexpectedly | Missing paragraph `w:bidi`; neutrals resolving against wrong base direction |
| Parentheses/quotes inverted around Arabic | Neutral in wrong-direction run — reassign run or RLM last resort |
| Table columns in wrong order for RTL readers | Missing `w:bidiVisual` |
| Justified Arabic with huge white rivers | `w:jc="both"` instead of kashida justification |
| File opens in LibreOffice, Word demands repair | Out-of-order XML — see ooxml-element-order.md |
| Header/footer correct on odd pages, wrong on even | `w:evenAndOddHeaders` document setting / linkage not configured |
| Digits render differently on recipient's machine | Relied on user's numeral setting instead of explicit Unicode digits |
