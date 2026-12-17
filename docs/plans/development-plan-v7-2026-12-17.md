# aiZee v7 Development Plan — From Personal Tool to Public Open-Source Product

- **Date:** 2026-12-17
- **Status:** Draft for external model review
- **Owner:** Moataz Ahmed (solo maintainer)
- **Repository:** `github.com/m3taz-ahmed/aizee` (MIT)
- **Baseline version:** aiZee v6.21.0
- **Target release:** v7.0.0 (public launch)
- **Audience of this document:** review models / maintainers / contributors evaluating whether the plan is correct, complete, and realistically sequenced.

---

## 1. Executive Summary

aiZee is a local-first governance and policy layer that sits between AI coding agents and the codebase. Every action passes through `Probity → Guardian → Policy → LoopDetector → Budget → Audit`, backed by SQLite memory (FTS5 + vectors), an MCP server, a local dashboard, 373 skills, 75 numbered workflows, and 178 runtime modules.

The project is technically healthy: the full test suite passes with 100.00% branch coverage over 9,231 tests, `ruff` and strict `mypy` are clean, and `doctor` reports `ready`. The owner now wants to use aiZee personally **and** market it publicly as an open-source product.

**Core finding:** the primary risk is not missing capability; it is **breadth without trust closure** — 14 constructed-only services, stale generated documentation, vendored skill licenses that block redistribution, a security scanner drowned in ~15k vendored-file findings, no Windows/macOS PR CI despite real platform-specific code, and measurable accessibility gaps in the dashboard.

**Plan thesis: "Trust before surface."** Close trust debt first, make public distribution and first-run experience real, fix accessibility, then (and only then) add features and launch.

| Item | Decision |
|---|---|
| Positioning | Local-first open-source developer tool for AI coding governance; **not** an enterprise platform or SaaS |
| Minimum public launch set | Phases 0 + 1 + 2 (~18–27 working days for a solo maintainer) |
| Mature public product | Phases 0–3 (~26–39 working days) |
| Public launch | Phase 5, tagged `v7.0.0`, only after Phases 0–2 gates are green |
| Feature freeze | No new features, skills, or CLI commands until Phase 2 is complete |
| Sequencing principle | Wire-or-delete; auto-generate docs and gate drift; evidence-based acceptance criteria per task |

---

## 2. Baseline: Project Context and Measured Evidence

### 2.1 What aiZee is

- **Architecture:** CLI (`aizee_cli.py`) → Kernel facade (`runtime/kernel.py`) → Managers → 178 runtime modules; MCP server (`aizee_mcp/`, FastMCP tools with per-tool RBAC + gateway wrapping); local dashboard (`dashboard/server.py`, `index.html`, `app.js`, `index.css`); SQLite + FTS5 + vector memory.
- **Knowledge assets:** `skills/` (373 canonical skills: 307 directories + 66 flat `.md` files), `workflows/` (75 numbered files, 88 markdown files total), `tech-stack/` (291 version-locked references).
- **Packaging:** `pyproject.toml` v6.21.0, `requires-python = ">=3.10"`, console scripts `aizee = aizee_cli:main` and `aizee-mcp = aizee_mcp.aizee_server:main`. `scripts/build_osroot_bundle.py` packs content directories into `runtime/_osroot.tar.gz` (local 22.9 MB; ~8.1 MB inside the built wheel; gitignored, rebuilt by script).
- **Repo scale:** 342 commits, 6,756 tracked files, 178 Python files in `runtime/` (45,206 LOC), 396 test files (73,919 LOC).

### 2.2 Gates executed for this baseline (2026-12-17)

| Gate | Command (from repo root on Windows) | Result |
|---|---|---|
| Lint | `python -m ruff check .` | Clean, 0 issues |
| Type check | `python -m mypy runtime memory aizee_mcp aizee_cli.py config.py dashboard/server.py eval/harness.py eval/pipeline.py eval/reliability.py eval/redteam.py scripts/guard_invariants.py scripts/sync_docs.py` | Clean, 0 issues in 260 source files |
| Full tests | `python aizee_cli.py --root . test --full` | **9,231 passed, 1 skipped (SIGALRM absent on Windows), 100.00% coverage, 187.47 s** |
| Health check | `python aizee_cli.py --root . doctor` | Verdict `ready`; only optional deps missing (`docker-daemon`, `docker-image-code2video`, `code2video-nim-proxy`, `llama-swap-server`) |
| Globals validator | `python scripts/validate-globals.py` | 0 errors across 2,353 scanned files; 1,673 warnings; 0 healed |
| Workflow validator | `python scripts/validate-workflows.py` | Passed: 88 files, 75 numbered, 10 warnings (target-state refs to modules not present, e.g. `runtime/cost_attribution.py`, `runtime/agent_catalog.py`) |
| Docs sync check | `python scripts/sync_docs.py --check` | Clean (expected counts verified) |
| Security self-scan | `python aizee_cli.py --root . security scan . --json` | `ok: true`, 0 blockers; 459 high / 14,550 medium repository-wide, of which core code has **0 high, 0 secrets, 166 medium**; ~99% of findings live in vendored `skills/` and `.agents/` |

### 2.3 Review scorecard (13 axes, from the prior audit)

| Axis | Score | Summary |
|---|---|---|
| Architecture | 7.5/10 | Clear layering, but oversized files/classes and 14 constructed-only services |
| Code quality | 7.5/10 | ruff + strict mypy + `from __future__ annotations`; 149 broad `except Exception`, 48 `time.time()` |
| Security | 8.5/10 | Fail-closed MCP wrapping, HMAC audit chain, no real secrets; scan noise from vendored assets |
| Data / DB | 8/10 | WAL pool, parameterized FTS5, migrations, backup scripts; restore drill not yet verified |
| Tests | 9.5/10 | 100% branch coverage; no PR CI coverage on Windows/macOS |
| Performance | 7.5/10 | 187 s full suite; no cold-start / MCP latency measurement baseline |
| Observability | 8/10 | Audit chain + telemetry + tracing + metrics + Sentry hooks + runbook |
| Config / environments | 8/10 | `.env.example` documented; `.env` untracked; stale local `.aizee-version` (6.5.0) |
| Deployment / CI | 8/10 | 5 workflows, Actions pinned by SHA, `release.py`, Docker digest-pinned; Linux-only PR CI; no PyPI publish job |
| Supply chain | 9/10 | pip-audit, bandit, gitleaks, TruffleHog, SBOM, Dependabot, dependency-review |
| Documentation | 7/10 | Bilingual README + runbook + legal docs; `API.md` and `spec.md` stale |
| UX / Accessibility | 7/10 | Local dashboard; real accessibility defects measured (see §4.4) |
| Legal | 8/10 | MIT + NOTICE + legal docs; 307 vendored/adapted skills lack provenance and two contain redistribution-prohibited text |

### 2.4 Known technical debt (evidence-backed)

| ID | Finding | Evidence |
|---|---|---|
| D1 | PR CI runs only on Ubuntu; real Windows-specific code exists | `.github/workflows/validate.yml` (ubuntu, py3.11), `ci.yml` (ubuntu, 3.10/3.13); `release.yml` validates on `windows-latest` only at tag time. Platform code: `runtime/audit.py:56-57` uses `icacls`, Windows `msvcrt` usage, `.bat`/PowerShell launchers such as `start-dashboard.bat` |
| D2 | `doctor` ignores version-stamp mismatch | `runtime/doctor.py:206-210` accepts any `.aizee-version`; local file says 6.5.0 while package is 6.21.0 and doctor still reports ok |
| D3 | `aizee_mcp/API.md` stale | Header says `Version: 5.7.1`; last commit touching it 2026-08-25 (`bec6a57`); contains 35 `####` tool headings while the registry defines 100+ tools across modules (majority default-disabled via `disabledToolModules`) |
| D4 | `spec.md` stale counts | Claims 201 mypy files and 7,637 tests; current mypy target list is 260 files and a full run executes 9,231 tests |
| D5 | `Memory.md` over its own cap | 35,408 bytes vs ~15 KB cap stated in the file (line 7); noted as unresolved since 2026-11-30 (line 23) |
| D6 | 14 constructed-only services | `runtime/kernel.py:83-90` lists `CONSTRUCTED_ONLY_SERVICES`; kernel attributes at lines 620–639, builders at 854–982, status output at 1251–1266; combined 5,335 lines (see Appendix B) |
| D7 | Oversized files/classes | `aizee_cli.py` 4,168 lines; `Kernel` class 682 lines; `AizeeDaemon` 585; `McpClient` 522; `AuditLogger` 511; 12 classes >300 lines |
| D8 | Broad exception handling | 149 `except Exception` in `runtime/`; 143 log or raise; 6 are pass/continue-only: `runtime/drip_engine.py:144`, `runtime/prefetch.py:134` (intentional speculation guard), `runtime/security_scanner.py:407`, `runtime/storage_backend.py:286`, `runtime/tool_envelope.py:141`, `runtime/tunnel_manager.py:63` |
| D9 | Wall-clock timing for durations | 48 occurrences of `time.time()` across `runtime/` |
| D10 | Security scan noise | See §2.2; vendored skills dominate findings so the scan cannot act as a gate |
| D11 | Stale low-level docs | `DEPLOYMENT.md` says Python 3.11+ vs `pyproject.toml` `>=3.10`; README badge says 373 skills while `aizee status` says 374 (one gitignored local skill) |
| D12 | 10 workflow validator warnings | References to target-state modules not present in runtime |
| D13 | Release publishes Docker only | `release.yml` has tag-gated Docker build/push to GHCR with cosign/provenance/SBOM; no PyPI publish job |
| D14 | License risk in vendored skills | See §4.3 |

