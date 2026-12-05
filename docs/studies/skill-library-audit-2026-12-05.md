# aiZee skill-library freshness and coverage audit — 2026-12-05

## Method

Automated inventory of every `skills/**/*.md` and `skills/*/SKILL.md` file, compared against `skill-index.json`, followed by targeted deep dives in the user-priority domains: marketing/SEO/AEO, design/motion, Flutter/Shorebird, and AI video. External freshness checks used primary or high-reputation sources where possible (Google, Flutter/Shorebird docs, Motion/GSAP/Rive documentation, upstream AI Video Factory repository).

This is a risk-based audit, not a claim that every one of hundreds of external dependencies was manually re-verified. It is intended to prioritize correction waves.

## Quantitative baseline (pre-fix scan)

- 396 skill markdown files discovered on disk.
- 370 skills indexed in `skill-index.json`.
- 25 skill files missing trigger metadata.
- 197 skill files missing explicit persona metadata (not necessarily a defect: many utility skills are intentionally cross-persona).
- 30+ skills exceed 300 lines; largest examples: `citation-management` 1114, `timesfm-forecasting` 786, `scientific-visualization` 778, `literature-review` 700, `pymatgen` 690.
- No indexed skill is missing from disk.
- 24 disk entries were not indexed before regeneration. Some are legitimate non-indexable samples/work-in-progress/scientific-library imports, but the set needs triage rather than blind indexing.

## Confirmed high-priority gaps found

1. **Shorebird absent** — no skill/workflow/tech-stack coverage despite being a user-critical Flutter capability.
2. **Google Search Console integration was instructional** — `seo_get_gsc_data` returned setup guidance instead of executing official APIs.
3. **No closed-loop marketing/SEO/AEO lifecycle workflow** — strong audit and campaign pieces existed, but launch → indexing/measurement → monitoring → iteration was not unified.
4. **Flutter baseline stale** — repository baseline was Flutter 3.47/Dart 3.13 while current stable is Flutter 3.50.0/Dart 3.14 (Nov 2026).
5. **Motion references stale** — Framer Motion was still treated as current despite the Motion package migration; native View Transitions and scroll-driven animations were missing.
6. **Design-system aggregation could be incoherent** — independent search picks could contradict product/reasoning recommendations (observed Liquid Glass recommendation paired with unrelated Skeuomorphism style).
7. **Workflow numbering inconsistency** — file `workflows/28-seo-audit.md` declared `[WORKFLOW] 27-seo-audit`.
8. **Long-tail library unevenness** — scientific/research skills are large monoliths and several are outside the index; they need decomposition/index triage, but they are lower business priority than the user-critical domains.

## Implemented in this upgrade wave

- Added `tech-stack/shorebird.md` and `workflows/72-flutter-shorebird-ota.md`.
- Added `tech-stack/flutter-3-50.md`; updated Flutter baseline references and Flutter architect/developer/design guidance.
- Implemented live Google API execution paths in `aizee_mcp/tools/seo_tools.py`:
  - Search Analytics via `seo_get_gsc_data`
  - URL Inspection via `seo_inspect_url`
  - Sitemap status via `seo_list_sitemaps`
  - CrUX field data via `seo_check_crux`
- Added `workflows/73-marketing-seo-aeo-launch-monitor.md` as the closed-loop marketing/SEO/AEO protocol.
- Updated `tech-stack/seo-1.md` with exact Search Console/Indexing API/CrUX measurement rules.
- Updated `skills/ai-seo/SKILL.md` to remove the now-stale absolute claim that Google has no AI-specific/generative reporting surface, while keeping core-SEO-first guidance.
- Fixed `workflows/28-seo-audit.md` numbering.
- Updated `skills/motion-design.md` for Motion 15.x, GSAP 3.15.x, Baseline View Transitions, Baseline scroll-driven animations, compositor performance, and Rive versioning.
- Added `tech-stack/ai-video-factory.md` and linked it from `skills/video/SKILL.md`.
- Fixed design-system recommendation coherence in `runtime/design_db.py` with regression coverage.

## External findings adopted

### Flutter/Shorebird

- Current stable baseline: Flutter 3.50.0 / Dart 3.14.
- Flutter 3.50 formally deprecates bundled Material/Cupertino imports in favor of standalone `material_ui` and `cupertino_ui`; automated migration uses `dart fix --apply --code=migrate_design_widgets`.
- Flutter 3.50+ web supports `--web-content-hash` and `--no-deprecated-js-interop`.
- Shorebird patchability boundary: Dart-only changes may patch; native, asset/pubspec-asset, and Flutter-version changes require a new store release. Rollout/rollback/signing/compliance are operational requirements, not optional extras.

### Google measurement/indexing

- Search Analytics API dimensions include query/page/device/country/date/hour/searchAppearance and brandedClassification where eligible; dimensions and combinations are property/date dependent.
- URL Inspection reports the indexed version only; it is not a live test and does not prove indexing/ranking.
- Google Indexing API is restricted to JobPosting and qualifying livestream/BroadcastEvent pages. It must never be presented as a general indexing mechanism.
- Best-practice CWV measurement is layered: Lighthouse CI at deploy time, PSI for fresh lab checks, CrUX/History for lagging field trends, optional RUM for causality.

### Design/motion

- Motion for React (`motion`, import `motion/react`) is the successor path to Framer Motion; new projects should not add legacy `framer-motion` without a migration constraint.
- GSAP stable is 3.15.x and remains appropriate for complex orchestration.
- Same-document View Transitions are Baseline Newly available; scroll-driven animations reached Baseline after Firefox support landed.
- Animation performance guidance remains conservative: transform/opacity first, careful `will-change`, reduced-motion support, measured frame budgets.

### AI Video Factory

- Identified as `ersinkoc/AI-Video-Factory`, MIT, upstream repository version 0.7.8.
- It is a full local/open-source production system using Node 24+, pnpm 11, FFmpeg, Claude/ACP agents, media providers, Studio approvals, quality gates, and Remotion rendering.
- Best integration posture is external specialized tooling plus aiZee governance/cost/brand/compliance workflows — not wholesale vendoring.

## Remaining prioritized backlog

1. Deeply decompose/index-triage oversized scientific/research skills (`citation-management`, `timesfm-forecasting`, `scientific-visualization`, `literature-review`, `pymatgen`, `seaborn`, `statistical-analysis`).
2. Decide whether `gsap-new`, `gsap-refactor`, `sample-skill`, and scientific-library imports are production skills, examples, or archived drafts; index or exclude deliberately.
3. Add full behavioral/graded eval scenarios beyond the newly added trigger-routing cases (`shorebird`, `seo aeo monitoring`, video-factory requests).
4. Expand live GSC support with pagination/exports, comparison periods, search-appearance segmentation, and cached snapshots after real credentials are available.
5. Add optional browser-rendered schema/indexing audit path for JS-heavy sites (current MCP static fetch is useful but not sufficient evidence for JS-injected DOM/schema).
6. Build a scheduled freshness routine that re-runs this inventory monthly and diffs counts, hashes, stale markers, and external version pins.

## Caveats

- Live GSC/CrUX verification requires real user credentials/property access; implementation tests mock Google responses and do not prove access to any real property.
- Shorebird live verification requires a Shorebird account/app and store-signing context; docs/workflow are static operational controls, not proof of a live deployment.
- External version data reflects 2026-12-05 research and must be rechecked before future upgrades.
