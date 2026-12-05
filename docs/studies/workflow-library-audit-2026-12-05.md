# aiZee workflow-library audit — 2026-12-05

## Method

Systematic scan of every `workflows/*.md` file except `README.md` (87 files): filename/numbering, title format, trigger metadata, objective metadata, executable-step shape, cross-file/runtime references, duplicate triggers, freshness markers, and file-size outliers. This is a structural and semantic risk audit of the whole workflow library, not a claim that every external fact inside every workflow was reverified.

## Quantitative result

- 87 workflow/reference markdown files scanned, excluding `workflows/README.md`.
- 74 numbered workflows (`00` through `73`).
- 13 standards/reference/helper files.
- Formats in use:
  - 63 bracket workflows (`[WORKFLOW]`).
  - 11 frontmatter workflows.
  - 10 markdown-heading workflows.
  - 3 bracket reference files (`[FILE]`).
- Every scanned file has trigger metadata.
- No duplicate trigger keys were detected by the audit parser.
- No missing numbered sequence was detected in `00`–`73`.
- 23 files have zero steps in the runtime runner's strict numbered `[REQ]/[CMD]/[PROHIBIT]` executable format.

## Files with zero runtime-parseable steps

These are not automatically broken: most are advisory, engine-driven, or implementation-planning workflows rather than direct `aizee run` command scripts. The risk is semantic, not formatting: `aizee run <id>` can currently report success with an empty step list instead of explaining that the workflow is advisory.

- `21-spec-driven.md`
- `22-spec-analyze.md`
- `23-spec-converge.md`
- `30-skill-generation.md`
- `31-drafter-reviewer.md`
- `33-multi-tool-sync.md`
- `34-agent-gateway-audit.md`
- `35-reliability-eval.md`
- `54-mcp-migration-2026.md`
- `55-ai-redteam-ci.md`
- `56-agent-sre-governance.md`
- `57-durable-execution-setup.md`
- `58-compliance-crosswalk.md`
- `59-tech-stack-bulk-update.md`
- `61-task-contract.md`
- `65-goldfish-review.md`
- `66-routine-runner.md`
- `67-intake-glossary.md`
- `68-preview-gates.md`
- `69-parallel-fanout-review.md`
- `70-mobile-visual-verify.md`
- `71-laravel-rust-adoption.md`
- `testing-tiers.md`

## Reference/implementation drift found

Several implementation or adoption workflows refer to target-state runtime modules that are not currently shipped. In some files this is legitimate because the workflow itself is an implementation plan; in others the wording makes the module sound like an existing executable dependency.

Examples:

- `30-skill-generation.md`: `runtime/skill_eval.py`, `runtime/text_sanitize.py`, `runtime/provider_registry.py`
- `31-drafter-reviewer.md`: `runtime/output_gate.py`, `runtime/skill_eval.py`, `runtime/text_sanitize.py`
- `34-agent-gateway-audit.md`: `runtime/composite_identity.py`
- `56-agent-sre-governance.md`: `runtime/agent_catalog.py`, `runtime/cost_attribution.py`
- `58-compliance-crosswalk.md`: `runtime/agent_catalog.py`, `composite_identity.resolve()`

Important context: `provider_registry` and related dead modules were intentionally removed in the lean-surface release line, so references to them should not be treated as live APIs without reimplementation.

Template/braced paths such as `tech-stack/filament-{version}` and alternatives such as `nativephp-{desktop-2|mobile-4}` are intentional selection expressions, not missing files.

## Size/cohesion outliers

Largest workflow/reference files:

- `60-atomic-release-deployment.md` — 342 lines; high value, but canonical reference density means future edits need careful review.
- `testing-tiers.md` — 254 lines; reference matrix, not an executable runner workflow.
- `30-skill-generation.md` — 184 lines.
- `71-laravel-rust-adoption.md` — 154 lines.
- `63-game-studio-pipeline.md` — 153 lines.
- `31-drafter-reviewer.md` — 100 lines.

These are not automatic defects, but files above ~150 lines should be treated as candidates for reference extraction when they grow further.

## Freshness scan

- No workflow still references Flutter 3.47 or Dart 3.13 as the current baseline.
- No workflow still treats `framer-motion` as the greenfield React package.
- One workflow contains the token `FID`; manual inspection is required before changing it because some SEO references intentionally mention FID only as a deprecated/replaced metric.
- One workflow contains older-year references; most are historical migration/compliance context rather than automatically stale content.

## Decisions from this audit

1. Do **not** mass-convert all advisory workflows into executable runner steps. Many are deliberately human/agent protocols, not shell automation.
2. Add explicit execution-mode metadata in a future wave: `execution: executable|advisory|engine-driven` plus runner behavior that refuses to silently succeed on advisory workflows.
3. Add a CI validator for workflow structure: contiguous numbering, unique triggers where appropriate, title/file consistency, trigger presence, reference validation with template-aware exceptions, and execution-mode presence.
4. Separate target-state implementation references from current-capability references. Where a module is aspirational, the workflow must say so and name the current fallback path.
5. Keep `testing-tiers.md`, standards files, and catalogs as reference files; do not force them into the executable-runner mold.

## Immediate corrections already applied in the surrounding upgrade wave

- Fixed the numbering drift in `workflows/28-seo-audit.md`.
- Added `72-flutter-shorebird-ota.md` and `73-marketing-seo-aeo-launch-monitor.md` with trigger-routing coverage.
- Regenerated workflow counts/table through `scripts/sync_docs.py`.
- Confirmed no duplicate triggers and no missing trigger metadata across the scanned set.

## Remaining backlog

1. Audit target-state references in workflows 30/31/34/56/58 and either implement minimal real modules or rewrite the workflows to use current modules/commands.
2. Extend execution-mode metadata beyond the initial bracket-workflow cases so every advisory/frontmatter/markdown workflow has an explicit machine-readable mode.
3. Add behavior-level evals for key workflow routing beyond trigger matching.
4. Re-run this audit monthly or after any workflow-numbering/catalog change.