**Local workspace note:** at review time the working tree contained uncommitted edits to `pyproject.toml` (adds `coverage>=7.17.5,<8.0` to dev dependencies) and `tech-stack/pytest-9.md` that were not made by the reviewing agent. Confirm ownership before starting Phase 0. Also present locally (not tracked): `dist/` artifacts from older versions and many `.coverage.*` files.

---

## 3. Decisions Locked With the Owner

### 3.1 Audience and positioning

The owner's goals, in priority order:

1. Personal daily-use tool.
2. Self-marketing asset as a developer (portfolio / credibility / freelance visibility).
3. Public open-source product for other developers.

Resulting strategy: ship as a **local-first open-source product for individual developers and small teams**, with a secondary audience of **Laravel/Filament developers** (the repo already carries deep Laravel/Filament skills and tooling). Do not build multi-tenant SaaS, billing, or enterprise governance.

Positioning drafts to test:

- EN: *"A local policy layer for AI coding agents: every action is checked, budgeted, and audited — before it touches your code."*
- AR: *"طبقة حوكمة محلية بين مساعد الكود بالذكاء الاصطناعي ومشروعك: كل إجراء يُفحص ويُحاسب ويُسجَّل قبل أن يلمس الكود."*

Avoid leading with "sovereign AI engineering control plane" in public copy; keep it as a tagline if desired.

### 3.2 The 14 constructed-only services — wire-or-delete ruling

**Rule going forward:** no service is constructed inside `Kernel` unless it has at least one real production call site (CLI, MCP tool, gate pipeline, manager, workflow runner, or dashboard endpoint). Anything unwired is deleted from source now; git history is the archive.

| # | Service (kernel name) | Module file (lines) | Key API observed | Value for public product | Decision | How / where |
|---|---|---|---|---|---|---|
| 1 | `budget_advanced` | `runtime/budget_advanced.py` (799) | `ThrottleTier`, `ThrottleConfig`, `BurnForecast`, `BurnForecaster`, `SpendAnomaly`, `compute_throttle_tier` | High — cost control is a selling point | **Wire now (minimal surface)** | Expose `aizee budget forecast` (burn forecast + suggested throttle tier) from real budget usage; keep only classes used by that surface; delete unused parts (e.g. shadow mode if not surfaced) |
| 2 | `ui_a11y_checker` | `runtime/ui_a11y_checker.py` (288) | `A11yChecker` | High, immediate | **Wire now** | Add `aizee ui a11y <path>` and use it as a fast static gate on `dashboard/index.html` in Phase 2 |
| 3 | `approval_sla` | `runtime/approval_sla.py` (341) | `ApprovalSlaManager`, `SlaPolicy`, `SlaState`, `DecisionDelta` | Low (enterprise HITL SLA) | **Delete** | Remove module + tests + kernel references |
| 4 | `agent_sli` | `runtime/agent_sli.py` (435) | `AgentSliCollector`, `SliResult`, `TaskRecord` | Medium theoretically; no data source today | **Delete** | Rebuild on real telemetry only if demanded later |
| 5 | `circuit_breaker` | `runtime/agent_circuit_breaker.py` (305) | `SemanticCircuitBreaker`, `CbConfig`, `CbState` | Medium | **Delete** | `LoopDetector` already covers repetition; avoid duplicate concept |
| 6 | `durable_executor` | `runtime/durable.py` (443) | `DurableExecutor`, `DurableWorkflow`, `DurableStep`, `StepStatus` | High (resume for `plan`/`saga`) | **Delete now; Phase 4 candidate** | Restore from git and wire to `aizee plan run --resume` only if users adopt `plan` |
| 7 | `llm_attestor` | `runtime/llm_attestation.py` (511) | `AttestationStatement`, `AttestationEnvelope`, `PrivacyMode` | Low | **Delete** | Existing HMAC audit chain covers integrity |
| 8 | `blast_radius` | `runtime/blast_radius.py` (526) | `BlastRadiusGraph`, `BlastNode`, `BlastEdge`, `NodeType` | Medium (AI supply-chain CVE graph) | **Delete now; Phase 4 candidate** | Needs CVE↔package data source; integrate into security scan report later if cheap |
| 9 | `model_router` | `runtime/model_router.py` (314) | `ModelRouter` | Low | **Delete** | aiZee does not execute LLM calls; out of scope |
| 10 | `fairness_detector` | `runtime/fairness_detector.py` (404) | `FairnessDetector` | Low | **Delete** | Out of scope for code governance |
| 11 | `laravel_policy_linter` | `runtime/laravel_policy_linter.py` (247) | `LaravelPolicyLinter` | High for Laravel audience | **Delete now; Phase 4 "Laravel pack"** | Reintroduce the four Laravel modules together as one coherent feature with auto-detection (`composer.json` / `artisan` / `filament/filament` in lockfile) |
| 12 | `filament_access_auditor` | `runtime/filament_access_auditor.py` (232) | `FilamentAccessAuditor` | High for Filament audience | **Delete now; Phase 4 "Laravel pack"** | Same feature pack |
| 13 | `db_migration_safety` | `runtime/db_migration_safety.py` (251) | `MigrationSafetyChecker` | High for Laravel audience | **Delete now; Phase 4 "Laravel pack"** | Same feature pack |
| 14 | `blade_template_linter` | `runtime/blade_template_linter.py` (239) | `BladeTemplateLinter` | Medium for Laravel audience | **Delete now; Phase 4 "Laravel pack"** | Same feature pack |

**Systemic enforcement (mandatory part of T0.4):**

1. Remove eager construction/attributes/builders for all 14 from `runtime/kernel.py`; wire the two kept services to real callers.
2. Empty `CONSTRUCTED_ONLY_SERVICES = ()` and make `doctor` warn/fail when it is non-empty; add a test asserting every kernel service has a production caller (or is a documented lazy facade with a wired path).
3. Delete the 12 removed/deferred modules and their tests in the same PR series. Keeping 100% branch coverage is achieved by removing code and its tests together.
4. Remove their rows from `status()` output and any docs/skills references.

**Acceptance criteria:** `CONSTRUCTED_ONLY_SERVICES == ()`; no `"lazy"` placeholder entries in kernel status for unwired services; `doctor` shows no "no callers" services; test guards against regression; coverage stays 100.00%.

### 3.3 Vendored skills licensing — findings and remediation decision

**Measured scan results:**

| Finding | Detail |
|---|---|
| Skill directories under `skills/` | 307 directories (+ 66 flat `.md` skills = 373 canonical; `aizee status` shows 374 because of one gitignored local skill) |
| With any license information | 102 directories |
| Without any license information | 205 directories (presumed original MIT content, but undocumented) |
| Anthropic-derived with Apache-2.0 `LICENSE.txt` | 6: `skills/algorithmic-art`, `skills/brand-guidelines`, `skills/canvas-design`, `skills/frontend-design`, `skills/slack-gif-creator`, `skills/theme-factory` — compliant, keep license files |
| **Redistribution-prohibited license files tracked in git** | `skills/scientific-toolkit/references/scientific-skills/pdf/LICENSE.txt` and `.../xlsx/LICENSE.txt`: "© 2025 Anthropic, PBC. All rights reserved." followed by terms prohibiting retention outside services, reproduction, derivative works, distribution, sublicensing, transfer, sale |
| `scientific-skills` subtree | 21 sub-skill directories (`astropy`, `citation-management`, `exploratory-data-analysis`, `literature-review`, `matlab`, `matplotlib`, `networkx`, `paper-lookup`, `pdf`, `pymatgen`, `pymoo`, `qutip`, `scientific-visualization`, `scikit-learn`, `seaborn`, `simpy`, `statistical-analysis`, `statsmodels`, `sympy`, `timesfm-forecasting`, `xlsx`); only `pdf` and `xlsx` have a `LICENSE.txt` — the other 19 have no provenance |
| `scientific-toolkit` overall | 241 tracked files; `LICENSE.upstream` (MIT © 2026 zLanqing) belongs to the wrapper project, not the reference materials |
| CC-BY audio assets | `skills/directing-stickman-videos/assets/b-audio-library/catalog.json` lists 890 assets: 825 CC0-1.0, 59 CC-BY-4.0, 6 CC-BY-3.0 (65 require attribution). Skill itself has `LICENSE-UPSTREAM` (MIT). 581 tracked files in that skill including fonts (e.g. `Anton-0.ttf`, `Instrument-Sans-1.ttf`) |
| GPL/AGPL regex matches | 20 files; all appear to be prose mentions inside SKILL.md guidance or npm package metadata in `skills/directing-stickman-videos/package-lock.json`; no GPL-licensed code identified. Quick verification still required |
| Flat skills with upstream attribution but no license field | 8: `agentic-code-review`, `cli-first-access`, `defi-evm-security`, `e2e-testing-playwright`, `fsharp-patterns`, `network-diagnostics`, `perl-patterns`, `rails-patterns` ("Adopted from affaan-m/ECC...") — verify upstream license and record it |
| Other | `skills/archify` declares Apache-2.0 with `LICENSE`, `LICENSE-MIT`, `NOTICE`, `THIRD_PARTY_NOTICES.md` — compliant |

