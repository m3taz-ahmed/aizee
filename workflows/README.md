# `workflows/` — Execution Protocols

Each file here activates when the AI detects a specific task type. Counts and the routing table below are maintained automatically by [`scripts/sync_docs.py`](../scripts/sync_docs.py).

## Numbered Workflows (Trigger-Based)

This directory contains **91** `.md` files: **77** numbered trigger-based workflows (`00`-`76`) plus standards protocols and reference files.

| Trigger / Task Type | Workflow File | When to Use |
|---|---|---|
| /prompt | `00-prompt-architecting.md` | Prompt generation protocol. |
| architecture | `01-planning.md` | Feature planning and architecture. |
| implementation | `02-execution.md` | Code generation and development. |
| bug | `03-debugging.md` | Advanced debugging and RCA. |
| deploy | `04-deployment.md` | Deployment and Release protocol. |
| code review | `05-code-review.md` | Code Review Specialist protocol. |
| maintenance | `06-maintenance.md` | System Maintenance & Global Optimization. |
| security audit | `07-security-audit.md` | Security review and infrastructure hardening. |
| onboarding | `08-onboarding.md` | Project Onboarding & AI Architect Initialization. |
| tech discovery | `09-discovery.md` | AI Discovery Workflow for unknown tech stacks. |
| multi-agent | `10-saga-reconciliation.md` | Multi-Agent State Resilience and Conflict Resolution. |
| `/audit-core` | `11-audit-core.md` | Elite backend, logic, and security bug-hunt for active repo. |
| `/audit-ui` | `12-audit-ui.md` | Elite UI/UX, aesthetics, and visual performance teardown. |
| `/audit-perf` | `13-audit-perf.md` | Extreme speed, database, and caching optimization analysis. |
| `/ponytail-review` | `14-ponytail-review.md` | Ruthless simplification — delete over-engineering, replace with minimal native code. |
| /page-builder | `15-page-builder-setup.md` | Scaffold a section-based landing/page builder in a Laravel + Filament project. |
| cleanup | `16-cleanup-and-scm.md` | Remove temporary and scratch files, review source control, and stage only relevant change... |
| memory sync | `17-memory-sync.md` | Compress session learnings into continuous context. |
| data-migration | `18-data-migration.md` | Database migrations, schema changes, and data transformation. |
| incident-response | `19-incident-response.md` | Production incidents, outages, and emergency hotfixes. |
| freelance | `20-freelance-pipeline.md` | End-to-end freelance job-to-contract pipeline: profile, search, score, proposal, approval... |
| 21-spec-driven | `21-spec-driven.md` | Structured 4-phase development process: **Specify → Plan → Tasks → Implement**. |
| 22-spec-analyze | `22-spec-analyze.md` | Non-destructive cross-artifact consistency analysis across `spec.md`, `plan.md`, and `tas... |
| 23-spec-converge | `23-spec-converge.md` | Assess the codebase against a feature's spec/plan/tasks to identify remaining work. Class... |
| /laravel-architecture | `24-laravel-architecture-setup.md` | Scaffold Laravel architecture patterns (Service Layer / Repository / DTO / Actions / DDD)... |
| /filament-plugin | `25-filament-plugin-development.md` | Develop custom Filament plugins implementing the Plugin interface with register/boot life... |
| /api-versioning | `26-laravel-api-versioning.md` | Setup header-based API versioning in Laravel (Koel pattern) with versioned route files an... |
| /nativephp | `27-nativephp-app-development.md` | Full lifecycle for building native desktop/mobile apps with NativePHP (Laravel). Detect t... |
| seo audit | `28-seo-audit.md` | Comprehensive SEO audit protocol for any website — technical, content, schema, GEO/AEO, p... |
| filament ai | `29-filament-ai-workflow.md` | AI-assisted Filament development using Boost + Compass + FilaCheck pipeline. |
| generate skill | `30-skill-generation.md` | Convert books, documents, RFCs, wikis, and PDFs into structured aiZee skills. Extract fra... |
| draft and review | `31-drafter-reviewer.md` | Two-agent pipeline for content generation with adversarial review. The drafter produces a... |
| mobile bootstrap | `32-mobile-app-bootstrap.md` | Bootstrap a production-grade cross-platform mobile app — Flutter or React Native/Expo — w... |
| multi-tool sync | `33-multi-tool-sync.md` | Materialize aiZee's single source of truth into every AI coding tool's native format. Eli... |
| agent gateway | `34-agent-gateway-audit.md` | Audit all LLM/MCP traffic passing through the agent gateway. Every request and response i... |
| reliability eval | `35-reliability-eval.md` | Score AI coding agents with reliability@k + security-adjusted reliability@k. Replace the... |
| onboarding / استقبال عميل / kickoff / intake... | `36-client-onboarding.md` | Structured client intake→contract→invoice→kickoff flow for new freelance engagements: col... |
| contract / عقد / NDA / SOW / اتفاقية / IP tra... | `37-contract-lifecycle.md` | Generate→review→sign→store lifecycle for freelance contracts (NDA/SOW/MSA/IP-transfer) us... |
| invoice / فاتورة / payment / عرض سعر / quotat... | `38-invoice-payment.md` | Quote→invoice→track→reconcile flow for freelance billing using the `invoice-manager` skil... |
| pricing / تسعير / rate / retainer / حزمة / va... | `39-pricing-strategy.md` | Compute recommended rate→present→negotiate flow for freelance pricing using `pricing-stra... |
| productize / خدمة جاهزة / packaged service /... | `40-productized-service.md` | Standardize→package→landing→sell flow that converts a custom freelance service into a fix... |
| tax / ضريبة / cash flow / تدفق نقدي / savings... | `41-freelance-financials.md` | Income/expense/tax/cashflow planning for freelancers using `freelance-financials` skill a... |
| win loss / تحليل فوز / win rate / bid analyti... | `42-win-loss-analytics.md` | Track bids→win rate→A/B proposals flow that turns freelance pipeline data into actionable... |
| mostaql / خمسات / مستقل عربي / arabic freelan... | `43-arabic-freelance.md` | RTL-aware proposal/contract/invoice flow tailored to Arabic freelance platforms (Mostaql/... |
| email setup / نشرة بريدية / drip / campaign ب... | `44-email-automation-setup.md` | Choose ESP→list→segment→drip→live setup for email marketing using the `email-marketing` s... |
| social calendar / جدولة منشورات / content cal... | `45-social-content-calendar.md` | Draft→approve→schedule→publish→measure social content flow across X/IG/YT/TikTok/LinkedIn... |
| cro / معدل تحويل / landing page / تجربة أ ب /... | `46-cro-audit.md` | Funnel→replay→hypothesis→experiment conversion-rate-optimization audit using the `cro-opt... |
| marketing campaign / حملة إعلانية / campaign... | `47-marketing-campaign.md` | Brief→channels→budget→launch→measure marketing campaign flow using `marketing-strategy` a... |
| lead gen / اكتساب عملاء / lead funnel / عميل... | `48-lead-generation-funnel.md` | Capture→score→nurture→handoff lead funnel using `lead-generation-crm` and `b2b-cold-outre... |
| ga4 / analytics / attribution / CAC / LTV / ت... | `49-marketing-analytics.md` | Collect→attribute→dashboard→decide marketing analytics flow using the `marketing-analytic... |
| automation / journey / أتمتة تسويق / marketin... | `50-marketing-automation.md` | Trigger→enrich→route→notify marketing automation flow using `marketing-automation` skill... |
| local seo / google business profile / citatio... | `51-local-seo.md` | GBP→citations→reviews local SEO flow that extends `seo-lord` locally using Google Busines... |
| pr outreach / press release / HARO / علاقات ص... | `52-pr-outreach.md` | Query match→pitch→follow-up PR outreach flow using `pr-pitch` skill to match journalist q... |
| community / بناء مجتمع / community building /... | `53-community-building.md` | Launch→moderate→grow RTL-aware community flow using `community-builder` skill and Chatwoo... |
| mcp migration | `54-mcp-migration-2026.md` | [TRIGGER] mcp migration, mcp upgrade, mcp 2026, stateless mcp, mcp 2.0, ترحيل mcp |
| red team ci | `55-ai-redteam-ci.md` | [TRIGGER] red team ci, redteam ci, adversarial test ci, promptfoo ci, garak ci, detoxio c... |
| agent sre | `56-agent-sre-governance.md` | [TRIGGER] agent sre, agent slo, agent error budget, agent circuit breaker, agent observab... |
| durable execution | `57-durable-execution-setup.md` | [TRIGGER] durable execution, temporal setup, inngest setup, dbos setup, prefect setup, re... |
| compliance crosswalk | `58-compliance-crosswalk.md` | [TRIGGER] compliance crosswalk, iso 42001, nist ai rmf, eu ai act, uagt, compliance audit... |
| tech stack update | `59-tech-stack-bulk-update.md` | [TRIGGER] tech stack update, tech stack bulk, version update, stack refresh, تحديث التقني... |
| atomic deploy | `60-atomic-release-deployment.md` | Atomic release deployment (releases/ + current symlink + shared/) — canonical reference f... |
| task contract | `61-task-contract.md` | Forced task decomposition with per-task verification and a final review gate — the aiZee... |
| localhost tunnel | `62-localhost-tunnel.md` | Expose a local dev server to the internet for webhooks, agent loops, screenshots, and hum... |
| game pipeline / game project / build a game /... | `63-game-studio-pipeline.md` | Full-lifecycle game pipeline — concept to release — adapted from Claude-Code-Game-Studios... |
| game feature team / team combat / team ui / t... | `64-game-feature-teams.md` | Cross-domain team recipes for one game feature — adapted from CCGS /team-* orchestration.... |
| 65-goldfish-review | `65-goldfish-review.md` | An **Elephant** (the primary agent, full context) drafts a design document. **Goldfish**... |
| routine | `66-routine-runner.md` | Invoke a named recurring routine: resolve it from the user's message, load its private do... |
| intake | `67-intake-glossary.md` | Alignment protocol before any non-trivial build. Adapted from `mattpocock/skills` (grill-... |
| expensive work | `68-preview-gates.md` | Ordering protocol for work whose cost is concentrated at the end (batch generations, long... |
| parallel agents | `69-parallel-fanout-review.md` | Dispatch protocol for splitting one build across isolated agents/workers. Adapted from `c... |
| 70-mobile-visual-verify | `70-mobile-visual-verify.md` | Combines the three repo lessons: scrcpy's component reuse + ephemeral |
| laravel rust adoption | `71-laravel-rust-adoption.md` | Use this before recommending Laravel Rust for a real project. The goal is evidence, not e... |
| shorebird | `72-flutter-shorebird-ota.md` | Governed Flutter OTA release/patch protocol using Shorebird — patchability gate, signing,... |
| launch website marketing | `73-marketing-seo-aeo-launch-monitor.md` | Closed-loop digital marketing + SEO + AEO operating protocol for any site — launch baseli... |
| harness improvement | `74-contrastive-harness-review.md` | Governed protocol for improving agent harnesses/skills from contrastive execution evidenc... |
| 75-evidence-driven-finish | `75-evidence-driven-finish.md` | Four machines ported from the 100x-engineer-skill study (2026-12), one |
| 76-agent-runtime-discipline | `76-agent-runtime-discipline.md` | Eight machines ported from the bittersecurity/decepticon study (2026-12) — |

## Standards & Reference Files

| File | Purpose |
|---|---|
| `git-standards.md` | Git branching, commits, PR rules |
| `ci-cd-standards.md` | CI/CD pipeline and deployment gates |
| `testing-standards.md` | Test coverage, frameworks, TDD protocol |
| `testing-tiers.md` | Two-tier testing protocol (FAST/FULL) per stack |
| `security-standards.md` | OWASP, RBAC, threat modeling |
| `performance-standards.md` | Query budgets, caching, profiling |
| `observability-standards.md` | Logging, tracing, health checks |
| `code-quality.md` | SOLID, DRY, complexity gates |
| `devops-standards.md` | Infrastructure, containers, IaC |
| `cheat-sheet.md` | Quick command reference |
| `commands-reference.md` | Full CLI/tooling reference |
| `monthly-maintenance.md` | Monthly audit protocol |
| `update-me.md` | AI self-update protocol |

## Execution Model

Workflows follow the global **7-Step Execution Loop** in `global-workflow.md`:

```
Step 1: ROUTE & READ  → Load context layers (0 → 1 → 2 → 3)
Step 2: THINK         → Internal reasoning, anti-pattern check
Step 3: GOLDEN RULE   → Clarify if ambiguous (≥80% clear = proceed)
Step 4: EXECUTE       → Deliver with verifiable success criteria
Step 5: VERIFY        → Run tests, static analysis, formatting
Step 6: DOCS SYNC     → Update Memory.md and CHANGELOG.md
Step 7: HANDOFF       → Summarize state for next agent/session
```

## Machine-Readable Routing

See `manifest.json` at repo root for the trigger→workflow map used by automated tools.

## Adding a New Workflow

1. Name the file `{NN}-{description}.md` (continue the numbering sequence)
2. Add it to the routing table in `global-workflow.md` Step 1 Layer 3
3. Add it to this README and to `manifest.json`
4. Log it in `CHANGELOG.md`

See [CONTRIBUTING.md](../CONTRIBUTING.md) for the full process.