**Significance:** the public GitHub repo and the published wheel both ship `skills/` (the wheel embeds `_osroot.tar.gz` built from `skills/`). Tracking redistribution-prohibited text is a real legal/trust risk for public distribution, regardless of the repo's own MIT license.

**Remediation decision:**

1. **Remove the entire `skills/scientific-toolkit/references/scientific-skills/` tree** (or, only if each of the 21 subdirectories can be proven individually, keep only compliant ones with recorded licenses). Default: delete the whole `references/scientific-skills/` directory; keep the wrapper `SKILL.md` only after checking it contains no restricted excerpts.
2. **Create a provenance registry** (`skills/PROVENANCE.json` or frontmatter fields `license`, `source`, `adapted_from`, `notice`) for all 373 skills. Default for original work: MIT. Six Anthropic skills: Apache-2.0. Adapted skills: upstream URL + verified license.
3. **Add attribution file(s)** for CC-BY audio assets inside `directing-stickman-videos` (and root `THIRD_PARTY_NOTICES.md`); include font licenses (verify OFL/other). If the heavy binary assets are not essential to the skill's function, consider excluding them from the shipped bundle as part of T1.1.
4. **Add gate script** `scripts/check_skill_licenses.py` (wired into CI and `sync_docs`):
   - Fail if any LICENSE/COPYING file under `skills/` matches redistribution-prohibited patterns (e.g. `may not: ... Distribute`, `NonCommercial`, `All rights reserved` combined with distribution restrictions).
   - Fail if a skill declared as adapted/vendored lacks `license` and `source`.
   - Fail if a LICENSE file exists without an entry in `THIRD_PARTY_NOTICES.md`.
   - Report (not fail) skills without explicit provenance until the registry backfill completes.
5. **After deletions/edits:** run `python aizee_cli.py --root . skill lock-update`, `skill lock-check`, `scripts/validate-globals.py`, `scripts/validate-workflows.py`, `scripts/sync_docs.py --check`, and rebuild `runtime/_osroot.tar.gz`; grep docs/workflows/skills for references to removed paths.

**Acceptance criteria:** zero redistribution-prohibited license files tracked or bundled; 100% of vendored/adapted skills carry license + source metadata; CC-BY attribution present; license gate green in CI; bundle rebuilt and scanned.

### 3.4 Dashboard accessibility — test results

**Method:** started `dashboard/server.py` on port 29265 (with `AIZEE_ROOT=E:\server\.ai`), loaded `http://127.0.0.1:29265/` over HTTP (21,598 bytes HTML), and performed static analysis of HTML/JS/CSS plus arithmetic WCAG contrast computation. **Not yet tested:** live browser keyboard walkthrough and real screen-reader behavior — these are explicitly part of Phase 2 acceptance.

| ID | Finding | Measurement | Severity |
|---|---|---|---|
| A1 | 12 form controls have no programmatically associated label; they rely on placeholders/visual context | 0 `<label for>` elements for 12 controls: `memory-query` (input), `memory-kind` (select), `policy-action` (input), `policy-args` (textarea), `workflow-select` (select), `workflow-context` (textarea), `saga-id` (input), `saga-steps` (textarea), `saga-context` (textarea), `chat-message` (input), `telemetry-type` (select), `command-input` (input) | High |
| A2 | Icon buttons lack accessible names | 22 `<button>` elements, only 2 have `aria-label` or `title` | High |
| A3 | Dynamic updates (command output, chat, telemetry, saga results) are not announced; no ARIA state at all | HTML: 0 `aria-*`, 0 `role=`, 0 `tabindex`. JS: 0 `aria-*`, 0 `role=`, 0 `tabIndex`, 0 `setAttribute`-based ARIA; 0 `aria-live` | High |
| A4 | Light theme contrast failures for normal text (WCAG AA requires 4.5:1) | `--c-primary #0891b2` on `#f6f7f9` = **3.43**; `--c-success #059669` = **3.52**; `--c-warning #d97706` = **2.97**; muted/faint `#9ca3af` on `#f6f7f9` = **2.37**; white on primary `#ffffff/#0891b2` = **3.68** | Medium-High |
| A5 | Dark theme faint text below AA | `--c-text-faint #6b7280` on `#08090d` = **4.12** (passing dark pairs: text 17.44, muted 7.84, primary 11.01, danger 7.19, success 10.35, warning 11.92, on-primary 11.01) | Medium |
| A6 | No visible focus-visible styling system | CSS: 0 `:focus-visible` rules, 5 `:focus` rules | Medium |
| A7 | Motion preference ignored | CSS: 0 `prefers-reduced-motion` rules (2 `prefers-color-scheme` rules exist) | Medium |
| A8 | `<canvas>` chart has no text/table alternative | 1 `<canvas>` element; 0 `<table>` elements in HTML | Medium |
| A9 | No skip link; heading order starts with h2 before h1 | 0 skip links; headings in order: h2 "aiZee", h1 "Overview", then eight h3 sections; 0 `tabindex` attributes | Medium |
| A10 | Tabs/sidebar lack selected/expanded/current state | 0 `aria-current`, `aria-selected`, `aria-expanded`, `aria-pressed` | Medium |

**Positive baseline:** `<html lang="en">` present; landmarks present (`aside`, `nav`, `main`, `header`, `aside`); logo image has `alt="aiZee"`; XSS hygiene: 98 `escapeHtml` calls vs 85 `innerHTML` uses; dark theme mostly strong (>7:1); keyboard hooks exist (2 `keydown`, 3 `keyup` listeners; 1 `focus()` call).

**Remediation decision:** treat dashboard accessibility as a **Phase 2 release gate** (WCAG 2.2 AA target with automated axe gate + manual keyboard checklist + measured contrast re-check). Full task breakdown in §5.3.

---

## 4. Planning Principles and Scope Boundaries

### 4.1 Principles

1. **Trust before surface.** No new features, skills, CLI commands, or MCP tools until Phase 2 gates are green.
2. **No unwired code in the kernel.** Wire-or-delete; constructed-only services are treated as defects.
3. **Generated truth, not hand-maintained counts.** If a number/path can drift, generate it and gate it in CI.
4. **Every task has evidence-based acceptance criteria.** A task is done only when the listed command/check passes.
5. **Small, reversible PRs.** Especially for refactors with 100% coverage as the safety net.
6. **Solo-maintainer realism.** Estimates are in working days for one developer; phases can overlap where independent.
7. **Preserve repository rules:** work only in the aiZee root (`E:\server\.ai`), never edit the sibling deployment mirror, no `git add .`, no commits/pushes without owner approval, `check-docs` + validators after docs changes, FAST test tier during iteration, full suite before declaring done.

### 4.2 In scope

- Correctness/trust debt closure (CI, docs truth, service resolution, license remediation, scan signal).
- Public distribution (PyPI, install matrix, first-run experience, documentation, repo hygiene).
- Dashboard accessibility to WCAG 2.2 AA.
- Code health for contribution (CLI split, exception/clock hygiene, verification gaps).
- Conditional, feedback-driven features (Phase 4) and public launch (Phase 5).

### 4.3 Out of scope (explicit non-goals)

- No SaaS, cloud requirement, multi-user tenancy, billing, or enterprise admin features.
- No Docker dependency in the core path (optional extras remain optional).
- No new skills/workflows during Phases 0–2.
- No big-bang rewrite of kernel/managers; only bounded refactors.
- No paid infrastructure; free-first tooling only.
- No accessibility-focusing dark/light redesign beyond WCAG fixes and token corrections.
- No sweeping `Any` removal campaign (mypy strict already passes; note 154 runtime files import `Any` as observation only).

---

## 5. Phase Plans

Task IDs map to the order below. Estimates are working days (wd) for one maintainer, including tests and docs for that task.

### Phase 0 — Trust & Truth Hardening (8–12 wd) — blocking for anything public

#### T0.1 — Multi-OS PR CI + clean-install smoke (2–3 wd)

- **Problems:** PR CI is Ubuntu-only; Windows/macOS breakages only surface at tag time via `release.yml`; platform-specific code paths exist in `runtime/audit.py` (`icacls`), launchers (`.bat`, PowerShell), and tests gated by platform (`SIGALRM`).
- **Solution:**
  - Restructure PR CI:
    - Job `static` (Ubuntu): `ruff check .`, the unified mypy target list, doc/license/globals/workflow gates.
    - Job `test-fast` matrix: `os: [ubuntu-latest, windows-latest, macos-latest]` × `python: ["3.10", "3.13"]`, running the fast tier (`python aizee_cli.py --root . test`, no coverage) with `fail-fast: false`.
    - Job `full` (coverage): keep on Ubuntu for PRs (existing `test --full`), and add scheduled/nightly or `main`-push Windows full-suite run so platform failures are caught before tagging. `release.yml` continues to run full validation on `windows-latest` at tag time.
    - Job `install-smoke`: `python -m build` → install the wheel into a fresh venv on Ubuntu/Windows/macOS → run `aizee --version`, `aizee status`, `aizee doctor --json`. Use `shell: pwsh` for Windows steps.
  - Fix whatever real cross-platform failures the new matrix exposes (expect path separators, encoding, CRLF, subprocess invocation, shell assumptions).
  - Add `build` to dev dependencies for local wheel builds.
- **Acceptance:** PR checks green on all three OSes; fast tier runs on 3.10 and 3.13; full coverage job remains at 100.00%; `install-smoke` green on all three OSes; any platform fixes covered by tests.
- **Risks/notes:** keep total PR time reasonable by limiting the Python matrix for test-fast to boundary versions only; coverage requirement stays enforced on the designated full job.

#### T0.2 — Make `doctor` tell the truth about versions (0.5 wd)

- **Problem:** `runtime/doctor.py:206-210` reads `.aizee-version` but never compares it to the running package version; locally it reports ok while the stamp says 6.5.0 and the package is 6.21.0.
- **Solution:** compare `importlib.metadata.version("aizee")` (fallback `config.VERSION` when not installed) against `.aizee-version`; on mismatch emit a warning ("stale version stamp: run `aizee sync` or `aizee bootstrap` to refresh"), and make `doctor --strict` (or an equivalent flag) return non-zero. Have the stamp-writing command refresh it. Add unit tests for equal / stale / missing stamp cases.
- **Acceptance:** local state produces a visible warning; `--strict` exits non-zero; unit tests cover all cases.

#### T0.3 — Auto-generated docs + drift gates (2 wd)

- **Problems:** `aizee_mcp/API.md` (v5.7.1, 35 documented tools) drifts from the registry; `spec.md` counts are stale; `Memory.md` exceeds its own 15 KB cap; `DEPLOYMENT.md` Python requirement contradicts `pyproject.toml`; 10 workflow warnings reference missing modules.
- **Solution:**
  1. **MCP API generator:** `scripts/gen_mcp_api.py` introspects registered FastMCP tools (name, module/group, default enabled/disabled state, signature/parameters, docstring) and writes `aizee_mcp/API.md`. Include `--check` mode that fails when the file is out of date. Add to CI.
  2. **Counts block:** wrap derived counts in `spec.md` and README with markers (`<!-- counts:start --> ... <!-- counts:end -->`); `scripts/sync_docs.py` rewrites them from measured reality (mypy target list length, registered test cases, runtime module count, tracked skills, numbered workflows, tech-stack docs) and supports `--check` in CI.
  3. **Memory cap:** extend `sync_docs.py` (or a small helper) to rotate overflow entries older than the cap into `Memory-archive.md`; fail check when `Memory.md` > 15 KB. Update `workflows/17-memory-sync.md` accordingly.
  4. **Single source for mypy targets:** the target list is duplicated across `validate.yml`, `ci.yml`, `release.yml`, `runtime/ci.py`, and `eval/harness.py`; centralize it (e.g. `scripts/quality_targets.py` exporting `MYPY_TARGETS`) and have all consumers import/read it. Keep behavior identical.
  5. **Fix stale docs/warnings:** correct `DEPLOYMENT.md` Python minimum to `>=3.10` (or raise `requires-python` deliberately — recommendation: keep 3.10 and fix the doc); reconcile skill count wording (373 tracked vs 374 with gitignored local skill); resolve or annotate the 10 workflow target-state warnings so `validate-workflows` is clean (or warnings are explicitly documented as planned modules).
- **Acceptance:** CI fails when `API.md` or counts drift; `API.md` covers 100% of registered tools; `Memory.md` ≤ 15 KB with rotation in place; one mypy source of truth; `validate-workflows` 0 warnings (or documented allowlist).

#### T0.4 — Resolve the 14 constructed-only services + locking the architectural rule (2–3 wd)

- **Problem:** 14 services (5,335 combined LOC) are constructed inside Kernel but have no production caller; `status()` reports placeholders like `"lazy"`.
- **Solution:** execute the decision table in §3.2:
  - Wire `budget_advanced` (minimal: forecast + throttle tier in `aizee budget forecast`) and `ui_a11y_checker` (`aizee ui a11y <path>`, used in Phase 2 gate).
  - Delete the 12 other modules, their tests, and kernel wiring/status entries.
  - Empty `CONSTRUCTED_ONLY_SERVICES`; make `doctor` fail/warn if it becomes non-empty; add a regression test asserting no constructed-only services exist and every kernel service attribute has a production reference.
  - Update `docs/audit` references only if part of tracked docs; ensure `validate-globals`/`sync_docs` stay green.
- **Acceptance:** `CONSTRUCTED_ONLY_SERVICES == ()`; no "lazy/no callers" lines in `doctor`/`status`; new tests pass; 100.00% coverage maintained; both wired services have CLI tests + docs entries.
- **Risks/notes:** deletion reduces LOC and tests; verify no hidden imports remain (`rg` for module names across `runtime/`, `aizee_mcp/`, `dashboard/`, `scripts/`, tests).

#### T0.5 — License remediation + provenance gate (2–3 wd)

- **Problem:** see §3.3; two Anthropic proprietary license files are tracked and bundled; 205 skill dirs have no explicit license; 65 CC-BY audio assets need attribution; 8 flat skills have upstream attribution without license metadata.
- **Solution:** follow the five remediation steps in §3.3:
  1. Delete `skills/scientific-toolkit/references/scientific-skills/` (default) — or keep only individually verified subdirectories.
  2. Backfill provenance registry (`skills/PROVENANCE.json` generated script + reviewed) for all skills.
  3. Add CC-BY attribution + font license notices for `directing-stickman-videos`; root `THIRD_PARTY_NOTICES.md`.
  4. Add `scripts/check_skill_licenses.py` gate (patterns, missing provenance for vendored, notices coverage) and wire into CI.
  5. Run `skill lock-update`, validators, `sync_docs`, rebuild `_osroot.tar.gz`; grep for dangling references to removed files.
- **Acceptance:** no redistribution-prohibited files in git or bundle; every vendored skill has license+source; CC-BY attributed; gate green in CI; skill lock check green; globals/workflows validators green; bundle rebuilt.

#### T0.6 — Security scan signal isolation (1 wd)

- **Problem:** self-scan reports 459 high / 14,550 medium dominated by vendored `skills/` and `.agents/`, so it cannot serve as a meaningful gate; core code has 0 high and 0 secrets.
- **Solution:** extend `_SKIP_DIRS` in `runtime/security_scanner.py` to skip vendored content by default (`skills/`, `.agents/`, `.claude/`, `_bmad*`, `references/`, `design-db/`) and add `--include-vendored` for opt-in. Skill content remains covered by the dedicated `aizee skill scan` command (`sp_skill.add_parser("scan", ...)` in `aizee_cli.py:4429`). Update scanner tests and docs; add CI gate failing on any high finding in project code.
- **Acceptance:** `aizee security scan .` on the repo reports 0 high in core code; `--include-vendored` reproduces full-repo scan; docs explain the split between project scan and skill scan; CI gate green.

#### T0.7 — Housekeeping (0.5 wd)

- Ensure `.gitignore` covers `dist/`, `.coverage.*`, local scan artifacts; document removal of stale local artifacts (not tracked).
- Confirm ownership of the pre-existing uncommitted edits (`pyproject.toml`, `tech-stack/pytest-9.md`) before starting; include deliberately in the relevant PR or revert with owner approval.
- Quick review of `CHANGELOG.md` headers for consistency with upcoming v7.0.0.

---

### Phase 1 — Public Distribution & First-Run Experience (6–9 wd)

#### T1.1 — PyPI distribution + install matrix (2–3 wd)

- **Problem:** `release.yml` publishes Docker images to GHCR only; there is no PyPI publishing job. Public users need `pip install`/`pipx`/`uvx`.
- **Solution:**
  - Verify name availability for `aizee` on PyPI; if unavailable, pick a distribution name and keep the CLI command `aizee` (document clearly in README).
  - Complete `pyproject.toml` metadata: license expression, classifiers, project URLs, keywords, long description validation.
  - Add `python -m build` (sdist + wheel) and a tag-gated PyPI publish job using Trusted Publishing (`pypa/gh-action-pypi-publish` pinned by SHA, protected environment `pypi`, `id-token: write` scoped to that job only, run only on `v*` tags after validation).
  - Testing path: first publish to TestPyPI or run `pip install` of the built wheel in the `install-smoke` matrix. Verify `pipx install aizee`, `uvx aizee` where available.
  - Wheel content/size: current wheel ~8.1 MB (embedding 22.9 MB `_osroot.tar.gz`). Measure install time and first run. If needed, trim non-essential binary assets from the bundle (e.g. audio/fonts under `directing-stickman-videos`) through the build script's file filter; do not split into multiple packages unless measurements justify it.
  - First-run: ensure `aizee bootstrap`/init flow initializes memory/policy dirs and prints a 3-step quickstart. Add an end-to-end smoke documented in `docs/`.
- **Acceptance:** built sdist+wheel install and run on Ubuntu/Windows/macOS clean environments; `aizee doctor` ready (optional deps missing is fine); install-to-first-governed-action < 5 minutes; release workflow publishes version matching tag.

#### T1.2 — README/landing repositioning + repo hygiene (2–3 wd)

- **Problem:** Public first impression is jargon-heavy ("sovereign AI engineering control plane"); repo lacks contributor-facing hygiene docs; no clear "what it is / what it's not" framing.
- **Solution:**
  - Rewrite README top: plain-language value proposition, "What it is / What it is not", 60-second quickstart for PowerShell and Linux/macOS, MCP setup snippets for Claude/Cursor/Codex/OpenCode, dashboard screenshot/GIF, trust signals (test count, 100% coverage, license, security scan, doctor), link to docs map.
  - Use the positioning drafts from §3.1; keep `README-AR.md` parity with `README.md` (check via `aizee check-docs` README parity gate).
  - Add repository hygiene files: `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `SUPPORT.md`, issue templates (bug/feature), a short public roadmap, `good first issue` labels; verify GitHub description/topics.
  - Keep `CHANGELOG.md` (Keep a Changelog style).
- **Acceptance:** a fresh user reaches first governed action from README without asking questions (dry-run tested on clean Windows + Linux); README parity check green; hygiene files present.

#### T1.3 — Security model & privacy documentation (1 wd)

- **Problem:** Public users need to understand the local trust boundary and what aiZee does/doesn't protect against.
- **Solution:**
  - Write `docs/SECURITY_MODEL.md`: default dashboard bind (verify default is loopback `127.0.0.1`; add a test asserting it), token auth, CORS, rate limiting, per-tool RBAC for MCP, HMAC audit chain, `AIZEE_SECURITY_STRICT` fail-closed behavior, local-only data storage.
  - Explicit "does not protect against" list: malicious/injected skill content, untrusted MCP servers, attackers with OS-level access, model mistakes outside policy coverage.
  - Privacy statement: no telemetry leaves the machine by default; dashboard data stays local.
- **Acceptance:** document published and linked from README/SECURITY.md; loopback-binding test exists.

---

### Phase 2 — Dashboard Accessibility to WCAG 2.2 AA (4–6 wd; may overlap Phase 1)

**Scope:** `dashboard/index.html`, `dashboard/app.js`, `dashboard/index.css`, and server-rendered behavior of `dashboard/server.py`. **Target:** WCAG 2.2 AA (0 axe-core serious/critical violations + manual keyboard and screen-reader checklist + verified contrast).

#### T2.1 — Semantics, names, and structure (1.5 wd)

- Associate every one of the 12 controls with a `<label for>` (visible where possible; `aria-label` only if the design forbids visible labels).
- Give every button an accessible name: audit all 22 buttons; add `aria-label` (with visible tooltip/title where appropriate) to icon-only buttons.
- Navigation/tabs: add `aria-current="page"` for active nav item or `aria-selected`/`aria-pressed` depending on widget pattern; ensure state changes update the attribute.
- Add a "Skip to main content" link as first focusable element; fix heading order so each view has one `<h1>` first (turn the sidebar brand "aiZee" from heading into a non-heading link/label; keep h2 "Overview" or demote appropriately).
- Add `lang` correctness check (currently `lang="en"` — fine).
- **Acceptance:** zero unnamed interactive controls; logical heading outline per view; skip link works; automated static check in `ui_a11y_checker` covers these.

#### T2.2 — Contrast, focus visibility, reduced motion (1.5 wd)

- Fix light theme tokens so all text/background pairs meet 4.5:1 (normal text) / 3:1 (large text and UI components). Starting points requiring arithmetic verification after change:
  - `--c-primary`: darken from `#0891b2` (e.g. toward `#0e7490` range) or use dark text on primary; buttons' label contrast must pass.
  - `--c-success` (`#059669`), `--c-warning` (`#d97706`): darken to AA-passing values.
  - Muted/faint in light theme (`#9ca3af` → darker, e.g. `#4b5563`/`#6b7280` range verified).
- Fix dark theme `--c-text-faint` (`#6b7280` → value ≥ 4.5:1 on `#08090d`, e.g. `#9ca3af`).
- Add consistent `:focus-visible` styles (ring/outline ≥3:1 against adjacent colors) for all interactive elements; never remove outlines without replacement.
- Add `@media (prefers-reduced-motion: reduce)` to disable transitions/animations (charts, toasts, pulsing status, etc.).
- Re-run arithmetic contrast verification (same method as baseline) on final hex values.
- **Acceptance:** every text/background pair ≥4.5:1 normal / ≥3:1 large in both themes; focus ring visible on all controls; reduced-motion honored; no contrast regressions in automated gate.

#### T2.3 — Dynamic content announcements & keyboard behavior (1.5 wd)

- Add live regions (`aria-live="polite"` / concise `role="status"`) for command output, chat messages, saga output, telemetry tables; use `aria-busy` during loading; avoid announcing rapid streaming bursts aggressively.
- Canvas chart: add `role="img"` + `aria-label` and an accessible text/table alternative (hidden table or visually-hidden summary) — currently 1 canvas, 0 tables.
- Keyboard walkthrough and fixes: all click handlers are native `<button>`/`<a>`; modal/menu dialogs close on `Escape`, manage focus on open/close (return focus to trigger); ensure no keyboard traps; verify Tab order across sidebar, forms, command input.
- Confirm clickable elements don't rely on hover-only affordances.
- **Acceptance:** keyboard-only session completes all primary workflows (run workflow, run saga, memory search, policy test, chat, telemetry refresh, command input); live updates announced in browser test; no keyboard traps.

#### T2.4 — Automated accessibility gate (1 wd)

- Add CI job (Node only in CI, not a runtime dependency, not shipped in wheel): Playwright + pinned `@axe-core/playwright`, start dashboard locally, fail on `serious`/`critical` violations; include dark and light themes and primary views if reachable.
- Add manual WCAG 2.2 AA checklist in `docs/dashboard-accessibility.md` covering keyboard path, screen-reader sanity check, zoom/reflow, 2.2-specific criteria (target size 24px, focus not obscured, consistent help, redundant entry, accessible authentication where applicable).
- **Acceptance:** gate green with 0 serious/critical; checklist executed and signed in the doc; job wired to PR workflow.

#### T2.5 — Wire `ui_a11y_checker` into CLI + fast gate (0.5 wd)

- Add `aizee ui a11y <path>` command using `runtime/ui_a11y_checker.py` (`A11yChecker`); run it in tests/CI on `dashboard/index.html` as a fast static regression check. This completes the "wire" requirement for the kept service from §3.2.
- **Acceptance:** command works on the dashboard file and returns non-zero on seeded violations (add fixture tests); wired into CI.

---

### Phase 3 — Code Health & Contributor Readiness (8–12 wd)

#### T3.1 — Split `aizee_cli.py` (4,168 lines) into a `cli/` package (5–7 wd)

- **Problem:** a single 4,168-line CLI file is the biggest contributor barrier and review bottleneck.
- **Solution:**
  - Create package `cli/` with `cli/__init__.py` exporting `main`, `cli/parser.py`, `cli/console.py`, and `cli/commands/<area>.py` (areas: core, security, skills, memory, governance/budget, planning/saga, daemon/dashboard, integrations/LinkedIn/etc.). Keep `aizee_cli.py` as a ~10-line shim (`from cli import main`; `if __name__ == "__main__": raise SystemExit(main())`), preserving `python aizee_cli.py`, the `aizee = aizee_cli:main` console script, and all existing test patch targets where feasible.
  - Move in 5–8 small PRs, one command group per PR, with **zero behavior change**; rely on 100% coverage as characterization safety net. After each slice, run fast tier locally, full suite before merge.
  - Update the unified mypy target list (from T0.3) to include `cli/`.
  - Add `scripts/check_sizes.py` (hard fail >1200 lines, warning >600, allowlist for existing files that shrinks over time) as a ratchet.
- **Acceptance:** `aizee_cli.py` < 50 lines; every file under `cli/` < 600 lines; behavior and test coverage unchanged; entry point and `python -m`/script invocation verified on all three OSes via CI.
- **Risks:** tests may monkeypatch names in `aizee_cli.py`; keep re-exports or update tests carefully in the same PR; avoid circular imports between command modules.

#### T3.2 — Exception and clock hygiene (3–4 wd)

- **Exceptions (149 `except Exception`; 143 log/raise, 6 pass-only):**
  - Add `scripts/check_except_hygiene.py` gate: every `except Exception` / `except BaseException` handler must (a) log, (b) re-raise (optionally wrapped), or (c) carry an explicit inline marker `# best-effort: <reason>`. Document policy in `CONTRIBUTING.md`.
  - Annotate the 6 intentional pass-only handlers with reasons (e.g. `runtime/prefetch.py:134` speculation must never crash worker; `tunnel_manager.py:63` audit logging must not break primary operation) or narrow them to specific exception types where appropriate.
  - Narrow broad handlers where low-risk and covered by tests; do not touch fail-closed security paths without dedicated tests.
- **Clock usage (48 `time.time()` occurrences):**
  - Replace elapsed-time, timeout-deadline, and rate-limit-window measurements with `time.monotonic()`.
  - Keep wall clock (`time.time()`) for persisted timestamps (audit records, log timestamps, TTLs persisted across restarts).
  - Add tests using monkeypatched clocks where needed.
- **Acceptance:** gate scripts green and wired into CI; documented policy; no known duration measurement using wall clock.

#### T3.3 — Close verification gaps: restore drill + performance baseline (2–3 wd)

- **Restore drill:** scripted/automated test that backs up the memory database (using existing backup path), restores into a temp directory, runs `PRAGMA integrity_check`, executes an FTS5 query and vector count, and asserts expected counts. Document runbook steps and result in `docs/OPERATIONS.md`.
- **Performance baseline:** add `scripts/bench.py` (or equivalent) measuring: cold start `aizee --version` / `aizee status`, kernel construction, `memory ingest` on a representative sample, MCP `tools/list` + one tool call over stdio, dashboard HTML response time. Record baseline in `docs/benchmarks.md`; define budgets relative to baseline (±20%) rather than inventing numbers; run before each public release.
- **Acceptance:** restore test green in CI; benchmark numbers committed to docs; release checklist references the benchmark.

---

### Phase 4 — Post-Feedback Features (conditional; 5–10 wd)

**Precondition:** at least 2–4 weeks after public launch/beta with real usage feedback; no candidate starts before Phase 2 is done.

| Candidate | Value | Effort | Decision gate |
|---|---|---|---|
| Laravel/Filament audit pack (restore the 4 modules: `laravel_policy_linter`, `filament_access_auditor`, `db_migration_safety`, `blade_template_linter`; auto-detect Laravel/Filament projects via `composer.json`/`artisan`/`filament/filament`; surface via `aizee security scan` or a dedicated command) | Strong differentiator for Arabic freelance / Laravel audience | 3–5 wd | 3+ requests or clear community interest |
| Durable plan resume (`aizee plan run --resume` restoring `runtime/durable.py`) | Resilient multi-step orchestration | 2–4 wd | Real users adopting `plan run` and hitting resumability needs |
| Budget forecast/throttle expansion (beyond the minimal Phase 0 wiring) | Deeper cost control | 1–2 wd | Real usage of budget flows |
| Blast-radius CVE graph in security report (restore `runtime/blast_radius.py`) | Supply-chain story | 2–3 wd | Cheap CVE↔package data source available |
| MCP tool presets ("essential" default set vs "all") | Less confusion + lower agent token overhead | 1–2 wd | Complaints about tool count/agent overwhelm |

**Rule:** each candidate must pass the "scream test" — a 1-minute demo, one page of docs, and measurable usage — or be dropped after 4 weeks.

---

### Phase 5 — Public Launch & Go-to-Market (3–5 wd)

1. **Release `v7.0.0`:** semver major because services were removed, CLI was restructured internally, and bundled skill content changed. Include migration notes in `CHANGELOG.md` / release notes.
2. **Pre-tag checklist:** Phases 0–2 gates green; full test suite 100% coverage; install smoke on 3 OSes; `doctor` ready; PyPI project verified; README rendered correctly on PyPI; no redistribution-prohibited content in repo or wheel.
3. **Launch assets:** 2-minute demo video/GIF (problem → blocked unauthorized action → audit trail), English + Arabic write-up, prepared posts for LinkedIn/X, Product Hunt/HN readiness, targeted community posts (MCP, Laravel, AI coding tools).
4. **Owner personal-brand angle:** "How I stop my AI coding agent from running risky commands or exceeding budget — locally, with an audit trail" using real `aizee audit` output.
5. **Feedback loop:** weekly issue triage, `good first issue` labeling, fix install bugs within 48 hours, public roadmap updates.

**Acceptance:** no P0 bugs for two weeks post-launch; install failures reported <5%; launch content published and linked from README.

---

## 6. Timeline, Dependencies, and Critical Path

| Phase | Estimate (wd) | Depends on | Exit gate (summary) |
|---|---|---|---|
| 0 — Trust & Truth | 8–12 | — | 3-OS CI green, 0 constructed-only, license gate, generated docs + drift gates, clean core scan |
| 1 — Public Distribution | 6–9 | 0 | Wheel published/install-tested on 3 OSes, new README + first-run <5 min, security model doc |
| 2 — Accessibility | 4–6 (may overlap 0/1) | starts with 0.4 for `ui_a11y_checker` | 0 axe serious/critical, keyboard + SR pass, contrast ≥4.5 verified, `ui_a11y_checker` wired |
| 3 — Code Health | 8–12 | 0 (CLI split benefits from T0.3) | CLI split, exception/clock gates, restore drill, perf baseline |
| 4 — Features | 5–10 | feedback from launch | One or two validated candidates shipped with docs/demo |
| 5 — Launch | 3–5 | 0–2 (3 recommended) | v7.0.0 released + launch content + feedback loop |

**Milestones:**

- **M1 — Beta-ready (public beta possible):** end of Phase 0 (~8–12 wd). Internal/closed beta only if needed; not a general launch because first-run/PyPI/accessibility not done.
- **M2 — Public launch ready:** Phases 0 + 1 + 2 (~18–27 wd).
- **M3 — Mature v7:** Phases 0–3 (~26–39 wd), launch v7.0.0; Phase 4 afterward based on usage.

**Critical path:** T0.1/T0.3 → T0.4/T0.5/T0.6 → T1.1 → Phase 2 (T2.1–T2.4) → Phase 5. T0.2, T3.x can run in parallel by the same maintainer only sequentially; order within Phase 0 has some flexibility (T0.4 and T0.5 are independent).

---

## 7. Definition of Done / Release Gates

A release is "public-ready" only when all boxes are checked:

- [ ] PR CI green on Ubuntu + Windows + macOS for fast-tier tests; full coverage job remains at **100.00%**; `install-smoke` passes on all three OSes.
- [ ] `CONSTRUCTED_ONLY_SERVICES == ()` and regression test enforced.
- [ ] `aizee_mcp/API.md` generated and covering 100% of registered tools; `spec.md` and README counts synchronized by `sync_docs`; `Memory.md` ≤ 15 KB.
- [ ] 100% of shipped skills have provenance/license metadata; zero redistribution-prohibited files in git or `_osroot.tar.gz`; CC-BY notices included; license gate green.
- [ ] `aizee security scan .` reports 0 high findings on core code; skill scanning separated into `aizee skill scan`.
- [ ] `aizee doctor` reports stale version stamps honestly; `validate-globals` and `validate-workflows` green (0 warnings or documented allowlist).
- [ ] Dashboard: 0 serious/critical axe violations; all 12 controls labelled; all buttons named; visible `:focus-visible`; reduced-motion respected; `aria-live` announcements; canvas alternative; skip link + heading order fixed; WCAG AA contrast verified in both themes; manual keyboard checklist passed; `aizee ui a11y` wired.
- [ ] Fresh install on clean Windows/Linux/macOS via `pip`/`pipx` works; README quickstart reaches first governed action in < 5 minutes.
- [ ] Restore drill automated test passes; performance baseline recorded in `docs/benchmarks.md`.
- [ ] `docs/SECURITY_MODEL.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, issue templates, and roadmap published.

---

## 8. Verification Commands (Evidence Commands per Gate)

```powershell
# Static gates
python -m ruff check .
python -m mypy runtime memory aizee_mcp aizee_cli.py config.py dashboard/server.py eval/harness.py eval/pipeline.py eval/reliability.py eval/redteam.py scripts/guard_invariants.py scripts/sync_docs.py

# Content and docs gates
python scripts/validate-globals.py
python scripts/validate-workflows.py
python scripts/sync_docs.py --check
python aizee_cli.py --root . check-docs

# Licensing and architecture gates (to be added by this plan)
python scripts/check_skill_licenses.py --check
python scripts/check_except_hygiene.py
python scripts/check_sizes.py
python scripts/gen_mcp_api.py --check

# Tests
python aizee_cli.py --root . test              # fast tier during iteration
python aizee_cli.py --root . test --full       # mandatory before done

# Health and security
python aizee_cli.py --root . doctor
python aizee_cli.py --root . security scan . --json

# Accessibility (new)
python aizee_cli.py --root . ui a11y dashboard/index.html
# CI-only Node job: Playwright + @axe-core/playwright (pinned) against local dashboard
```

---

## 9. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Scope creep from 373 skills / 100+ MCP tools | Plan never completes | Feature freeze through Phase 2; each candidate in Phase 4 needs an explicit gate |
| CLI split breaks imports/entry points/tests | Regressions or broken console script | Thin shim, small PR slices, 100% coverage, cross-OS CI smoke |
| Windows breakage discovered late | Bad first public impression | T0.1 + T1.1 smoke gates before launch; `release.yml` already validates Windows at tag time |
| Deletions (services, skills) break workflows/docs/validators | CI failures, dangling references | Run validators + `skill lock-update` + `sync_docs` + bundle rebuild in the same PR; grep references |
| PyPI package name unavailable | Launch delayed | Verify early in T1.1; have fallback distribution name while keeping `aizee` command |
| License issue remains in published artifact | Legal exposure / forced yank | T0.5 before any public release; automated gate prevents regressions |
| Marketing before readiness | Early users hit install/a11y bugs | Hard gate: no public launch before Phases 0–2 complete |
| Accessibility automated tooling noisy/flaky | Blocks CI unnecessarily | CI-only Node job, pinned version, fail only on serious/critical, manual checklist complements |
| Perf regression from large osroot bundle / new features | Slow install/startup | Measure in T1.1 and T3.3; record budgets; trim bundle only if measurements justify |
| Owner pre-existing uncommitted edits lost/confused | Unrelated diff mixed into PRs | Confirm ownership first (T0.7); include deliberately or revert with approval |

---

## 10. Open Questions for Reviewing Models

1. **Sequencing:** Is "Trust → Distribution → Accessibility → Code Health → Features → Launch" right, or should a public beta ship right after Phase 0 to gather feedback earlier?
2. **Service decisions:** Do you agree with deleting the 4 Laravel modules now and reintroducing them as a Phase 4 feature pack, versus keeping them now if Laravel developers are the primary go-to-market audience? Any service in the wire list you would move to delete or vice versa?
3. **License scope:** Delete the whole `skills/scientific-toolkit/references/scientific-skills/` tree (21 dirs), or attempt per-directory provenance verification for the 19 unlabeled dirs?
4. **CLI refactor shape:** Package `cli/` + thin `aizee_cli.py` shim (proposed) versus converting `aizee_cli.py` into a package `aizee_cli/` (would break `python aizee_cli.py` and require switching to `python -m aizee_cli`)?
5. **Accessibility tooling:** CI-only Node + Playwright + pinned `@axe-core/playwright` (proposed) versus a pure-Python alternative; should the target be full WCAG 2.2 AA or AA with documented exceptions (e.g. chart data)?
6. **Packaging:** Keep shipping all skills/assets in the wheel (~8 MB; 22.9 MB uncompressed bundle) versus excluding heavy audio/font assets or splitting an optional data package?
7. **Release semantics:** Is `v7.0.0` the right public launch version (given removed services and CLI restructure), or should the public launch ship as a `6.x` release after deprecations?
8. **Go-to-market focus:** Launch as a general "AI coding agent governance" tool first, or as a "Laravel/Filament + AI coding" tool first (narrower audience, easier differentiation for the owner's freelance positioning)?

---

## Appendix A — Baseline Evidence Log

- `python -m ruff check .` → exit 0, no output.
- `python -m mypy runtime memory aizee_mcp aizee_cli.py config.py dashboard/server.py eval/harness.py eval/pipeline.py eval/reliability.py eval/redteam.py scripts/guard_invariants.py scripts/sync_docs.py` → `Success: no issues found in 260 source files`.
- `python aizee_cli.py --root . test --full` → `9231 passed, 1 skipped`, coverage `100.00%`, `187.47s`.
- `python aizee_cli.py --root . doctor` → verdict `ready`; optional deps missing: `docker-daemon`, `docker-image-code2video`, `code2video-nim-proxy`, `llama-swap-server`.
- `python aizee_cli.py --root . security scan . --json` (summary) → `ok: true`, 0 blockers, 459 high / 14,550 medium total; core code 0 high, 0 secrets, 166 medium; ~99% of findings from vendored `skills/` and `.agents/`.
- `python scripts/validate-globals.py` → `Scanned=2353, Skipped=0, Errors=0, Warnings=1673, Healed=0`.
- `python scripts/validate-workflows.py` → `Workflow validation passed: 88 files, 75 numbered, 10 warning(s)`; examples: `runtime/cost_attribution.py` missing (skill `56-agent-sre-governance.md`), `runtime/agent_catalog.py` missing (skill `58-compliance-crosswalk.md`).
- `python scripts/sync_docs.py --check` → clean (`runtime=177, skills=373, workflows=75, tech-stack=291, tests=9028` expected counts).
- `git log -1 --format='%ad %h %s' --date=short -- aizee_mcp/API.md` → `2026-08-25 bec6a57 chore(release): bump version to 5.7.1 ...`.
- `aizee_mcp/API.md` heading count: 35 `####` tool headings.
- `Memory.md`: 35,408 bytes; internal cap line 7 (~15 KB); unresolved note at line 23 dated 2026-11-30.
- `docs/README.md` docs map read for placement of this plan.
- A11y HTTP fetch: `http://127.0.0.1:29265/` → 21,598 bytes HTML.
- Working tree note: `git status --porcelain` during review showed only the pre-existing uncommitted edits to `pyproject.toml` and `tech-stack/pytest-9.md`; temporary scratch files created during analysis were removed.

## Appendix B — Constructed-Only Services Detail

Listed in `runtime/kernel.py` `CONSTRUCTED_ONLY_SERVICES` (lines 83–90); attributes lines 620–639; builders lines 854–982; status output lines 1251–1266.

| Kernel name | Module | LOC | Status entry / note |
|---|---|---|---|
| `budget_advanced` | `runtime/budget_advanced.py` | 799 | Classes: `ThrottleTier`, `ThrottleConfig`, `BurnForecast`, `BurnForecaster`, `SpendAnomaly`; function `compute_throttle_tier`. Decision: wire minimal forecast surface. |
| `ui_a11y_checker` | `runtime/ui_a11y_checker.py` | 288 | Class: `A11yChecker`. Decision: wire CLI + dashboard gate. |
| `approval_sla` | `runtime/approval_sla.py` | 341 | Classes: `SlaAction`, `SlaPolicy`, `SlaState`, `DecisionDelta`, `ApprovalSlaManager`. Decision: delete. |
| `agent_sli` | `runtime/agent_sli.py` | 435 | Classes: `SliStatus`, `TaskRecord`, `SliResult`, `AgentSliError`, `SliName`, `AgentSliCollector`. Decision: delete. |
| `circuit_breaker` | `runtime/agent_circuit_breaker.py` | 305 | Classes: `CbState`, `CbConfig`, `CircuitBreakerError`, `SemanticCircuitBreaker`. Decision: delete. |
| `durable_executor` | `runtime/durable.py` | 443 | Classes: `StepStatus`, `DurableStep`, `DurableWorkflow`, `DurableError`, `DurableExecutor`. Decision: delete now; Phase 4 candidate. |
| `llm_attestor` | `runtime/llm_attestation.py` | 511 | Classes: `AttestationType`, `PrivacyMode`, `AttestationStatement`, `AttestationEnvelope`, `AttestationError`. Decision: delete. |
| `blast_radius` | `runtime/blast_radius.py` | 526 | Classes: `NodeType`, `ImpactLevel`, `BlastNode`, `BlastEdge`, `BlastRadiusGraph`. Decision: delete now; Phase 4 candidate. |
| `model_router` | `runtime/model_router.py` | 314 | Class: `ModelRouter`. Decision: delete. |
| `fairness_detector` | `runtime/fairness_detector.py` | 404 | Class: `FairnessDetector`. Decision: delete. |
| `laravel_policy_linter` | `runtime/laravel_policy_linter.py` | 247 | Class: `LaravelPolicyLinter`. Decision: delete now; Phase 4 Laravel pack. |
| `filament_access_auditor` | `runtime/filament_access_auditor.py` | 232 | Class: `FilamentAccessAuditor`. Decision: delete now; Phase 4 Laravel pack. |
| `db_migration_safety` | `runtime/db_migration_safety.py` | 251 | Class: `MigrationSafetyChecker`. Decision: delete now; Phase 4 Laravel pack. |
| `blade_template_linter` | `runtime/blade_template_linter.py` | 239 | Class: `BladeTemplateLinter`. Decision: delete now; Phase 4 Laravel pack. |

**Total:** 5,335 lines across 14 modules (plus corresponding tests). Deleting 12 of 14 removes ~4,750 lines of runtime code and associated tests.

## Appendix C — License Scan Detail

- Skills directory count: 307 dirs; flat md: 66; total canonical 373 (status shows 374 due to a gitignored local skill).
- License information present: 102 dirs; absent: 205 dirs.
- Classified from present license files/frontmatter: MIT (dominant, 91+ dirs), Apache-2.0 (8; 6 Anthropic skills with `LICENSE.txt`), CC (1, `directing-stickman-videos` catalog assets), special cases (`archify` Apache-2.0 with MIT/notice files; `directing-stickman-videos` LICENSE-UPSTREAM MIT).
- Anthropic Apache-2.0 skills (keep license files): `algorithmic-art`, `brand-guidelines`, `canvas-design`, `frontend-design`, `slack-gif-creator`, `theme-factory`.
- Redistribution-prohibited files (remove): `skills/scientific-toolkit/references/scientific-skills/pdf/LICENSE.txt`, `skills/scientific-toolkit/references/scientific-skills/xlsx/LICENSE.txt`; 21 subdirectories total, 19 without license metadata.
- `skills/scientific-toolkit`: 241 tracked files; `LICENSE.upstream` = MIT © 2026 zLanqing.
- `skills/directing-stickman-videos`: 581 tracked files; catalog 890 assets = 825 CC0-1.0 + 59 CC-BY-4.0 + 6 CC-BY-3.0; fonts present (Anton, Instrument Sans); `LICENSE-UPSTREAM` MIT.
- `skills/archify`: Apache-2.0; contains `LICENSE`, `LICENSE-MIT`, `NOTICE`, `THIRD_PARTY_NOTICES.md`; frontmatter notes library builds/assets © scrolltide with no-redistribution-as-template clause — review wording against distribution as part of provenance backfill.
- GPL/AGPL regex hits: 20 files, mostly SKILL.md prose; `skills/directing-stickman-videos/package-lock.json` metadata — verify before shipping.
- Flat skills with "Adopted from affaan-m/ECC": 8 files listed in §3.3.

## Appendix D — Accessibility Measurement Detail

- HTML bytes: 21,598; `<html lang="en">`; landmarks: `aside`, `nav`, `main`, `header`, `aside`.
- Headings: `(2, 'aiZee')`, `(1, 'Overview')`, then 8 h3 sections: Registered Workflows, Run Workflow, Run Saga, Detected Tech Stack, Telemetry Events, System Health, Recent Activity, MCP Servers.
- Form controls (12) and labels: `labels_for = 0`; controls list in §3.4 (A1).
- Buttons: 22; with `aria-label`/`title`: 2.
- Images: 1 (`src="/logo.png"`, `alt="aiZee"`).
- Canvas: 1; tables: 0.
- CSS rules/facts: `:focus-visible` 0; `:focus` 5; `prefers-reduced-motion` 0; `prefers-color-scheme` 2.
- JS facts: `strip`/`innerHTML` 85; `escapeHtml` 98; `keydown` 2; `keyup` 3; `focus()` 1; `setAttribute` 2; `aria-*` 0; `role=` 0; `tabIndex` 0.
- HTML accessibility attributes: `aria-*` 0; `role=` 0; `tabindex` 0; skip links 0.
- Contrast (dark theme, foreground on `#08090d`): text `#eef0f4` 17.44 PASS; muted `#9ca3af` 7.84 PASS; faint `#6b7280` 4.12 FAIL; primary `#22d3ee` 11.01 PASS; danger `#f87171` 7.19 PASS; success `#34d399` 10.35 PASS; warning `#fbbf24` 11.92 PASS; `#08090d` on primary 11.01 PASS.
- Contrast (light theme, foreground on `#f6f7f9`): text `#111827` 16.55 PASS; muted `#4b5563` 7.05 PASS; faint `#9ca3af` 2.37 FAIL; primary `#0891b2` 3.43 FAIL; danger `#dc2626` 4.51 PASS (borderline); success `#059669` 3.52 FAIL; warning `#d97706` 2.97 FAIL; `#ffffff` on primary `#0891b2` 3.68 FAIL.

## Appendix E — File/Module Reference Map

| Area | Files |
|---|---|
| Kernel & service wiring | `runtime/kernel.py` (lines 83–90, 620–639, 854–982, 1251–1266) |
| CLI entry | `aizee_cli.py` (4,168 lines); `pyproject.toml` scripts `aizee`, `aizee-mcp` |
| CI | `.github/workflows/validate.yml`, `ci.yml`, `release.yml` (validate on `windows-latest`; Docker/GHCR publish; no PyPI job); `release.py` referenced in audit |
| Doctor | `runtime/doctor.py:206-210` version stamp |
| Docs drift | `aizee_mcp/API.md` (v5.7.1, 35 tool headings), `spec.md`, `Memory.md`, `DEPLOYMENT.md`, `scripts/sync_docs.py`, `scripts/validate-globals.py`, `scripts/validate-workflows.py` |
| Security scan | `runtime/security_scanner.py` (`_SKIP_DIRS`); `aizee_cli.py:4429` skill scan parser; `aizee_cli.py:2541` `cmd_security` |
| Skills licensing | `skills/*/LICENSE*`, `skills/scientific-toolkit/references/scientific-skills/`, `skills/directing-stickman-videos/assets/b-audio-library/catalog.json`, `skills/PROVENANCE.json` (proposed), `scripts/check_skill_licenses.py` (proposed) |
| Dashboard | `dashboard/server.py`, `dashboard/index.html`, `dashboard/app.js`, `dashboard/index.css`; launcher `start-dashboard.bat` |
| MCP | `aizee_mcp/API.md`, `aizee_mcp/tools/`, `scripts/gen_mcp_api.py` (proposed) |
| Packaging | `pyproject.toml`, `scripts/build_osroot_bundle.py` (packs `skills`, `workflows`, `routines`, `rules`, `tech-stack`, `resources`, `characters`, `design-library`, `scripts`, `docs`, `eval/scenarios` + root files into `runtime/_osroot.tar.gz`) |
| Exception/clock hotspots | `runtime/drip_engine.py:144`, `runtime/prefetch.py:134`, `runtime/security_scanner.py:407`, `runtime/storage_backend.py:286`, `runtime/tool_envelope.py:141`, `runtime/tunnel_manager.py:63`; `runtime/audit.py:56-57` (Windows `icacls`) |
| Tests | `tests/` (396 files, 73,919 LOC); `conftest.py` pins `AIZEE_ROOT` |

## Appendix F — Glossary for Reviewers

- **Constructed-only service:** a runtime service instantiated and exposed by `Kernel` but never called from any production path (CLI, MCP, gate pipeline, manager, dashboard).
- **OS root bundle (`_osroot.tar.gz`):** compressed archive of content directories embedded in the wheel to support offline/installed use; built by `scripts/build_osroot_bundle.py`; gitignored.
- **Gate pipeline:** `Probity → Guardian → Policy → LoopDetector → Budget → Audit` enforced before consequential actions.
- **Hardening semantics:** `AIZEE_SECURITY_STRICT` switches security-stack load failures from warn-and-continue to fail-closed.
- **Wire-or-delete:** governance rule introduced by this plan: code without a production caller is either connected to a real surface or removed.
- **FAST vs FULL tier:** per repository policy, targeted tests during iteration; complete suite with coverage before declaring done.
