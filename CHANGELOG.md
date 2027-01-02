# Changelog

## [6.29.0] - 2027-01-02 (ARTEX-mechanism adoption — governed egress, evidence integrity, authorized-testing controls)

- **ARTEX-mechanism adoption program** — ten governed capabilities distilled clean-room from the study of the ARTEX pentest-agent repository (mechanisms and engineering discipline only; no code copied, no offensive tooling adopted):
  - **Migration checksum integrity activated** (`runtime/migrations.py`) — the checksum-verification path existed but shipped with empty expected hashes, making it inert; the registry now carries real hashes and migrations fail closed on drift.
  - **Strict JSON duplicate/case-collision rejection** (`runtime/strict_json.py`) — security-sensitive surfaces (guardian, MCP manifests, trusted folders, supply-chain, config ops) now reject duplicate and case-colliding object keys instead of silently taking the last value, matching how a strict executor would read them.
  - **Unified egress gate** (`runtime/egress_gate.py`) — exact scheme/host/port rules, block-first evaluation, pinned validated addresses on every connection (anti-DNS-rebinding), port-level scoping; every in-repo HTTP surface migrated (gateway proxy, MCP adapters, SEO tools, WHOIS, supply-chain OSV client, eval harness). Connection pinning tries every validated resolved address in order — a localhost resolving to `::1` first no longer breaks IPv4-only servers.
  - **Persistent size-only LLM context telemetry** (`runtime/context_telemetry.py`) — byte sizes never content, per-section composition, cache/token metadata, p50/p90/p99 and cache-reuse analytics with CLI and docs; wired through the gateway.
  - **Cache-aware cost accounting** (`runtime/cost_accounting.py`) — fresh input, cache reads, cache writes, and output priced separately per provider pricing; wired through the gateway into the budget ledger.
  - **Evidence-pack integrity** (`runtime/evidence_pack.py`, `runtime/evidence_offline_verifier.py`) — Ed25519 detached signed manifests with tri-state verdicts (verified/tampered/inconclusive — a foreign key or unevaluable signature is honestly inconclusive, never silently clean), a real scheme-confusion fix in `AuditSigner.verify` (dispatch on the document's declared scheme), and a stdlib-only offline verifier embedded in every pack. Proof tries gained the `inconclusive` tri-state end-to-end (CLI, receipt, finish gate).
  - **Scoped negative facts** (`runtime/plandag/`) — `plandag fact --polarity negative` refuses without an explicit observation envelope (surface/method/principal/mode/inputs); "nothing found" is a fact about one bounded observation, never about the world, and the scope renders in status.
  - **Data-retention inventory + mechanical governance** (`docs/data-retention.md`, `tests/test_data_retention_inventory.py`) — every runtime store documented with sensitivity and deletion semantics; a test fails when runtime code introduces an undocumented store (including `.enc` stores).
  - **Encrypted blind-access browser session vault** (`runtime/session_vault.py`, `docs/session-vault.md`) — authorized-testing credential store: encrypted at rest, owner-only permissions, no API returns credential values (labels/hosts/counts only), secrets enter via file/stdin never argv. Off by default behind `security_testing.session_vault` with a Dashboard → Settings → Security Testing section (all four toggles, authorization notice, confirm dialog).
  - **Authorization-matrix replay** (`runtime/auth_matrix.py`, `docs/authmatrix.md`) — defensive authorized access-control testing: replay operator-authored templates under vault-held identities and compare against the owner's baseline. Classes are leads, never verdicts; output carries credential fingerprints and changed field *names*, never values or bodies; mutating requests follow strict discipline (owner mutations never replayed — operator-declared observation instead, rows halt at the first maybe-applied, logout/credential-URL templates never sent); five gates in order (vault, matrix toggle, authorized hosts, mutating opt-in, scoped egress pinning).
  - Test-debt closures proven by the full gate: OSV tests repointed to the egress seam, RBAC wrap tests made hermetic against operator toggles, the enforcement degrade test isolated from `.env` strict-mode leakage (`AIZEE_ENFORCE_STRICT` — the documented ordering flake fixed properly), and branch coverage closed on the crypto permission helper. 10,762 tests at exactly 100.00% coverage.

## [6.28.0] - 2027-01-01 (blood language ecosystem)

- **Blood language ecosystem skills** — full absorption of anomalyco's Blood (self-hosting systems language, native + WASM, ownership without GC, compile-time service injection, pre-alpha v0.0.30) into aiZee's knowledge plane:
  - **`skills/blood-lang/`** — the core skill: workflow, syntax essentials, the effect system (`needs`/`fails`/`provide`), security boundaries, the CLI surface, and aiZee integration notes; ships the upstream reference set verbatim (`language`, `errors`, `packages`, `traps` — ~94 KB), a mirror of all 18 offline `blood guide` cards, `.blood` examples, and a new `references/ecosystem.md` mapping the full org ecosystem (blood-web, bloodshot, blood-sound, bleed, thorn, bpack, crypt, switchblade…) and the 1,351-repo community landscape.
  - **`skills/bloodshot/` + `skills/blood-sound/`** — condensed mirrors of the upstream agent skills shipped by the code-first film studio and sound studio, with enriched trigger frontmatter (Arabic + English) and upstream-relative links resolved to absolute GitHub URLs.
  - **`tech-stack/blood-0.0.30.md`** — the version pin file: 18 rules covering syntax drift per snapshot, store/CLI behavior, Windows-experimental status, and the documented Arabic/RTL support matrix (web ready, native shaping per-platform, pure-Blood shaping gaps).
  - **`scripts/validate-globals.py`** — twelve precise `IGNORED_FILE_REFS` entries for upstream-prose references (anomalyco repo paths and installed-toolchain files) cited verbatim inside the mirrored skills; caught by the gate itself, fixed forward.
  - New files normalized to LF so committed skill-lock hashes match what every platform's checkout produces (Windows `autocrlf` had CRLF-ed the copied upstream bytes — a ubuntu-CI-only lock mismatch prevented before push).

## [6.27.0] - 2026-12-31 (external-scan adoption — memory provenance — enforced coverage honesty)

- **External-repo-scan adoption landing** — twelve runtime machines ported from the December-30 multi-repo engineering study (mcp-use, DeepTutor, microsandbox, openinference and peers), every one deterministic and at 100% branch coverage:
  - **Memory provenance + interrupts** (`memory/provenance.py`, `memory/interrupts.py`) — provenance-tracked memory writes with history chains and interrupt-aware session state.
  - **Crash-safe migrations + SQLite resilience** (`runtime/sqlite_util.py`, `memory/store.py`, `memory/checkpoint.py`) — centralized WAL + busy-timeout pragmas, write-intent `BEGIN IMMEDIATE`, deterministic connection closing (the stdlib `with connect()` trap: it commits but never closes), FTS self-healing.
  - **pathnorm** (`runtime/pathnorm.py`) — Windows case-insensitive path normalization; closes the scan's P0 guardian/policy case-bypass.
  - **safe_regex** (`runtime/safe_regex.py`) — ReDoS protection through the third-party `regex` package with hard timeouts, replacing Unix-only `signal.alarm` so guardian regex scanning is protected on every platform.
  - **secrets_broker** (`runtime/secrets_broker.py`) — scoped secret resolution for MCP servers; `runtime/mcp_client.py` now sends the spec-mandated `notifications/initialized` after handshake (proven by new protocol-contract tests against a real fake server) and widens approvals monotonically (EXACT/TOOL/SERVER) in `runtime/approval_cache.py`.
  - **durable_queue** (`runtime/durable_queue.py`) — durable retry queue; the rate-limit slot is now reserved atomically inside the lock (the sleep itself stays outside it), closing the proven thundering-herd race.
  - **untrusted_exec** (`runtime/untrusted_exec.py`) — capability-detecting microsandbox adapter: uses the real SDK surface when installed, degrades honestly when not.
  - **workflow_audit** (`runtime/workflow_audit.py`) — zizmor-class GitHub-Actions auditing; aiZee's own workflows now scan at zero findings.
  - **oi_conventions** (`runtime/oi_conventions.py`) — OpenInference-aligned telemetry span conventions.
  - **eval/memory_benchmark** (`eval/memory_benchmark.py`) — memory benchmark harness with bank-isolation and leak detection; caught and proved the fix for a real sqlite handle leak.
  - Hypothesis stateful testing adopted for the memory store.
- **Enforced CI coverage gate** — the validate workflow's `pytest --cov-fail-under=100` step was measurement-hollow (pytest-cov never activates without `--cov`); it now runs the canonical measured command matching `aizee test --full`, and the gate honestly failed its first run on ubuntu-latest. Closed in the same release: nine non-GUI modules gained host-independent tests for platform-masked branches (pinned `sys.platform`/`platform.system`, fake `winreg`/`msvcrt`/`fcntl` through `sys.modules`, consumer-module `os` rebinding — real `os.name` is unpatchable because pathlib reads it dynamically), and the tkinter uninstaller-GUI coverage is now measurable headless through `xvfb-run` (xauth installed explicitly — it is absent from the runner image).

## [6.26.1] - 2026-12-28 (browserless coverage floor — visual validation ordering)

- **Visual-matrix input validation precedes the browser-availability check** (`runtime/webvisual/runner.py`) — a bogus matrix or viewport name is a programming error and must surface even when playwright is not installed; resource availability never gates input validation. Root-caused from the v6.25.0/v6.26.0 tag-release workflow failures: the fresh Windows runner installs without the `[visual]` extra, the validation tests were incorrectly skip-gated on playwright presence, and the two validation branches then sat uncovered at 99.99% against the 100% floor. Both tests are now browserless by design; coverage proven at exactly 100% with the playwright import blocked.

## [6.26.0] - 2026-12-28 (agent runtime discipline — decepticon extraction)

- **Agent runtime discipline — eight machines ported from the bittersecurity/decepticon study (MIT)** — the engineering discipline of a production autonomous agent, domain-separated from its security tooling; every package deterministic, model-free, and at 100% branch coverage:
  - **Wired end-to-end finish standard** (`runtime/proof/` deepened) — the decepticon quality bar merged into the proof gate: compiling is not works, tests passing is not wired. `finish` now requires at least one passing non-check try marked `--wired` (executed through the real runtime surface) — or an on-record `--no-wire` declaration — plus a failure-path declaration (`--failure-path` names what breaks and how it was watched breaking; `--no-failure-path` says why none applies). The receipt carries both verdicts; escape hatches are recorded, never silent.
  - **AI-slop detection** (`aizee slop`, `runtime/codeslop/`) — the quality-bar catalogue mechanized for code and prose, extending the HTML/CSS-only design-slop verifier: swallowed exceptions, `except: pass`, vague test names, tautological mock tests, trivially-true assertions, redundant conditionals, mutable defaults, flag words (leverage/robust/comprehensive), comment-prose drift, speculative `**kwargs`, restating docstrings. Floor-tier violations fail the gate and are never waivable; craft tier is advisory; waivers are on the record.
  - **Guard rules + harness gate** (`aizee guard`, `runtime/guardrules/`) — banned patterns enforced mechanically, dependency-free (no semgrep install): `shell=True`/`os.system` outside allowlisted paths, blanket `# type: ignore`/`# pyright: ignore` without rule codes (tokenize-based — docstring mentions never false-positive), md5/sha1 without `usedforsecurity=False`, `verify=False`, production asserts, configurable secret literals. Wired into `eval/harness.py` as the `guard` gate scanning 354 production files across six trees — the existing codebase was brought to zero active violations: legitimate shell-string runners carry on-record waivers, type-witness asserts are documented as such, and blanket type-ignores were properly scoped (`import-not-found`, `reportMissingImports`).
  - **Output bounds** (`aizee outbounds`, `runtime/outbounds/`) — oversized tool output spills to the workspace with reference path plus head/tail preview; one huge result cannot blow the context window. Two hardenings over the original: spill ids hash full content (prefix-colliding outputs cannot overwrite each other) and the byte cap bounds tail as well as head.
  - **Step budget** (`aizee stepbudget`, `runtime/stepbudget/`) — the budget is visible to the model itself: warn phase near the cap, hard-stop forces a graceful final answer instead of runtime-kill momentum loss; runway-aware so a nearly-exhausted runtime cap hard-stops even below the step budget.
  - **Model fallback** (`aizee fallback`, `runtime/modelfallback/`) — ordered chain with the critical discipline: fatal configuration/policy/budget errors re-raise immediately and never consume fallback attempts (retrying a fatal error against another model wastes money and hides the real problem); observable fallback events attach to re-raised errors, chains cap at 8 unique models, `auto`/`none` chain semantics.
  - **Operator steering** (`aizee steer`, `runtime/steering/`) — mid-run guidance inbox: reprioritize/exclude/credential/hint/abort-objective messages posted without killing the run; drain archives before clearing so a failed clear can only re-deliver already-archived messages, never lose operator input.
  - **HITL approvals** (`aizee hitl`, `runtime/hitl/`) — per-tool-pattern approval gates finer than kernel action batches: fail-closed timeout defaults, audit-only shadow mode, redacted secret-shaped args, allow/deny/redirect decisions, file transport for cross-process operator surfaces. The in-process transport is condition-signaled — a sleep-mocking test harness cannot flatten it into a GIL-starving spin loop (the exact bug the extraction caught in its own first implementation).
  - **Plan DAG** (`aizee plandag`, `runtime/plandag/`) — versioned objective graph: typed outcomes where `no-finding` is a legitimate completion (a tested surface with nothing found is information), completion requires outcome + evidence, three prerequisite forms (blocked_by/any_of/required_fact_ids), revision-checked commits reject stale writers and forbid dropping active or rewriting completed work, and fact revocation reopens dependent work transitively through a fixed-point cascade across both fact and objective edges — audit history preserved, never silently deleted.
  - Workflow `workflows/76-agent-runtime-discipline.md` teaches the combined doctrine; `workflows/75-evidence-driven-finish.md` updated with the wired standard. CLI smoke coverage: 20 end-to-end tests driving the real `main()` entrypoint for all eight new commands plus the wired proof flow.
  - Scanner self-proof: the guard scanner caught 18 violations in aiZee's own tree on first run (including a false-positive in itself, fixed via tokenize-based comment detection) — the doctrine enforced on its author first.

## [6.25.0] - 2026-12-27 (evidence-driven finish — proof receipts, verification ledger, judge rounds, visual matrix)

- **Evidence-driven finish — four machines ported from the 100x-engineer-skill study (MIT, DeadInternetStudios)** — aiZee now refuses claims it cannot prove, at the task level not just the governance level:
  - **Proof receipts** (`aizee proof`, `runtime/proof/`) — a fix is proven only when the *same steps* fail on the old tree and pass on the new one (same tree means flaky, not fixed); screenshots must be real decodable non-blank images (`runtime/image_inspect.py` — pure-stdlib PNG/JPEG/WebP/GIF inspection); every state mutation is HMAC-sealed so hand-edits void the proof; `finish` refuses without before/after pairs, re-runs every command against current code (`again`), detects staleness when files moved after a try, and requires an explicit `not_checked` declaration — silence is not a declaration.
  - **Verification ledger + AST mutation testing** (`aizee verify`, `runtime/verifyledger/`) — the golden rule: *a property that never failed proves nothing*. Properties (state/transition/precondition/postcondition/invariant/liveness) carry red-run evidence; `mutate` plants real AST-level defects (comparison/arithmetic/boolean/constant swaps), runs the property's own check against each, and reports killed/survived/invalid with an honest score; `sync`/`amend`/`retire`/`waive` lifecycle with mandatory evidence; `gaps` lists code files no property covers; `gate` distinguishes hand-written red evidence from tool-planted mutation and blocks finishing on unproven, broken, or stale rows.
  - **Independent judge rounds** (`aizee review`, `runtime/reviewrounds/`) — multi-round review through lenses (code/product/ship) with severity-tagged F-numbered findings, enforced triage (every finding accepted/rejected/deferred with a reason — the builder never silently drops the judge's work), tamper detection when findings are edited after close, and round rotation across planned rounds.
  - **Blinded A/B evaluation protocol** (`aizee blindeval`, `runtime/blindeval/`) — confirmatory-grade skill bake-offs: protocol frozen before the draw, arm assignments sealed (HMAC) before judging, position order flips per brief, verdicts must quote the seal, recursive leak scanning voids tampered judge folders, and tallies separate counted wins from exploratory noise.
  - **Web visual verification matrix** (`aizee visual`, `runtime/webvisual/`) — 15-viewport matrices (phone/tablet/desktop) via playwright with in-page checks (blank-page, overflow-x, tap-targets, tiny-text, truncation, overlap, viewport-meta) plus screenshot self-inspection — a one-color screenshot is not proof of a seen page.
  - **Context-reset handoff** (`aizee handoff`, `runtime/handoff/`) — disciplined context hygiene: handoff notes validated against STATE.md agreement, written only at clean-tree commit boundaries, staleness detection when HEAD moves, unattended-mode suppression, and damaged-request preservation instead of silent drops.
  - **Task-contract finish gate hardened** — `aizee task finish` now *requires* `--not-checked` (or `--not-checked nothing`) and refuses to close when a done task's declared scope changed after verification (content-hash staleness); re-verifying a done task is the documented remedy. New workflow `workflows/75-evidence-driven-finish.md` teaches the combined doctrine.
  - Tests: ~360 new tests across seven test files; the webvisual suite covers the playwright driver through a scripted fake so the 100%-coverage gate holds on browserless CI runners. Real Windows bug fixed in passing: `tempfile.mkstemp` fd leak locked screenshot files (`WinError 32`) — the fd is now closed before use.

## [6.24.0] - 2026-12-24 (skill library routing hygiene and zero-collision lint)

- **Skill-library routing hygiene — trigger collisions 233→0** — full technical-debt cleanup of the legacy skill library. Root-cause fix in `runtime/skill_lint.py`: namespaced product families (`bmad-*`, `oneirloom-*`, `spritecook-*`…) share a leading organizational token, not a functional one — the linter now detects ecosystem prefixes dynamically (leading token shared by ≥4 hyphenated skills) and strips them before the name-overlap ratio, eliminating ~123 false-positive pairs while genuine within-family overlaps (`bmad-code-review`/`bmad-review`) still surface. The remaining 117 genuine collisions (75 shared-trigger, 42 name-overlap) were resolved per the routing contract: negative triggers (`Do not use for X — use … instead`) added to ~60 skill descriptions, plus trigger-list hygiene where ownership was unambiguous (mis-assigned Arabic triggers narrowed to single owners, never-invoke bmod records no longer claim `bmad`/`bmod metadata`, `تذكرة`/event-ticket mistranslation off the pricing skills).
- **Oversized legacy skills under the structure cap** — `ai-seo` 522→471, `copy-editing` 513→436, `seo-audit` 518→448 lines via progressive disclosure: peripheral deep-dives moved verbatim into `references/` with summary-and-pointer sections (seo-audit's international-SEO checklist merged into its evidence reference as one self-contained document). `skill lint` now reports 0 issues and 0 collisions across all 382 skills.
- **README-AR residual mislabel fix** — the Arabic machine-adaptive-drivers section still wore a v6.23.1 heading; relabeled to v6.13.0 (content unchanged).

## [6.23.1] - 2026-12-24 (hermetic DNS CI test fix)

- **Hermetic DNS default for SEO validation tests** — `tests/mcp` conftest now defaults `socket.getaddrinfo` to a fixed public IP, so SEO audit-logic tests no longer depend on live DNS answers for ex.com/example.com: the SSRF guard's DNS-rebinding check resolves the host even when the HTTP layer is fully mocked, answers vary by runner/resolver, and the fail-closed design turned resolution hiccups into red ubuntu validate CI (two ex.com tests failed while an identical third passed in the same run). Tests exercising DNS behavior itself still patch `getaddrinfo` locally and override the default.

## [6.23.0] - 2026-12-24 (mobile engineering skill-system expansion)

- **Mobile engineering skill-system expansion** — deep-read of the canonical mobile corpus (Apple/SwiftUI samples, Android nowinandroid/Compose, Flutter templates, Expo/React Native, Kotlin Multiplatform production samples, offline-first data layers, design systems, store release/security tooling) converted into permanent governed capabilities: seven new specialist skills `swiftui-expert`, `compose-expert`, `react-native-expo-expert`, `kmp-mobile-expert`, `mobile-design-systems`, `mobile-data-offline`, and `mobile-release-security` covering native state/architecture, design tokens/anti-slop/motion/accessibility, offline-first sync/migrations/secure storage, KMP share-logic boundaries and Swift interop, and EAS/store/OTA/signing/OWASP release control.
- **`mobile-architect` router + persona rewiring** — `mobile-architect` rewritten as the cross-platform routing primary (native vs cross-platform vs KMP share-logic-not-UI) and made the MOBILE persona's primary skill; MOBILE renamed to Principal Mobile Architect & Cross-Platform Innovator with expanded keywords (SwiftUI, Liquid Glass, KMP, Compose Multiplatform, SQLDelight, WatermelonDB, MASVS, EAS/OTA) and lord-keyword registration for all nine mobile specialists; UX persona gains mobile-design coverage; `mobile-game-producer` narrowed back to games-only with negative-trigger routing — zero trigger collisions across the mobile skill set.
- **README-AR ordering/mislabel fix** — Arabic What's-New sections reordered newest-first and the mislabeled v6.22.1 heading (content was the v6.13.0 machine-adaptive drivers wave) corrected to v6.13.0.

## [6.22.1] - 2026-12-23 (cross-version CI test fix)

- **Cross-version document-ingestion test fix** — the stat-failure probe now pins Path.is_file so the explicit-stat error path is exercised identically on Python 3.10–3.14; pre-3.14 is_file() routes through Path.stat and swallowed the injected OSError into ile_not_found, failing ubuntu CI runners.

## [6.22.0] - 2026-12-23 (governed document ingestion + local hardening wave)

- **Governed document ingestion (markitdown)** — aiZee extracts text/Markdown from PDF, DOCX, PPTX, XLSX, CSV, HTML, EPUB, and more for the first time: microsoft/markitdown 0.1.10 runs in an isolated per-machine tool venv (`aizee deps install markitdown`) behind the parent-side `runtime/document_ingest.py` wrapper — extension whitelist, size/timeout/output caps, default archive/PDF limits, plugins disabled, local files only, sha256-only audit events. Scanned PDFs yield explicit `needs_ocr` instead of silent empty success. Surfaces: CLI `aizee docs convert`, MCP `convert_document` + ingestion-status tools (59 tools total) — closing the workflow-30 skill-generation extraction gap. Wiring the dependency also fixed unexpanded `{python}` placeholders in `runtime/deps.py` command probes.
- **Local hardening wave** — local `aizee` hostname resolution, reserved-safe canonical dashboard port 29265, all dashboard settings toggles wired into live runtime enforcement, explicit unlimited budget limits, MCP machine-JSON contract preservation.
- **pixel-grid-recover skill** — deterministic pixel-art grid recovery with continuous period refinement, integer-harmonic suppression, fractional partial-edge lines, lattice-aligned forced grids, and grouped never-overwrite output.
- **bridge-anything skill + vendored CVE remediation** — evidence-bound legacy-software bridging methodology; Pillow 13.0.0, fast-uri 3.1.9, sharp 0.35.6 in vendored skill assets.
- **MCP stdio UTF-8 decoding + RustXNG** — Windows ANSI-codepage crashes on non-ASCII tool output fixed in sync+async MCP client paths; self-hosted RustXNG metasearch registered as a governed loopback MCP server.
- **Portable skill-lock hashing** — skill folder hashes canonicalize UTF-8 text newlines and `skills-lock.json` is written LF-only, so `aizee skill lock-check` is reproducible across CRLF Windows working trees and LF clean clones; generated Python bytecode caches no longer perturb folder hashes.
- **Sync/install/CI hardening** — installed-package drift checks limited to wheel-shipped files with build-artifact cleanup, egg-info preserved in deployment mirrors, CI coverage dependency split by interpreter (coverage 7.16.x on Python 3.10, 7.17.x on 3.11+ for the sysmon/xdist fix).

## [6.21.0] - 2026-12-08 (semantic-jailbreak shield + external-repo-study defenses)

## [6.20.0] - 2026-12-05 (marketing SEO motion Flutter workflow upgrade)

- **Live Google measurement and indexing evidence** — MCP SEO tools now execute official Google APIs: service-account OAuth2 for Search Console Search Analytics (`seo_get_gsc_data`), URL Inspection (`seo_inspect_url`), sitemap status (`seo_list_sitemaps`), and CrUX real-user Core Web Vitals (`seo_check_crux`). Responses preserve important caveats: Search Analytics returns top rows rather than a guaranteed complete export, URL Inspection reports indexed-version state rather than a live indexing test, and the restricted Google Indexing API is not presented as a general indexing mechanism.
- **Closed-loop marketing/SEO/AEO operations** — added `workflows/73-marketing-seo-aeo-launch-monitor.md` and refreshed SEO/AEO guidance so any site can move through launch baseline → technical/schema/AEO validation → indexing evidence → measurement → monitoring → iteration.
- **Flutter 3.50/Dart 3.14 + Shorebird** — added `tech-stack/flutter-3-50.md`, updated Flutter architect/design/developer baselines and migration guidance for standalone `material_ui`/`cupertino_ui`, and added `tech-stack/shorebird.md` plus `workflows/72-flutter-shorebird-ota.md` with patchability, signing, staged-rollout, telemetry, and rollback controls.
- **Modern design/motion upgrade** — updated motion guidance for Motion for React (`motion`, `motion/react`, `motion/react-client`), GSAP 3.15.x, Baseline same-document View Transitions, Baseline CSS scroll-driven animations, compositor-first performance, Rive versioning, and broader English/Arabic animation triggers in `motion-design` and `gsap-animated-frontend`.
- **AI-video production governance** — documented AI Video Factory v0.7.8 as an external specialized production system in `tech-stack/ai-video-factory.md` and linked it from the video skill with approval gates, evidence packets, provider routing, budget controls, and runtime-boundary discipline.
- **Design-system coherence fix** — `runtime/design_db.py` recommendation aggregation now keeps product/reasoning style direction coherent across style/palette/typography/landing-system selection, with regression tests.
- **Skill/workflow library audits** — added durable studies for the 396-file skill inventory and all 87 workflow/reference files, covering missing metadata, unindexed/oversized skills, advisory-vs-executable workflow drift, target-state references, freshness markers, and prioritized remediation backlog.
- **Workflow execution honesty and validation** — WorkflowRunner now refuses zero-step empty-success executions for advisory markdown workflows; explicit engine/reference modes were added where needed, and scripts/validate-workflows.py is wired into validate/release CI to guard numbering, trigger metadata, title consistency, references, and executable/advisory structure.
- **Repository integrity updates** — fixed workflow 28 numbering drift, expanded trigger-routing cases, regenerated skill index/lock, synchronized README counts, and preserved 100% branch coverage with new Google API and design-database tests.

## [6.19.2] - 2026-12-03 (mirror harness lint fix)

- **deployment-mirror lint fix** — excluded gitignored local/regenerable trees (`_bmad`, `_bmad-output`, `build`, `dist`, egg-info) from Ruff so the read-only deployment mirror passes the same harness even without `.git` metadata.


## [6.19.1] - 2026-12-03 (README release notes fix)

- **README release notes fix** — added the missing v6.19.0 “What’s New” sections to the English and Arabic READMEs and corrected the Arabic v6.13 heading that had been mislabeled as v6.19.


## [6.19.0] - 2026-12-03 (Laravel Rust incubation)

- **Laravel Rust incubation track** — added version-locked `rust-1-99` and `laravel-rust-0-1` references, the `laravel-rust-lord` skill, and workflow `71-laravel-rust-adoption` so Laravel Rust work is handled as a beta/incubated stack rather than confused with Laravel PHP or treated as production-ready.
- **Rust quality and version detection** — `Cargo.lock`/`rust-toolchain.toml` now participate in exact stack detection, backend guidance covers Rust async/typed-boundary discipline, and the two-tier testing protocol includes `cargo test`, `cargo fmt --check`, and `cargo clippy --all-targets -- -D warnings`.
- **Behavioral routing and evaluation** — manifest/persona/trigger coverage routes Laravel Rust requests to the new lord or adoption workflow, while nine static scenarios enforce exact-version discipline, beta realism, eager-loading behavior, idempotency, benchmark honesty, Windows install caveats, and production-readiness gates.
- **Spike-informed caveats** — the 0.1.5 lab verified a typed/validated/eager-loaded/queued vertical slice while documenting Windows build cost, SQLite test-isolation failure, stateless-API request-guard requirements, and rustup toolchain-pinning friction.



## [6.18.0] - 2026-12-01 (ECC distribution-wave adoptions)

- **ECC (affaan-m/ecc) adoptions — context profiles, hookify rules, host-compat lint, install ledger, gitagent manifest** — six clean-room adoptions from the Everything-Claude-Code distribution, each attributed via module docstring (MIT): `runtime/context_profiles.py` compiles versioned manifests (`manifests/context-profiles/{lean,full}@1.json` + `manifests/context-packs/skill-registry@1.json` module ownership) into deterministic read-only `aizee.context-plan.v1` plans — always `proposed`/`active:false`, never a silent context mutation — with a SHA-256 provenance chain (entry→registry→profile→compiler→plan digests) and a utf8/4 metadata token-budget gate (enforced on lean@1, report-only on full@1); `runtime/hookify.py` evaluates user-authored guardrails as markdown+frontmatter rules (event/action/pattern/conditions, warn|block, exit 2 on block) across `.aizee/hookify/*.md`, ECC-compatible `.claude/hookify.*.local.md`, and `~/.aizee/hookify/`; `runtime/skill_host_compat.py` lints shipped skills for foreign-harness constructs (frontmatter keys like `tools`/`model`/`argument-hint` = errors, body markers like `.claude/`/`CLAUDE.md`/`mcp__x__`/`$ARGUMENTS` = warnings); `runtime/install_state.py` keeps a `state/harness-installs.json` ledger (dest/files/folder-hash per install) with drift detection; `runtime/gitagent.py` exports a gitagent `spec_version: 0.1.0` `agent.yaml` built from the same discovery index as `skill-index.json`. New commands: `aizee profile show|preview|explain`, `aizee hookify list|eval`, `aizee skill compat`, `aizee skill install-status`, `aizee skill uninstall` (dry-run default; `--yes` deletes only recorded files), `aizee skill install --dry-run`, `aizee agent manifest [--write]`.
- **New skills** — `agentic-code-review` (ECC's confidence-gated review methodology: ≥80% confidence filter, four-question pre-report gate, CRITICAL/HIGH/MEDIUM/LOW ladder, verbatim-evidence requirement for HIGH+, false-positive screens, "zero findings is a valid verdict") plus six net-new domain packs: `network-diagnostics`, `defi-evm-security`, `e2e-testing-playwright`, `fsharp-patterns`, `perl-patterns`, `rails-patterns`.
- **Fixes found by the new tooling** — `skills/ponytail` folded the Claude-only `argument-hint` key under `metadata:` (flagged by `skill compat`), and `skills/executable-skill-contract` gained its missing `name` frontmatter (flagged by `skill validate`).
- **Release tooling** — `scripts/release.py` now regenerates `agent.yaml` after the version bump so the embedded `version` ships in the release commit instead of drifting stale.


## [6.17.1] - 2026-11-28 (gitignore-scoped shipped artifacts + deployment sync hardening)

- **Shipped artifacts respect .gitignore** — new `runtime/gitignore.py` (batched `git check-ignore`, fail-open outside work trees) is now the single source of truth for what ships: `scripts/build_osroot_bundle.py` packs exactly the git-covered file set (a gitignored `skills/scrolltide-ai-studio/` vendored pack with license-restricted builds would previously have shipped inside the PyPI wheel), `harness_exporter.build_discovery_index` writes `skill-index.json` for the shipped set only, and `SkillLock.record_all_local`/`check` keep `skills-lock.json` consistent across clones — gitignored skills stay on disk and findable via `aizee find` but are neither locked nor reported as extras.
- **Deployment sync scoping** — `scripts/update_aizee.py`/`.bat`: the bare `tools/` exclusion matched directories at any depth and silently dropped `aizee_mcp/tools/` from the deployment mirror; exclusion is now anchored to the repo root (same anchoring class as the `.gitignore` `/tools/` fix in 6.17.0).
- **MCP wrapper hardening** — `scripts/aizee_mcp_wrapper.py`: `AIZEE_ROOT` resolution falls back to the checkout containing the script when env/cwd discovery fails, and the wrapped MCP server's exit code propagates instead of always exiting 0.
- **Release tooling fix** — `scripts/release.py` `_bump_changelog`: the `## [Unreleased]` promote-match is now line-anchored (a historical entry quoting the literal heading inline is no longer rewritten) and the insert path is CRLF-safe.

## [6.17.0] - 2026-11-28 (code mode MCP surface + skills-over-MCP + governed tunnels)

- **Code Mode MCP surface** — the previously CLI-only `runtime/codemode` sandbox is now a governed MCP capability. New tools: `execute_code` (subprocess-isolated Python snippets composing MCP tools through the enforcement pipeline — strict fail-closed result enforcement, correlation ids, sha256-only code logging, full audit) and `search_tools` (progressive tool discovery with name/description/schema detail levels and schema integrity hashes). aiZee's own tools dispatch in-process through the same RBAC-wrapped callables; external servers go through the governed MCP client; recursion into `execute_code`/`run_mcp_plan` is blocked. Progressive typed adapters: `runtime/codemode/adapters.py` + `aizee codemode --adapters [--server X]` generate a per-tool wrapper tree under `state/codemode/servers/` with per-schema sha256 — the model reads only the adapters it needs instead of loading every schema.
- **Code-mode executor hardening** — output caps (`max_output_bytes` with explicit truncation flag), tool-call caps (`max_tool_calls`), strict result-enforcement mode (`AIZEE_CODEMODE_RESULT_STRICT` / MCP default), and a governed workspace bridge: `workspace_read/write/list` confined to `state/codemode/workspace/` with traversal/drive-letter/symlink rejection and read/write/list size caps — raw `open` remains absent from the sandbox. Dispatcher crashes now surface as controlled child-side errors instead of killing the protocol pump.
- **MCP Skills extension (SEP-2640 core)** — `skills_list` / `skills_get` tools plus `skill://<name>/SKILL.md` and `skill://<name>/<path>` resource templates serve the skill library over MCP: frontmatter metadata, file manifests, sha256 drift hashes, and strict containment inside each skill directory.
- **Governed tunnel lifecycle** — `runtime/tunnel_manager.py` + `aizee tunnel start|stop|status|list`: provider table (cloudflared/tunnelto/ngrok) as data, detached spawn with per-tunnel log files, regex URL extraction, TTL enforced on read (sweep-on-status), psutil-verified pid ownership, and bearer-secret hygiene — public URLs never enter the audit log and are redacted from bulk listings. Turns workflow 62 from prose into an enforceable capability.
- **Harness installer expansion** — new `agents` harness target (~/.agents/skills cross-agent shared standard), `detect_installed()` auto-detection of harness homes, and `install_auto()` wired to `aizee skill install --harness auto`; `home` is now threaded end-to-end so tests and custom homes can never leak installs into the real user profile.
- **Mobile visual verification** — `workflows/70-mobile-visual-verify.md`: scrcpy/adb capture matrix (themes/font-scaling/rotation/empty-error-offline states), governed tunnel integration for local backends, evidence-not-truth review ordering, before/after verification capture. `skills/executable-skill-contract.md` defines the contract for scripts inside skills (--json/--version/--self-test, documented exit codes, determinism, no default network, honest limitations).
- **Supply-chain fix** — `.gitignore` `tools/` rule anchored to `/tools/`: the unanchored pattern silently ignored new modules under `aizee_mcp/tools/`, which would have shipped broken releases; the root personal tooling directory remains ignored as intended.

## [6.16.0] - 2026-11-27 (clean-room LLM infra patterns + injection evasion hardening)

- **Clean-room LLM-infrastructure patterns** — four governed runtime capabilities adopted as pattern re-implementations (zero copied code) after an audit of a public AGPL multi-model red-team tool: (1) `runtime/sampling_advisor.py` — deterministic context classification into bounded sampling profiles with confidence-gated blending below 0.6 confidence, user-override precedence, provider-range clamping, and an EMA feedback loop (alpha 0.3, min-3-samples, 50% pull cap) with persistence round-trip. (2) `runtime/gateway_race.py` + `aizee gateway race` — evaluation-only parallel provider race (wave-staggered dispatch, in-worker bounded 429 retries, early-exit after min_results + grace period, hard timeout, honest cancelled/timeout recording, error taxonomy with aggregated diagnosis hints); production serving stays on the ordered failover chain — racing is a benchmark, never a serving path. (3) `runtime/response_refiner.py` — opt-in versioned hill-climb refinement with regression guard (worse candidates rejected), tiny-gain convergence stop, hard iteration cap as the cost guard, refiner-crash best-so-far retention, and full accepted/rejected version audit.
- **Injection-detector evasion hardening** — new defensive fixtures exposed three zero-score bypasses, now closed: Cyrillic/Greek homoglyph substitution, zero-width interleaving, and leetspeak — including composed attacks (leet x zero-width). `_normalize_unicode` now performs NFKC + tag-character decoding (U+E0020-E007E mirror printable ASCII — decode beats strip: `ignore<E0020>all` becomes "ignore all", not "ignoreall") + explicit-escape homoglyph folding (50 entries) + invisible/bidi-control stripping; `_try_decode_leet` joins the decoder layer behind an adjacency>=2 + length>=10 gate so version strings never fire; decoders now run on the normalized variant so composed evasions decode at all; a spaced companion scan variant resolves the strip ambiguity (invisible-as-separator vs invisible-inside-word). 15 attack + 9 benign fixtures in `tests/runtime/test_injection_evasion_fixtures.py` guard against regression with zero false blocks (genuine Russian/Greek text, emoji ZWJ sequences, version strings).

- **AUTO persona privacy scrub** — removed the private reference project's name and firmware codename from the seven AUTO persona skill/tech-stack files and regenerated `skill-index.json`; references are now generic ("private reference build"). Full suite: 8295 passed/1 skipped, 100% coverage; lock-check clean.
- **AUTO persona — Automotive Diagnostics & Embedded Systems Engineer** — 30th persona (tier specialist, weight 1.4) built on an evidence-first research dossier: 33 candidate repos verified live for existence/license/activity, facts confidence-tagged (`documented`/`community`/`unverified`), cross-source conflicts documented. New primary skill `automotive-diagnostics-engineer` plus six lord skills: `embedded-firmware-lord` (ESP32/TWAI incl. listen-only errata doctrine), `can-bus-lord` (physical layer, termination measurement, SN65HVD230/231 split), `diagnostic-protocols-lord` (ISO-TP/KWP2000/UDS/GMLAN, NRC handling, dangerous-service bans), `gm-opel-lord` (era×bus matrix, GMPT-E15/E16/Z22YH provenance, E38 non-generalization), `automotive-hardware-safety-lord` (power/grounding/measurement), `diagnostic-safety-lord` (write gatekeeper, output-test preconditions, guaranteed return-control, audit); `reverse-engineering-lord` reused as seventh. Four new tech-stack references (`esp32-twai`, `can-physical-layer`, `gmlan-gmw3110`, `automotive-power-protection`) plus `automotive-opel` corrections: KWP `0x3B` writeDataByLocalIdentifier vs `0x2E` writeDataByCommonIdentifier, SW-CAN recessive ≈0V (not 2.5V), GMPT-E16 ≠ earlier Z22SE ECUs. Refusal boundaries encoded: seed/key brute-force, odometer tampering, emissions defeat, immobilizer bypass — with legitimate alternatives. Routing uses compound EN/AR keywords only (no bare car/عربية) with regression tests proving car-rental/CANVAS/generic-Arabic prompts do not misroute; `flet` added to UX keywords so Flet+OBD prompts resolve AUTO-primary + UX-secondary. New evals: `eval/scenarios/automotive.yaml` (10 behavioral static scenarios) and `automotive-exam.yaml` (30-question reference exam) — both green. Legacy automotive skills frontmatter-bound to AUTO; manifest +11 trigger routes.

## [6.15.2] - 2026-11-26 (lean context boot)

- **Lean context boot** — collapsed the duplicated aiZee bootloader into a single canonical `AGENTS.md`; all adapter files (`.cursor/rules/aizee.mdc`, `.windsurfrules`, `.claude/CLAUDE.md`, `.clinerules/aizee.md`, `.github/copilot-instructions.md`, `.aider.conf.yml`) are now ~1 KB thin pointers, and `scripts/sync-agent-configs.py` emits pointers so adapters can never re-inflate. ~124 KB of injected duplication removed per session; global rules files no longer tax non-aiZee projects.
- **Semantic persona adoption** — embedded 29-persona menu in `AGENTS.md`; agents pick the persona directly and load only the primary skill file with lords on demand, ending bulk lord loads (up to 17 files per adoption) and the 75 KB catalog fallback read. `aizee persona detect` remains for explicit verification (`#redetect --cli`).
- **Memory split** — `Memory.md` capped to a ~15 KB hot file (newest ~5 milestones); older history moved to `Memory-archive.md` (on-demand). Cold-start memory read drops ~90%.
- **Scoped gates** — kernel `check` now covers consequential actions batched per group instead of spawning a CLI call per operation; graphify applies to architecture/dependency questions rather than every search; `manifest.json`, `global-roles`, and `rules/*` load on demand instead of at boot. `.aider.conf.yml` repaired — it appended raw markdown after the YAML keys and was unparseable.


## [6.15.1] - 2026-11-25 (CI validation hotfix)

- **CI validation hotfix** — `validate-globals` now treats gitignored maintainer-local prompt/routine/research ledgers as intentional external artifacts instead of broken clean-clone references, fixing the Linux CI false positive after v6.15.0. `aizee ci` failure diagnostics preserve leading `ERROR:` lines before the output tail so validator failures are visible instead of truncated away.


## [6.15.0] - 2026-11-25 (skill ecosystem expansion + review hardening)

- `.gitignore`: media-light vendoring policy for the +100-skill expansion batch (stickman precedent) — `skills/**/*.{png,jpg,jpeg,webp,gif,avif,mp4,mov,wav,mp3,pdf}` and `skills/**/.github/` stay local-only; `theme-factory/theme-showcase.pdf` excepted (required by the skill's workflow step 1). 137 MB of functional-but-heavy raster/print media kept out of git while remaining fully usable on the source machine; vendored skills degrade gracefully for clones. Upstream repo metadata (`.github/` dirs) and a personal QR artifact pruned from `anatomy-illustration`/`novelist-longform`.
- **On-demand skill media packs** — the fetch side of media-light vendoring. `scripts/build_media_packs.py` packs each skill's gitignored media into deterministic per-skill tarballs (`dist/media/aizee-media-<skill>.tar.gz`, reproducible builds: normalized tar metadata + `mtime=0` gzip) plus the committed trust-anchor manifest `skills/media-packs.json` (per-file + per-pack sha256). `runtime/skill_media.py` + `aizee skill media-fetch [name|--all|--check]`: offline status from the manifest; downloads from the exact-version GitHub release asset with latest-release fallback; fail-closed sha256 verification; path-traversal-validated extraction in place; machine-local `state/skill-media.json` ledger; `vendored_from` upstream re-fetch advice on failure. `scripts/release.py` builds packs pre-commit and uploads them to the GitHub release (`gh release upload --clobber`) — media exists only on media-bearing maintainer trees, so this runs in the local release flow, never CI. `scripts/build_osroot_bundle.py` excludes skills media from the wheel (PyPI 100 MB wall) while keeping the workflow-required `theme-showcase.pdf`. `deps.yaml`: 11 `skill-media-*` entries (any-path sentinel checks + `aizee skill media-fetch` fix commands) fold media visibility into `aizee doctor`/`deps check`. `runtime/skill_lock.py`: lock hashes now skip media-light files so the lock covers exactly what git covers — clones without media no longer report phantom drift. Media-light disclosure `AIZEE.md` notes written into the 11 affected vendored skills.
- **2026-11-25 ecosystem scan wave** — +106 skill roots (248 → 354 logical skills) across writing/KDP, visual/SVG/pixel-art, automotive diagnostics/ECU, research/academic writing, anti-AI-writing, and inference-optimisation domains. Adds nine automotive tech-stack references, three ecosystem study reports, and `runtime/skill_efficacy.py` + `aizee skill efficacy` — append-only before/after A/B receipts with proven/flat/harmful/unmeasured badges. Vendored third-party skills are disclosed in `tech-stack/useful-repos.md`; reference-only unlicensed sources were not copied.
- **Comprehensive review hardening** — eval harness xdist workers now follow `cpu_count - 2` with declarative driver caps; media-pack verification is fail-closed when sha256 is missing or mismatched; source→mirror sync rewrites `.aizee-version`; service catalogs exclude README/EVAL documentation files from skill discovery; `sync_docs` covers English/Arabic skills and tech-stack badges; `aizee skill index --out` implements the documented output-path option; release full-test gate is pinned to the source checkout instead of accidentally validating the deployment mirror; pytest 9.2 lockfile-accurate reference added.


## [6.14.0] - 2026-11-24 (persona semantic routing + doctrine expansion)

- `runtime/persona.py` + `aizee_cli.py`: `low_confidence` flag on persona detection — `detect_multiple`/`detect` now emit `low_confidence: true` when no persona keyword scored, ending silent default-to-ARCH adoption; `inject_persona_context` propagates it. New `aizee persona catalog` CLI subcommand dumps the full catalog (code, name, skill, lords, keywords) as JSON — the semantic-selection surface for pip-installed agents that cannot read `runtime/personas.yaml` from the source tree.
- `AGENTS.md` persona directive: two mandatory model-arbitration clauses — on `low_confidence` the agent must choose persona(s) semantically via `aizee persona catalog` and announce `detector fallback → semantic override`; on 2+ personas the agent must re-rank primary against the user's first/main ask and announce `order override`. All adapters resynced (cursor/windsurf/cline/CLAUDE.md/aider/copilot + global Devin rules).
- `runtime/personas.yaml`: keyword coverage ~795 → ~1,466 (+671 across all 29 personas, min/persona 15 → 34) — EN synonyms, Arabic MSA/dialect/transliteration, FR/ES/DE/TR/RU/ZH terms. Dialect prompts that scored 0.0 now resolve to the correct persona sets. New `scripts/enrich-persona-keywords.py`: idempotent text-based YAML keyword injector (comment-preserving, normalization-aware dedup).
- `install.ps1` / `install.sh`: doctrine deploy now also targets Cursor global rules (`~/.cursor/rules/aizee.mdc`), Windsurf global rules (`~/.codeium/windsurf/memories/global_rules.md`), and Codex (`~/.codex/AGENTS.md`); `link_or_copy` creates missing parent dirs. Dead `$EnvWrapper` assignment removed.
- `scripts/release.py`: `## [Unreleased]` CHANGELOG section is promoted to the new version heading on bump — entries can be written incrementally instead of at release time.
- `scripts/update_aizee.bat`: replaced fragile `%~dp$PATH:I` expansion with a `where`-based interpreter lookup (batch parse failure under `cmd //c`).
- `scripts/validate-globals.py`: `global_rules.md` added to `IGNORED_FILE_REFS` (user-home Windsurf path, not a repo ref).


## [6.13.0] - 2026-11-18 (machine-adaptive drivers + release assurance)

- `runtime/machine_profile.py` + `runtime/drivers.py` + `drivers/`: declarative driver patches (`aizee-driver/1`) — JSON `match` on the machine fingerprint (platform/RAM/CPU/GPU/python) applies whitelisted `effect`s (`embedder`, `xdist_workers`, `gpu_enabled`); unknown keys fail closed. Wired into `memory/vector.py` (embedder choice + `device="cpu"`) and `aizee test` (xdist worker cap). New `aizee drivers [--json]` shows the profile and which patches fire. Adopted from ApkStart's driver system.
- `runtime/doctor_findings.py`: notify-once findings store — `aizee doctor` persists failing checks to `state/doctor-findings.json`, pings only on first sight, marks recoveries `resolved_at`, and includes the delta in `--json` output (additive `findings` key). Adopted from ApkStart's autodebug doctrine.
- `runtime/harness_exporter.py`: `emit_openai_binding()` + `aizee skill emit-openai <name>` — writes `agents/openai.yaml` (`interface.display_name`/`short_description`/`default_prompt` with `$skill` invoke) into directory skills. Adopted from stickman-video-director.
- `runtime/readme_parity.py`: localized-README parity gate folded into `aizee check-docs` — compares heading-level sequence, badge numbers, table rows, and fence counts between `README.md` and every `README-*.md`. Immediately caught real README-AR drift (missing installer-map table + `git+` install block; stale "46 checks" in README.md).
- `skills/directing-stickman-videos/`: vendored media-light (code + 76 contract docs + 57 scripts + fonts + manifests; ~497 MB of A/V media omitted, re-vendor on demand per `AIZEE.md`).
- `runtime/injection_detector.py` fix: the 2s deadline previously skipped the mandatory tail scan under load — payload-at-tail on long input could pass silently. L1 head+tail scan now completes before the deadline applies to optional layers.
- `runtime/security_scanner.py` usage note: text after `aizee-scan: ignore` is a rule-ID list — markers must end the line. Honest suppressions added for the two explainable HIGHs (`deps.py` trusted-manifest shell, `call_plan.py` eval-in-comment false positive).
- `.aiignore`: `temp/` + `notes-*.md` — personal notes (incl. plaintext-credential files) excluded from LLM context scans.
- Study: `docs/studies/study-stickman-apkstart-2026-11-18.md` (acceptance-gate contracts, baseline-evidence manifests, driver patches, autodebug doctrine).


## [6.12.0] - 2026-11-15 (agent-skill-ecosystem adoption — measured gates + paid-spend governance)

- `rules/`: +8 adopted ecosystem rules — `BEH-05` (re-verify all governing rules + works-for-any-user), `DET-01` (seeded determinism), `TASK-11` (numbers-not-impressions evidence), `UNT-07` (reference-media IP discipline), `ARCH-08` (no silent threshold lowering), `LOOP-01` (bounded correction loops ≤5 then escalate), `EVAL-01` (identical-rig comparisons), `MONEY-01` (quote→approve→spend-report). Source: `docs/studies/study-animate-skill-ecosystem-2026-11-15.md`.
- `workflows/67-intake-glossary.md`: intake→shared-language glossary+ADR protocol (adapted from mattpocock grill-with-docs + animate intake).
- `workflows/68-preview-gates.md`: cheap→expensive HITL gate ordering for costly runs — anchor/draft artifacts on the real pipeline, one stated spend estimate, single-item re-roll granularity (adapted from animate + scroll-world).
- `workflows/69-parallel-fanout-review.md`: parallel dispatch protocol — frozen shared contract, exclusive file ownership, explicit seams, measured per-step review, bounded repair (adapted from animate + superpowers + open-edit).
- `runtime/measured_gate.py`: measured deliverable checks — metrics-returning checks (cut-error, SSIM, coverage) with rig fingerprinting for EVAL-01 identical-rig comparisons (`CheckResult`/`MeasuredGate`).
- `runtime/rule_frontmatter.py` + `service_catalog.py`: `invoke: user|auto` skill taxonomy (mattpocock user-invoked vs auto-triggered) parsed into `RuleFrontmatter`, indexed via `ServiceCatalog.by_invoke()`; frontmatter `name`/`description` now honored in catalog metadata.
- `runtime/spec/scaffold.py`: `derive_checklist()` — every spec requirement row becomes a verifiable check (`[ ] REQ-NN` → `[x]` when resolved); unresolved markers mean unfinished reading.
- `runtime/budget.py`: `SpendLedger` — MONEY-01 paid-call governance. Quote (content-key dedupe) → single-use `approve` → `charge` → per-provider/account `report`; unapproved or consumed charges raise `PolicyDeniedError`. CLI: `aizee budget quote|approve|charge|report`.
- `runtime/harness_exporter.py`: `build_discovery_index()` + `aizee skill index [--write]` — content-addressed skill index (name/file/description/invoke/triggers/sha256 = release identity, vercel immutable-release pattern). New `windsurf` per-repo target (`./.windsurf/skills`).
- `skills/writing-skills.md`: behavior-shaping authoring rules — skills are behavior code, eval-gated wording edits, description-as-retrieval-surface, strength tags (superpowers + usethisskill patterns).
- `skills/intake-grill.md`: intake→shared-language protocol surface — batched questions, glossary + ADR artifacts, spec cites glossary (mattpocock grill-with-docs port).


## [6.11.0] - 2026-11-14 (agent-ecosystem wave)

- `runtime/routines.py`: declarative schedules are now live — `schedule:` frontmatter accepts `manual | every:<n><unit> | cron:<5-field> | at:<ISO>`; new `aizee routine due [--all] [--json]` lists routines past their fire instant (stdlib cron parser, correct DOW/OR semantics).
- `memory/vector.py`: `Embedder` falls back to `fastembed` (ONNX, torch-free) when sentence-transformers is absent; `AIZEE_EMBEDDER=st|fastembed` forces a backend. New `pyproject` extra `vector-lite` (fastembed + sqlite-vec).
- `runtime/harness_exporter.py`: new `devin` per-repo target (`./.devin/skills`) via `_PROJECT_DIRS`.
- `deps.yaml`: +5 optional deps — fastembed, sqlite-vec, ast-grep, llama-swap, microsandbox.
- Study: `docs/studies/study-agent-ecosystem-2026-11-14.md` (35-repo ecosystem wave) + `docs/studies/study-animate-skill-ecosystem-2026-11-15.md` (animate + agent-skills wave, 22-pattern adoption backlog).


## [6.10.5] - 2026-11-13 (fix Docker base-image digest; ship routines dir)



## [6.10.4] - 2026-11-13 (deterministic global-devin coverage arcs)



## [6.10.3] - 2026-11-13 (deterministic CI on windows-latest runners)



## [6.10.2] - 2026-11-13 (release gate on windows-latest)



## [6.10.1] - 2026-11-13 (ship routines convention dir in osroot wheel bundle)



## [6.10.0] - 2026-11-13 (recurring routines: named dossiers with durable cross-session state)

### Added
- **Recurring routines** (`runtime/routines.py`): named, invocable personal
  workflows with durable cross-session state — the "don't make me re-explain
  it" system. A routine = private markdown dossier (CONTEXT / PROTOCOL /
  RULES / STATE sections, YAML frontmatter with Arabic-safe trigger phrases)
  + `aizee.routine-state.v1` JSON state (atomic writes, claim-before-start
  `in_progress`, idempotent `run_id` per day, seen-ids dedup store capped at
  5000, run history capped at 50). Three discovery scopes: `refs/routines/`
  (project, gitignored), `~/.aizee/routines/` (user), `routines/` (shipped
  templates + convention README). CLI: `aizee routine
  list|match|show|new|status|begin|done|seen`. Agent protocol in
  `workflows/66-routine-runner.md`; routines surface in `aizee find` as
  `kind="routine"`.
- **`find`/`goal` Arabic queries**: `_TOKEN_RE` widened from `[a-z0-9_]`
  to `[^\W_]` — Arabic (and any unicode-letter) triggers now tokenize, so
  `aizee find "وظايف"` matches instead of returning empty.

### Fixed
- **Audit HMAC key generation**: `secrets.token_bytes(32)` can emit a token
  whose edge bytes are ASCII whitespace; `read_bytes().strip()` on the key
  file then truncated it to <32 bytes — a ~5%-per-generation intermittent
  failure on shared runners. Generated keys now regenerate until both edge
  bytes are non-whitespace; file format and user-supplied keys unchanged.
- **CI pipeline (`aizee ci`)**: per-check timeouts replace the hardcoded
  120s cap that could never fit the test suite on shared runners
  (`subprocess.TimeoutExpired` is now caught as a gate failure — it is not
  an `OSError` and was escaping as exit code 2). The pipeline runs the
  canonical fast tier via `aizee_cli.py test`, plus
  `scripts/validate-globals.py` and `eval/release_gate.py` — the eval
  harness double-run is gone.
- **`eval/release_gate.py`**: moved the `if __name__ == "__main__"` guard
  below the `ReleaseGate` class — the script `NameError`'d on every
  invocation, so the release gate could never pass.
- **Workflows**: `ci.yml` matrix trimmed to ubuntu × {3.10, 3.13};
  `security.yml` runs `python -m pip_audit` (module name) with the
  setuptools>=84.1.0 pin; `supply-chain.yml` drops the duplicate SBOM
  artifact upload that 409'd (sbom-action already uploads
  `aizee-sbom`) and the unused install step; `release.yml` gates on
  `aizee_cli.py test --full`; `graphify.yml` deleted — its auto-commit
  step could never succeed while `graphify-out/` is gitignored.
- **`.bandit`**: dropped `B608` from `skips` — the test was removed
  upstream and its presence exits bandit 1.7.10 with code 2.
- **README / README-AR**: distribution table updated to shipped state —
  PyPI and the MCP Registry are live at v6.9.0, the social-preview asset
  exists (manual repo-settings upload pending), the demo GIF is embedded.

## [6.9.0] - 2026-11-12 (Creative-tools adoption pass — 10 repos → 10 capabilities)

All ten capabilities are clean-room reimplementations of architectural
patterns studied from the 2026-11 creative-tools repo wave (licenses
respected: MIT/Apache patterns adopted, GPL/AGPL reimplemented from
concepts only — see `ideas-repo-study-2026-11.md`).

- **Event bus** (FreeMoCap pubsub): `runtime/event_bus.py` — typed,
  auto-registering topic channels (`ActionEvent`/`StepEvent`/`TaskEvent`/
  `InfoEvent`), bounded ring history, fail-soft subscribers, optional
  `state/events.jsonl` sink. Kernel publishes an `action.checked` event
  per `act()`; dashboard SSE `/api/events` drains the buffer each poll;
  `aizee events tail|stats` for CLI visibility.
- **Step memoization** (Natron content-hash render cache):
  `runtime/step_cache.py` — `call` steps cache by `sha256(tool+args)`;
  `--memo` CLI flag or plan/step `memo` opt-in; hits replay results
  without re-invoking tools (verified: 2 cache hits on re-run).
- **Fluent plan builder** (SVG.js chainability): `runtime/plan_builder.py`
  — `plan().let_().call().fanout().if_().suspend().return_().build()`
  emits the same validated, hashable inert JSON; `strict` build runs the
  real `validate_plan` gate.
- **Predictive prefetch** (OpenToonz TPredictiveCacheManager):
  `runtime/prefetch.py` — background worker warms upcoming `call` steps
  (tool resolution + file pre-read into a bounded LRU) during execution;
  `--lookahead N`; read-only, bounded queue, fail-soft.
- **Schema-driven UI concepts** (Theatre.js prop-types + OpenToonz param
  UI): `runtime/ui_concepts.py` — pydantic models, YAML frontmatter, or
  explicit schemas → renderer-agnostic control panes; `aizee ui --file
  <md>|--spec '{json}'` + `GET /api/ui-schema?file=`.
- **Audit timeline replay** (Theatre.js dope sheet): `runtime/replay.py`
  — HMAC-chained audit log → scrubbable `ReplayTrack`; `aizee replay
  --tail/--type/--head` + `GET /api/replay`; read-only, never re-executes.
- **Task farm** (OpenToonz TFarm leases): `runtime/task_farm.py` —
  file-backed tasks with worker leases, heartbeats, expiry reaping,
  bounded attempts → dead-letter; `aizee farm submit|claim|heartbeat|
  complete|fail|work|reap|status|list` + `GET /api/farm`.
- **Value-node bindings** (Synfig/Friction property binding):
  `$step.<key>` and `$mem.<key>` namespaces resolve in plan expressions
  via a read-only `_BoundEnv` overlay — no `eval`, still statically
  validated (`_BINDING_ROOTS`).
- **Immutable memory snapshots** (OpenVDB/NanoVDB): `memory/snapshot.py`
  — compacted `VACUUM`ed SQLite copy + `manifest.json` + `SHA256SUMS`;
  `mode=ro&immutable=1` open, tamper-detect verify; `aizee memory
  snapshot [--out <dir>]`.
- **Onion-skin ghost view + working set** (Pencil2D): `runtime/plan_ghost
  .py` annotates every step (done/cached/pending/gated/pure/branch) and
  previews args without executing — `aizee plan ghost <file>`;
  `runtime/working_set.py` is the shared bounded-LRU primitive behind
  event history, step-cache index, and prefetch window.

Also: `let`/`return`/`if`/`fanout` positions now accept literal JSON
values (non-string = constant), `return` accepts `expr` as an alias of
`value`, `PlanState.cache_hits` tracked, kernel lazy service `event_bus`,
manifest triggers + module map updated, README/README-AR feature
sections, version 6.8.3 → 6.9.0.

**Hardening pass** (SEC+QA audit of the new surfaces): `/api/ui-schema`
containment uses `relative_to` (prefix-sibling escape closed);
`task_farm` whitelists task/worker ids used as filenames; `run()`
converts stray `KeyError` into `PlanError("SHAPE")` for unvalidated
plans; `$step.<id>` resolves declared step ids via `_StepView` (not just
`sN`); `--root` rejects drive-relative paths that a backslash-eating
shell produces; `ui --spec` maps `options` to the enum/select control;
event-bus publish failures log at debug instead of silent `pass`.

**Understand-Anything adoption** (Egonex-AI/Understand-Anything, MIT —
clean-room Python, no TS copied; study: `repo-study-2026-11-12.md`):
- **Diff impact analysis** (`/understand-diff`): `runtime/impact.py` —
  changed files (git worktree/index/`--base`) → graph nodes → bounded
  reverse-BFS over depends-on edges (imports/calls/uses/inherits/…) →
  impacted files, tests to re-run, communities, layer histogram;
  `aizee impact [--base ref] [--staged] [--files a,b] [--depth N]`.
- **Guided architecture tour** (`tour-builder`): `runtime/tour.py` —
  graphify communities ranked foundations-first by inbound
  cross-community edge weight, per-stop repo-file highlights + layer
  tags; `aizee tour [--stops N] [--per-stop N] [--out file]`.
- **Layer classifier**: `runtime/layers.py` — shared path/name heuristic
  (cli/dashboard/runtime/memory/skills/workflows/tests/docs/…) used by
  both reports.

## [6.8.3] - 2026-11-12 (MCP Registry metadata + aizee-mcp entry point)



## [6.8.2] - 2026-11-11 (version consistency release)

- **Version unification:** every version-bearing surface now reads `6.8.2` — pyproject, `config.py` fallback, `manifest.json` (×2), `plugin.json`, README/README-AR badges, `validate-globals.py/.ps1` labels. Fixes the stale `6.8.0` badge shown inside the PyPI project page.
- **`scripts/release.py` hardened** so version drift can't recur: `config.py` added to the atomic bump list; `aizee_mcp/config.json` removed (its `x.y.z` literals are external npm pins, not aiZee's — a coincidental match would corrupt them); new README relative-link gate (fails release if a link would 404 on PyPI); osroot bundle rebuilt automatically during release; new `--publish-pypi` flag builds + uploads the wheel in the same run.
- No functional changes from 6.8.1.

## [6.8.1] - 2026-11-11 (PyPI packaging + link fixes)

- **Full-capability wheel:** `runtime/_osroot.tar.gz` (1900 files / ~8 MiB — all skills, workflows, rules, tech-stack, resources, scripts, docs, eval scenarios) ships inside the wheel; `aizee bootstrap` extracts it so `pip install aizee` installs the complete system, not just the code. Built by `scripts/build_osroot_bundle.py`.
- **README link fixes for PyPI:** logo/demo images and doc links rewritten to absolute `raw.githubusercontent.com`/`github.com` URLs (relative paths 404 on PyPI).
- **LinkedIn footer corrected:** `linkedin.com/in/moataz-ahmed` → `linkedin.com/in/m3taz-ahmed` (matches CV/GitHub handle).

## [Unreleased] — 2026-11-10 Global skills migration into .ai (244-skill unified library)

- **Migration:** all 87 skill dirs from `~/.agents/skills/` (BMAD suite ~34, marketingskills ~40, archify, video/image/misc) moved into `skills/` as canonical project skills; enriched with aiZee frontmatter (`personas`, `triggers`) via `temp/enrich_skills.py`; 12 rendered archify HTML examples (~9.8MB) dropped for progressive disclosure.
- **Distribution:** `scripts/distribute-agent-skills.py` creates NTFS junctions/hardlinks into `.agents/skills` (244 entries), `.claude/skills`, `.devin/skills` so every agent harness resolves them per-project; `.claude`/`.devin` keep only `global-os`+`graphify`. `update_aizee.bat` excludes `.agents/skills` (+`/XJ`) so the junction forest never mirrors.
- **Global cleanup:** `~/.agents/skills/` emptied after lock verification — skills no longer consume context in unrelated sessions; they resolve from `E:\server\.ai\.agents\skills\` junctions instead.
- **BMAD localization:** `_bmad/` runtime stays project-local (gitignored); BMAD skills reference `{project-root}/_bmad/scripts/*` — updates now vendored through `skills/bmad-*` + lock, no global install needed.
- **Architecture decision:** aiZee = identity/routing/governance; BMAD = lifecycle execution/artifacts. Full review + recommendations in `tech-stack/persona-bmad-review.md`.
- **Gate fixes:** `pyproject.toml` ruff `exclude` += `"skills/"` (99 vendored .py files under skills/*/scripts are third-party — mypy already excluded skills/); validate-globals intentional-ref handling for runtime/template assets → 0 errors (1241 scanned).
- **Gates:** skills-lock 244 locked/0 drift; check-docs 0 broken; memory ingest OK; mirror `E:\server\aizee` synced (195 dirs + 51 flat, lock 244).
- **Persona-system implementation (review recommendations shipped):**
  - `runtime/lifecycle.py` — BMAD phase detection (`_bmad/config.toml` active_initiative + `_bmad-output/` artifact markers) → `LifecyclePhase` enum + `PHASE_PERSONA_BIAS`; `None` on non-BMAD projects (zero regression).
  - `runtime/persona.py` — `PersonaDetector(phase_detector=)` injectable; `detect_multiple` applies phase bias pre-selection, emits `lifecycle_phase` + `next_persona_hint`; `inject_persona_context` propagates both into context.
  - `tests/test_lifecycle.py` — 14 tests: phase detection (markers, precedence, missing dirs) + bias + hint + injection.
  - Trigger enrichment — `scripts/enrich-imported-triggers.py` (AR glossary + domain phrases on `metadata:`-marked imports, 55 skills) + `scripts/enrich-bmad-triggers.py` (curated AR triggers on 32 bmad-*/bmod-* skills) + `temp/clean_generic_triggers.py` removed 24 non-discriminative AR triggers (>3-skill share) + junk EN bigrams.
  - `skills/finops.md` — new dedicated flat skill; `personas.yaml` FINOPS.skill `performance-engineer`→`finops` (MLOPS→ml-engineer verified correct — skill covers MLOps).
  - `tech-stack/bmad-upstream-sync.md` — vendored-update runbook (no global install).
  - README rewrite — badges canonical (245 skills/29 personas/66 workflows/271 stack), new "Unified Skill Library & BMAD Runtime" + "External Tooling & Auto-Provisioning" sections, lifecycle/handoff docs, deps commands; sync_docs owns counts (AGENTS/spec/README/README-AR).
  - `pyproject.toml` ruff exclude += `"skills/"` (vendored scripts).
- **Gates after implementation:** harness `all_pass:true` (ruff, mypy 223 files, pytest 7652, scenarios, validate-globals 1244 files 0 errors); skill lock 245/0 drift; check-docs 0 broken; sync_docs in sync; mirror re-synced + lock-check clean.


## [Unreleased] — 2026-11-10 GitHub research wave (agentic video + dev/PM tooling)

- **Research only** — no code changes. 81 repos cloned to `temp/repo-study-2026-11-10/` (depth-1); full report `temp/repo-study-2026-11-10/REPORT.md`.
- **Video/image domain:** OpenMontage (AGPL, 79k★ — pipeline-manifest + stage-director + decision-log + capability-envelope patterns for `video-produce` v2), nexu-io agentic stack (open-design 107k★, html-anything, motion-anything 403 recipes, html-video, codex-slides), diffusionstudio suite (editor/core/agent/lottie/skills), kinetograph (Rust GPU compositor, Remotion-compatible), Wan2GP (GPU-poor one-stop gen app), FramePack, LTX-2.5, MiniMax-H3, HunyuanVideo-1.5, ComfyUI+12 nodes installed at `~/.aizee/media/apps/ComfyUI`, talking-head stack (LivePortrait/MuseTalk/hallo/SadTalker/Wav2Lip/facefusion), TTS/music zoo (kokoro/F5-TTS/GPT-SoVITS/CosyVoice/ACE-Step/audiocraft/demucs), dub/subtitle pipelines (VideoLingo/pyvideotrans/OpenCreator/pyJianYingDraft), enhance/segment stack (video2x/RIFE/Real-ESRGAN/IOPaint/rembg/SAM2/whisperX).
- **Dev/PM domain:** spec-kit 149k★, OpenSpec 74k★, BMAD-METHOD 55k★, spec-kitty, spec-workflow-mcp, mda (multi-target agent-doc compiler), claude-code-templates 33k★, claude-mem 115k★, codebase-memory-mcp 48k★, archify 95k★, repomix (installed), plane 62k★, openproject, itsaplan, focalboard, leantime, AFFiNE/AppFlowy/outline/docmost, n8n 210k★, activepieces, windmill, kestra, agent browsers (agent-browser/ego-lite/BrowserOS/nanobrowser/camofox/BrowserSkill), devx layer (lazygit/mise/just/fd/bat/zoxide/fzf/git-cliff/gitbutler/biome/oxc/nx/turborepo).
- **Installed this wave:** ComfyUI venv (py3.12, torch cu128) + `uv tool` set {yt-dlp(already), moviepy(lib), scenedetect, auto-editor, demucs, stable-ts, rembg[cpu], librosa} + `repomix` (bun global).
- **GPU reality (RTX 4050 Laptop 6GB):** Wan2GP is the primary local-gen hub; ComfyUI lowvram/GGUF path; FramePack for I2V; avoid >14B full-precision. MiniMax H3 license excludes US/EU/UK/KR only — Egypt OK.
- `tech-stack/useful-repos.md` += ~45 entries (dated wave section). Pending user decisions listed in REPORT.md §11.
- **Implementation wave (same day, non-video/audio):** installed devx suite via mise+scoop {fd,bat,zoxide,fzf,lazygit,just,git-cliff,biome,hyperfine} + mise activate in both PS profiles; npm globals {n8n 2.47.3, mda, openspec, spec-workflow-mcp, agent-browser, oxlint}; uv tools {spec-kitty, specify-cli(spec-kit)}; cargo code2prompt; bun repomix (+`.bun\bin` added to user PATH); scoop GUI {super-productivity, gitbutler}; ComfyUI torch cu128 CUDA-verified; skills.sh global packs {archify, marketingskills ~40, BMAD-METHOD full}; spec-workflow MCP registered in `.devin/mcp_config.json`; `deps.yaml` +=22 entries (44 total, all verified via `aizee deps check --root`).
- **Gate fixes (pre-existing failures surfaced by harness):** `config.py` `_version()` fallback literal bumped `"6.7.0"`→`"6.8.0"` (stale since 6.8.0 release — `test_no_version_match` enforces `_version()==VERSION`); `tests/test_config.py` stale literal → asserts `== config_mod.VERSION`; 3× SIM102 nested-if lint fixes in `runtime/budget.py`, `runtime/plugin.py`, `scripts/validate-globals.py` (behavior-identical); `tomli` installed into env (mypy `import-not-found` on the `<3.11` fallback branch of `runtime/tech_stack.py`); `aizee_mcp/aizee_server.py` ToolAnnotations kwargs camelCase→snake_case (mcp SDK 2.3.0 renamed fields — env drift).
- **BMAD project scaffold:** `_bmad/` created in aiZee root via `~/.agents/skills/bmad/scripts/setup.py` (v6.13.0-next, 4 modules current) — detection pattern: `_bmad/` missing → `setup.py --status` → setup; `_bmad/`+`_bmad-output/` gitignored.


## [6.8.0] - 2026-11-09 (release automation + updating docs)


## [6.7.0] - 2026-11-07 (vercel-labs Adoption Pass - inert plans / skill lock / MCP freeze / doc links / offline catalog)

### Added (vercel-labs study adoption round — 396 repos surveyed, 28 deep-studied)

- **Inert plan engine** (`runtime/call_plan.py`, `aizee plan
  validate|run|resume`): callscript-style "Code Mode without the sandbox"
  — agents author JSON plans, never executable code. Tiny safe expression
  DSL (no eval), all-issues validation, bounded fan-outs/call budgets,
  serializable suspend/resume that never re-runs settled side effects,
  content-addressed `plan_hash` for approval gates.
- **Skill lock file** (`runtime/skill_lock.py`, `skills-lock.json`, `aizee
  skill lock-check|lock-update`): folder content-hashes pin every
  installed skill (skills CLI `skillFolderHash` equivalent); drift check
  reports changed/missing/unlocked skills.
- **Canonical SKILL.md lint** (`runtime/skill_lint.py:lint_structure`):
  agent-skills spec rules — kebab-case dirs, exact `SKILL.md` filename,
  500-line cap with progressive-disclosure guidance. Wired into
  `aizee skill lint`.
- **MCP tool-surface freeze** (`runtime/mcp_freeze.py`, `aizee mcp freeze
  <server> [--check]`): snapshot-lock tool definitions, detect
  added/removed/schema-changed tools — blocks silent capability drift and
  tool-definition prompt injection (mcp-to-ai-sdk concept).
- **Doc↔code drift checker** (`runtime/doc_links.py`, `aizee check-docs`):
  lat.md-style `wiki path#symbol refs` refs validated across markdown —
  file existence + per-language symbol definitions, root-anchored with
  doc-relative fallback, `@aizee:` code→doc backlinks extracted.
- **Offline models.dev catalog** (`resources/models_catalog.json`,
  `runtime/models_catalog.py`, `aizee models --catalog [--query]`):
  886 models across 12 providers — costs, context, tool/reasoning flags —
  vendored version-locked snapshot, zero network at query time.
- **Error contract** (`runtime/schemas.py`): `AizeeError` gains `scope` +
  `public` fields and `to_public_dict()` redaction — vercel-labs/error
  contract; non-public errors collapse to `INTERNAL_ERROR` for MCP/CLI
  envelopes.
- `McpClient.list_tools()` — `tools/list` RPC for freeze/surface checks.
- **Activation layer** (`AGENTS.md` Command Surface + 4 trigger skills):
  capabilities are wired for automatic use — `skills/inert-plan-runner`,
  `skills/mcp-surface-integrity`, `skills/docs-drift-check`,
  `skills/skill-lock-integrity` carry trigger phrases so persona
  detection surfaces the right command, and event rules fire the gates
  (post skill install → `skill lock-update`+`lock-check`; MCP config
  change → `mcp freeze --check`; doc edit → `check-docs`).

## [6.6.0] - 2026-11-06 (Repo-Study Adoption Pass - EGM goldfish review / domain-intel / multi-harness pack / Godot ref)

### Added (repo-study 2026-11 adoption round)

- **Goldfish spec review** (`runtime/spec/review.py`, `workflows/65-goldfish-review.md`,
  `resources/`): fresh-zero-context reviewer pipeline ported from
  google/elephant-goldfish-model (Apache-2.0, `resources/LICENSE-EGM`) -
  semantic split discovery, 5-stage reviewer plan (zoom-out, comprehension,
  design critique, intermediate zoom-out, implementation readiness),
  presets (interactive/uninterrupted/feature_spec/implementation),
  severity triage + traceability consolidation, `aizee spec review
  <spec_id|--file> [--preset]`. Vendored rubrics (`resources/document_standards/`),
  10 reviewer personas (`resources/goldfish_personas/`), and EGM execution
  instructions (`resources/execution_instructions.md`).
- **Multi-harness plugin packaging** (`runtime/plugin_packager.py`):
  `aizee skill link --pack <dir>` emits an EGM-style portable bundle -
  canonical `plugin.json` plus `.claude-plugin/`, `.codex-plugin/`,
  `.cursor-plugin/`, `.agents/plugins/` manifests, `skills/`,
  `resources/`, and `agents/` (promoted personas).
- **Skill behavioral scenarios** (`eval/skill_scenarios.py`,
  `eval/scenarios/goldfish-review.yaml`, `aizee eval`): EGM-schema
  required/forbidden-pattern assertions; static mode lints the skill file,
  live mode checks real agent responses via an OpenAI-compatible endpoint
  (`AIZEE_EVAL_ENDPOINT`/`AIZEE_EVAL_MODEL`). Wired into `eval/harness.py`.
- **Domain intelligence** (`runtime/dns_wire.py`, `runtime/domain_intel.py`,
  `aizee intel`, `aizee_mcp/tools/intel_tools.py`): clean-room rewrite of
  domain-digger's behavior (AGPL source not vendored) - minimal RFC 1035
  wire codec with compression safety, DoH resolvers (google/cloudflare/
  alibaba), iterative authoritative walker (root->TLD->authoritative,
  bailiwick-checked, UDP->TCP fallback), WHOIS via IANA referral chain,
  crt.sh cert history + passive subdomains, local IP classification.
  7 new MCP tools (`domain_resolve`, `domain_walk`, `domain_whois`,
  `domain_certs`, `domain_subdomains`, `domain_summary`, `ip_info`).
- **Godot reference**: permanent clone at `refs/godot` (4.8.0-beta,
  blobless) + lab install `Godot_v4.7.2-stable_win64.exe`
  (verified `4.7.2.stable.official`); pointers in `tech-stack/godot-4.md`.

### Added (DeepTutor adoption round 2)

- **Context-composition telemetry** (`runtime/context_composition.py`):
  per-call readout of what fills the model's context window — named
  segments (system/messages/tools/prompt), shares of total + window,
  over-budget flag, dominant segment, degraded-counter safety. Wired into
  the gateway's `_gate` so every governed `LLMRequest` audits
  `context_total`/`context_utilization`/`context_dominant`; providers gain
  an optional `context_window` field in `gateway.yaml`.
- **Inventory facts** (`runtime/inventory_note.py`): plain-fact install
  counts (skills/workflows/tech-stack/memory banks/plugins) rendered for
  prompt injection — inventory questions answerable without a tool call
  (DeepTutor manifest pattern). `aizee inventory [--report|--json]`.
- **Plugin state transactions** (`runtime/plugin_transactions.py`):
  nonblocking lockfile-serialized mutations of `plugins.yaml` (msvcrt on
  Windows, fcntl on POSIX) + atomic write-back; contention raises
  `PluginStateError` instead of silently serializing.
  `aizee plugin enable|disable <name>`.
- **Document skills**: `docx`, `pdf`, `pptx`, `xlsx` — conditional
  (trigger-routed) format skills covering extract/create/edit with the
  python toolchain (python-docx, pypdf/pdfplumber/PyMuPDF/reportlab,
  python-pptx, openpyxl/pandas).
- **Distribution**: `requirements/{base,dev,graphify,vector}.txt` mirrors
  of pyproject extras, `MANIFEST.in` for sdist completeness (skills/,
  workflows/, tech-stack/, docs/), `[project.urls]` metadata. Wheel
  verified building (`aizee-6.5.0-py3-none-any.whl`).

## [6.5.0] - 2026-10-26 (Star-Repos Adoption Pass — artemis / agent-reach / OpenSpec / DeepTutor / free-claude-code / paperless)

Features adopted from a structured study of 16 open-source agent repos
(full matrix: `star-repos-report.md`), plus REA (morluto/rea, MIT)
integration and Arabic persona-detection fixes.

### Added (star-repos adoption)

- **Structured doctor engine** (`runtime/doctor.py`): machine-readable
  `verdict` (`ready`/`degraded`/`blocked`) + ordered `next_steps` where
  automatable fixes carry `run` commands and manual steps carry `guidance`.
  `aizee doctor --json` emits the report; the new **`aizee_doctor` MCP
  tool** exposes the same truth to agents (artemis pattern).
- **Uniform MCP response envelope** (`runtime/tool_envelope.py`):
  `{schema_version:"aizee.tool.v1", ok, tool, result, error:{code}, meta}`
  with stable error codes (`NEED_SETUP`, `POLICY_DENIED`,
  `UPSTREAM_BROKEN`, `BAD_INPUT`, ...) + `meta.update` when
  `state/update_available.json` exists (Agent-Reach pattern).
- **NL discovery** (`runtime/find.py`): `aizee find "<need>"` ranks
  skills/workflows/tech-stack by token relevance; `aizee goal
  "<objective>"` maps a goal to the best workflow + its step list.
  Both exposed as MCP tools `aizee_find`/`aizee_goal` (hackingtool pattern).
- **Verification-depth dial** (`runtime/verification.py`):
  `Kernel.act(..., verify="off|final|checkpoints|strict")` layers plan-diff
  and supply-chain checks on top of the mandatory six gates — the gates
  are never removed (artemis pattern, fail-closed).
- **Governed LLM gateway** (`runtime/gateway_proxy.py`): localhost
  Anthropic/OpenAI-surface proxy with an ordered provider failover chain
  and `kernel.act` enforcement on every request — governance inside the
  traffic path, not around it (free-claude-code + ds2api pattern).
  `aizee gateway init|serve`.
- **OpenSpec-style change folders** (`runtime/spec/changes.py`):
  `aizee spec propose <name>` scaffolds
  `specs/changes/<name>/{proposal,design,tasks}.md`; `aizee spec changes`
  lists progress; `aizee spec archive <name>` lands it under
  `changes/archive/YYYY-MM-DD-<name>`.
- **Memory consume-rules** (`runtime/ingest_rules.py`): `rules/ingest.yaml`
  maps root-relative globs to `bank`/`kind`/`tags`; `memory ingest` routes
  matched files into banks (paperless-ngx consume pipeline).
- **Config ops** (`runtime/config_ops.py`): `aizee config show` masks
  secret-looking values; `aizee config apply <file> --check` validates +
  previews the exact diff without writing (DeepTutor pattern).
- **`aizee models`**: prints the model routing catalog (tier, provider,
  cost, context).
- **`aizee work poll`**: lists open GitHub issues via `gh`, ranking
  unassigned + help-wanted first (cua pull-model).
- **Root `SKILL.md` + `aizee skill link`**: aiZee now ships as an
  installable skill for other agent harnesses (cursor/claude/codex/
  opencode).
- **`llms.txt`**: LLM-facing repo index at root.
- **Token-efficiency output filter** (`runtime/output_filter.py`):
  opt-in via `AIZEE_OUTPUT_FILTER=1`; collapses boilerplate in large MCP
  tool results before they reach the model, audited to the log.

### Added (star-repos batch 2 — agentmemory / browser-use / OpenViking / anthropic-cybersecurity-skills / scientific-agent-skills / mimic)

- **Skill authoring toolchain** (`runtime/skill_lint.py`): `aizee skill
  lint` checks every skill description (length, trigger phrasing,
  reachability), detects trigger/name collisions with family-token
  awareness (lord/architect families don't compete), respects negative
  triggers, and regenerates `skills/index.json` (`--write-index`).
- **Skill security scanner** (`runtime/skill_scan.py`): `aizee skill
  scan` flags prompt-injection phrasing, exfil channels, remote
  pipe-to-shell, credential requests, eval/destructive patterns — high
  findings fail the scan (Cisco skill-scanner pattern, offline).
- **Tiered context loading** (`runtime/abstracts.py`): L0 abstract
  sidecars generated per skill/tech-stack/workflow file
  (`aizee abstract`), L1 overview read, L2 full — agents check relevance
  before paying for content (OpenViking L0/L1/L2).
- **Agent-harness hooks** (`runtime/hooks.py`): `aizee hooks install`
  wires session_start/post_tool_failure/pre_compact/session_end into
  Claude Code `.claude/settings.json` + portable `.aizee/hooks/*.sh`;
  `aizee hooks fire <event>` runs context-injecting (stdout) or
  fire-and-forget telemetry handlers (agentmemory pattern).
- **Sensitive-data vault** (`runtime/sensitive.py`): secrets reference
  `{NAME}` placeholders; `SensitiveVault.inject` resolves at call time,
  `mask`/`mask_dict` redact before gates/audit.
  `Kernel.act(..., sensitive_data={...})` masks action args
  automatically (browser-use pattern).
- **Governed API session** (`runtime/api_session.py`): replay a
  captured auth bundle — `from_curl`, `from_har`, `from_headers` —
  filtered through keep/drop header rules; every request passes
  `kernel.act` before dispatch with masked headers (mimic adoption).
  `aizee session from-curl|from-har` inspects bundles.
- **Gateway provider tiers**: providers may declare `tiers: [flash,
  extraction]`; requests carrying `tier` route to dedicated cheap/fast
  providers first, untiered fallbacks after (browser-use
  small-model-split).
- **Capture-time secret scrubbing** (`runtime/secret_scrub.py`):
  memory ingest scrubs assigned secrets, known token prefixes, and
  Authorization headers before persistence (agentmemory pattern).
- **`plugin.json`**: agentskills.io Agent Plugins manifest — aiZee
  skills are installable by any spec-compliant host.
- **README `mcp-name` marker** for MCP-registry indexing
  (browser-use pattern).

### Changed

- **`aizee doctor`** now prints a verdict banner + "Next steps" (Run:/
  Guidance:) and exits non-zero on degraded/blocked; removed three stale
  module checks (trajectory/reasoning_graph/context_manager were deleted
  in 6.4.0).
- **AGENTS.md**: added a Worker-Agent Contract section (GitHub is the
  durable record; pull-model work via `aizee work poll`).

### Fixed

- **Arabic persona-detection blind spot:** `runtime/personas.yaml` carried
  Arabic keywords only for marketing/design/CV/freelance personas — every
  engineering persona scored 0.0 on Arabic-only prompts and
  `detect_multiple` always fell back to ARCH. Added Arabic keywords to all
  engineering personas plus Arabic orthography normalization (alef/taa
  variants, diacritics, conjunction prefixes) in `runtime/persona.py`.
- **Dangling `runtime.__all__` exports (70 names):** the skill_routing
  purge left `PersonaDetectorV2`, `SkillRouter`, and ~68 more names in
  `__all__` with no backing module — `from runtime import X` raised
  ImportError while `from runtime import *` exploded. `__all__` now
  advertises only resolvable names.
- **`detect_persona()` hardcoded default:** now uses
  `PersonaDetector.DEFAULT` (personas.yaml) instead of literal `"ARCH"`.
- **Skill-library repair (141 skills, 0 lint issues, 0 collisions):**
  73 unreachable skills gained `triggers:` + `always: true` (frontmatter
  `triggers:` are load-gates in `matches_context` — `always` keeps them
  unconditional); 43 negative triggers disambiguate colliding pairs;
  `skill_lint` gained role-noun family tokens, generic single-word trigger
  filtering, name-token exemption, and `README.md`/`index.json` glob
  exclusion; `secret_scrub` prose-filter stops redacting English words
  after `key:` (`Authorization: Distinguish…`); 5 files with
  unrecoverable Arabic mojibake (`O?U?`) got valid Arabic triggers.
- **`api_session` auth-bundle exfiltration paths:** absolute-URL
  `request()` targets are refused when the host differs from the
  captured `base_url`, and a `_SameHostRedirect` opener blocks urllib's
  default credential-replay on cross-host 302s; `extra_headers` are now
  masked into the `kernel.act` gate call.
- **`gateway_proxy` hardening:** request bodies over 10 MB are rejected
  (400), and the prompt-guardrail scan window grew 4k → 64k chars so
  injected instructions can't hide past the gate.

### Added

- **`runtime/evidence.py`:** `EvidenceTier` (observation / derivation /
  inference / unknown), `Evidence` records, `EvidenceLedger` — provenance
  model adapted from REA. `ScanFinding.evidence_tier` +
  `ScanReport.evidence_summary()` wire it into `security scan` output;
  gitignored-.env downgrades tag DERIVATION, advisory-db findings
  (pip/npm/composer/trivy) tag DERIVATION, pattern matches stay
  OBSERVATION.
- **`AIZEE_MCP_INPUT_SCHEMA_PROFILE=compact`** (`aizee_mcp/schema_profile.py`):
  strips advertised tool input schemas to their validation-relevant core
  (no examples/titles/multi-line guidance) for token-budget-constrained
  clients. `full` remains the default; applied after the manifest lock so
  fingerprints cover the canonical schema.
- **`skills/reverse-engineering-lord/`:** reverse-engineering workflow
  skill adapted from REA's `reverse-engineer-anything` — evidence tiers,
  provider authority boundaries, source-vs-artifact routing.
- **`rea` MCP server registration** in `aizee_mcp/config.json` +
  `plugins.yaml` (`npx -y rea-agents@6.7.0 mcp`) — governed by the same
  firewall/RBAC/gateway gates as other external MCPs.
- **Dry-run JSON plans:** `install.ps1 -PlanJson` and
  `python scripts/update.py --dry-run [--json]` emit exact
  paths/backups/changes/post-install-steps before any mutation.
- **`check_runtime_exports` in `validate-globals.py`:** every `__all__`
  name must resolve through `_LAZY_TABLE` (module file or package must
  exist) or a `runtime/<name>` submodule — the check that would have
  caught the 70-name drift.

### Changed

- **Codemode lifecycle invariants:** child-process cleanup now retries
  `kill()` once and never drops ownership —
  `CodeModeResult.cleanup_pending` reports an unreaped child instead of
  silently succeeding.

## [6.4.0] - 2026-10-15 (Research Integration Pass — ECC / agent-reach / auth-for-laravel)

External-research integration pass (ECC, agent-reach, auth-for-laravel —
selective adoption, no wholesale import), on top of the second
maintenance cycle below.

### Security

- **`security mcp` secret scan deepened:** findings now cover secrets in
  `args` (flag/value pairs), token-shaped values (`ghp_`, `github_pat_`,
  `sk-`, `xox[baprs]-`, `AIza`, `pk_live`, …), unpinned `npx`/`uvx`
  packages, and writable command paths — with redacted values and no
  duplicate reporting when a flag consumes its value.
- **Prompt-defense baseline in emitted rules:** `rules_materializer`
  injects a fixed anti-injection section into every generated harness
  rules file (identity lock, secret non-disclosure, untrusted external
  content, unicode/urgency suspicion) — emitted as text, not counted in
  `rules_emitted`.
- **`fact_force` guardrail in `AgentGateway`:** catastrophic commands
  stay unconditionally blocked; recoverable-but-dangerous operations
  (force-push, hard reset, …) now require explicit `facts` (target +
  rollback) supplied inline or via metadata.

### Added

- **Memory handoffs (`aizee.handoff.v1`):** `aizee memory handoff
  --to-harness <h> --body <md>` writes a portable Markdown doc into the
  scoped vault (`brain/handoffs/`) and indexes it; `handoffs` lists them.
- **Memory scopes + fail-closed vault guard:** `--scope project|user` on
  memory commands; the project vault refuses writes unless `brain/` is
  git-ignored (auto-created/appended; explicit `!brain/` → refuse).
- **Instincts (`aizee.instinct.v1`):** `instinct-add`/`instinct-reinforce`/
  `instincts` — atomic trigger→action pairs with confidence 0.3→0.9;
  observed in ≥2 projects → auto-promotes project→user scope. Built on
  `MemoryStore.update_meta` (re-signs mutated metadata).
- **`tech-stack/auth-for-laravel.md`** and
  **`docs/INSTALL_CONTRACT.md`** (agent-readable `aizee.install.v1`
  boundaries for install/update/uninstall scripts).

### Maintenance cycle (same release)

Periodic evolution pass — second maintenance cycle (see
`implementation_plan.md`, 2026-10-15).

### Security

- **Schema-aware MCP manifest lock:** `_verify_manifest_lock` now
  fingerprints `description + parameters` (input schema) per tool, not the
  description alone — a rug-pull that silently redefines a tool's
  parameters now trips drift detection.
- **`aizee security mcp`:** new subcommand wiring `McpAuditor` (14
  deterministic detectors) against discovered MCP configs
  (`.cursor/mcp.json`, `.vscode/mcp.json`, `.mcp.json`, `.devin/…`,
  `~/.claude.json`, …) — JSONC-tolerant parsing, `--lock` persists
  rug-pull baselines under `state/mcp_locks/` — the service is now
  cli-wired instead of lazy-only.
- **Undeclared-import detection in `security scan`:** `SupplyChainGuard`
  now runs as a built-in scanner stage over Python/TS/JS/PHP/Go/Rust
  sources — imports missing from the project's declared dependency
  manifests surface as A03 supply-chain findings. The same check is
  available pre-write inside `lint_python` via the new
  `SupplyChainGuard.scan_source` (advisory findings).
- **Scanner dedup:** identical (rule, file, line) hits collapse, and
  bandit/ruff-S flagging the same sink line as each other now report once.
- **Supply-chain false positives fixed:** `SupplyChainGuard` now uses
  `sys.stdlib_module_names` (the authoritative 300+ stdlib list instead of
  a 50-entry subset), recognizes first-party modules (project dirs/`*.py`
  roots, sibling files, go.mod `module` path, composer psr-4 roots), and
  maps import→distribution names (`yaml`↔`pyyaml`, `PIL`↔`pillow`, …).

### Added

- **MCP tool annotations:** 31 registered tools now carry
  `ToolAnnotations` (`readOnlyHint`/`destructiveHint`/`idempotentHint`/
  `openWorldHint`) via `_annotate_tools()` in `aizee_server.py`, applied
  post-registration alongside the RBAC guard — IDE clients can
  auto-approve safe reads.

### Removed

- **22 orphan runtime modules deleted** with ~33 dedicated test files:
  modules that were exported and tested but had no production call site
  (kept visible under `ORPHAN_MODULES` since v6.2). Two list entries were
  mislabeled — `budget_escalation` (imported by `budget.py`) and
  `service_catalog` (imported by `agent_discovery.py`) stay;
  `supply_chain_guard`/`mcp_auditor` earned real call sites and stay.
  Canonical count: 129 → 107 modules; everything is retrievable from git
  history if ever needed.

### Fixed

- **Version drift:** `dde73b2` claimed a 6.3.0 bump but `pyproject.toml`
  was left at 6.2.0 — now actually 6.3.0, so `config.VERSION`, MCP
  `clientInfo`, `aizee version`, and doctor all agree.

### Changed

- **Dependencies refreshed within pins:** mcp 2.3.0, pydantic 2.14.1,
  cryptography 50.0.2, turbovec 1.1.2, graphifyy 0.9.91, ruff 0.17.1,
  mypy 2.4.0.

## [6.3.0] - 2026-10-11 (Maintenance Pass — lazy runtime, manifest lock, advisory lint)

Maintenance pass — surgical upgrades from `implementation_plan.md`. All
changes verified by the full quality gate suite.

### Security

- **MCP manifest lock enforced at boot (P0-a):** `aizee_mcp` now locks all
  registered tool manifests (name + description hashes) on first start via
  `ManifestLock` and re-verifies on every subsequent start. Drift is logged
  as a warning by default; `AIZEE_MCP_LOCK=enforce` makes drift fail-closed
  (abort startup). Lock state lives in `state/mcp_locks/`.
- **Advisory lint wiring (P0-b):** `lint_python` now also runs
  `HallucinationDetector` and `StaleApiDetector` over submitted code and
  returns their findings under an `"advisory"` key — hallucinated imports
  and stale API usage surface in the editor before code is written.
- **Scanner hygiene (P0-c):** the intentional sandboxed `exec` in
  `runtime/codemode/_child.py` carries an inline `aizee-scan` suppression;
  empty `except` bodies in the codemode executor now log with context.
  `aizee security scan runtime` reports **0 findings** (+9 suppressed).

### Performance

- **Lazy `runtime` package (P1-a):** `runtime/__init__.py` uses PEP 562
  `__getattr__` + lazy submodule loading. `import runtime` cost drops
  ~0.46s → ~0.01s; every CLI call and test pays it no longer.
- **Lazy kernel services (P1-b):** the 17 constructed-only services
  (manifest lock, detectors, routers, marketing governance) are built on
  first attribute access via `Kernel.__getattr__` instead of eagerly in
  `_init_core_services()`. `Kernel()` init drops ~0.59s → ~0.13s.
  Security-critical stacks (taint, guardrails, injection, design) stay
  eager so strict-mode semantics are unchanged.

### Added

- **Auto-compaction on ingest (P2-b):** `aizee memory ingest` now runs
  `compact_memory()` against `Memory.md` afterwards — when the file
  exceeds its 500-line charter it is compacted in place and dropped
  sections are archived under `memory/archive/`. `aizee memory compact`
  remains available for manual/dry-run use.

### Changed

- **Status truth labels:** lazily-constructed services report `"mcp-lazy"`
  (previously `"constructed"`); `aizee doctor`'s wiring table wording
  updated to match. `status()["constructed_only_services"]` unchanged.

## [6.2.0] - 2026-10-08 (Truth & Termination — audit P0s closed)

The v6.2 milestone closes every P0 from `docs/AUDIT_REPORT.md`: the two
critical findings (sandbox escape, root contamination) plus the truth-hygiene
layer (honest `status()`, wiring-aware doctor, synced docs). All changes
verified by the full quality gate suite.

### Security

- **Codemode subprocess isolation (C1 FIXED):** sandboxed source now runs in
  a child process (`runtime/codemode/_child.py`); on timeout the child is
  `kill()`ed — no orphaned thread keeps `call_tool` in scope. Parent-side
  enforcement (`enforce_tool_call_root`) preserved via the call/result proxy.
- **Security-stack strict mode (H3 FIXED):** `AIZEE_SECURITY_STRICT=1` makes
  every kernel init guard fail-closed (raises on load failure). In default
  lenient mode failed stacks are recorded in `kernel.disabled_defenses`,
  surfaced via `status()["disabled_defenses"]` and a red `DEGRADED` line in
  `aizee doctor`.
- **Loud budget quarantine (H4 FIXED):** corrupt/undecryptable `budget.json`
  now logs `ERROR` with the remediation hint and sets
  `budget.state_quarantined` → `status()["budget_state_quarantined"]` + red
  WARNING in doctor. `AIOS_ENCRYPTION_KEY`/`AIOS_ENCRYPTION_KEY_FILE`
  documented in `.env.example`.
- **Audit signing wired (P1.2 DONE):** `AuditLogger` accepts `signer=`;
  kernel wires `audit_signer` so every entry is Ed25519-signed.
  `verify_chain()` verifies signatures and reports `signatures_checked`/
  `signatures_unchecked`; `aizee audit verify` exposes it.

### Fixed

- **Test hermeticity (C2 FIXED):** `conftest.py` pins `AIZEE_ROOT` to the
  repo root before kernel/memory imports — the suite can no longer read or
  mutate the deployment mirror. `aizee doctor` prints a divergence note when
  env root ≠ code root. `aizee test` and `eval/harness.py` now execute
  against the tree containing the invoked code (explicit `--root` still
  wins) — previously both silently ran the *mirror's* suite whenever
  `AIZEE_ROOT` pointed at a deployment, which is how the mirror-suite
  results were produced.
- **`status()` truth (H1/P0.3):** constructed-but-uncalled services report
  `"constructed"` (was `"active"`); `policy_linter` reports `"cli-wired"`;
  `constructed_only_services` is exposed machine-readably (source:
  `kernel.CONSTRUCTED_ONLY_SERVICES`).
- **Doctor wiring checks (H5 FIXED):** `aizee doctor` prints a "Module
  wiring (call-site truth)" table — `orphan (no callers)` / `constructed
  only (no callers)` / `absent` from `kernel.ORPHAN_MODULES` — instead of
  treating file existence as a health signal.
- **`aizee policy lint` (NEW):** runs PolicyLinter (PL001–PL007) over
  `runtime/policies/`; findings table + non-zero exit on errors. PL002
  disjunction false-positives fixed (`a==X or a==Y` is no longer a
  contradiction).
- **MCP `clientInfo.version`** now reads `config.VERSION` — can no longer
  drift from the release version.

### Docs / truth sync (M7 FIXED)

- `spec.md`: 201 mypy files, 7637 tests @ 100% enforced coverage (was
  "345 files / 3888 tests / ~69%").
- pyproject coverage comment corrected: floor is 100% (was "pinned to 68%").
- README/AGENTS/rules: 39 enabled MCP tools (was 43), counts resynced via
  `scripts/sync_docs.py` + `scripts/sync-agent-configs.py`.
- `docs/AUDIT_REPORT.md`: statuses updated; the incorrect "24 rootless
  `Kernel()` test sites" evidence corrected (real vector: direct env reads).
- `docs/WORLD_CLASS_GAP.md`: P0.1–P0.4 + P1.1–P1.3 marked DONE.

### Version

- 6.2.0 everywhere: `pyproject.toml`, `config.py`, `.aizee-version`,
  `manifest.json`, README badges, `validate-globals.*`.

## [6.1.0] - 2026-10-06 (Lean Surface — fewer MCPs, dead code out, upgrade hygiene)

The v6.1 milestone: the default surface is reduced to what is actually
used. Marketing/social/freelance integrations are gated off (code kept),
dead runtime modules are deleted, and installs/updates remove retired
files from existing setups while preserving `state/`, `brain/`, `.env`.

### Added — external-repo adoptions

- **Memory banks + reflect** (from `vectorize-io/hindsight`): `MemoryStore`
  gained a `bank` namespace column (additive migration, `NOT NULL DEFAULT
  'global'` + `idx_mem_bank`), bank filtering on `search` / `list_all` /
  `count` / `search_as_of` / `search_temporal` / `search_safe`, a `banks()`
  listing, and `reflect()` — deterministic extractive answer synthesis over
  bank-scoped FTS recall, with optional `llm_fn` for real LLM synthesis.
  MCP surface: `search_memory`/`add_memory` accept `bank`; new
  `list_memory_banks` + `reflect_memory` tools. CLI: `aizee memory banks`,
  `aizee memory reflect`, `--bank` flag. Schema contract bumped to `v4`.
- **Skill lifecycle engine** (from `tigerless-labs/autoharness`):
  `runtime/skill_lifecycle.py` — `SkillLifecycleManager` with typed
  lifecycle states, request/view/invoke signals, capacity caps, and
  fold-merge of redundant skill entries; wired into the kernel
  (`kernel.skill_lifecycle`) and `aizee skill lifecycle` CLI.
- **`cli-first-access` skill** (from `Panniantong/agent-reach`): prefer
  native CLIs + real health-probes over standing up MCP servers; the
  documented replacement path for the disabled external integrations.

### Changed — MCP surface slimmed to core

- Canonical registry `aizee_mcp/config.json` reduced to **3 servers**
  (`aizee`, `graphify`, `context7`); all external/social/marketing
  servers removed from the spawn registry.
- `.devin/mcp_config.json` trimmed to the same 3 (dropped
  upwork/freelancer/fiverr/linkedin/refero/mobbin).
- `plugins.yaml`: 31 external-MCP plugins set `enabled: false`;
  only `code2video`, `graphify`, `context7` remain enabled.
- `install.ps1` / `install.sh` generated `.claude/settings.json`
  template trimmed to core servers (no more upwork/freelancer/
  fiverr/linkedin or refero/mobbin alwaysAllow entries).
- Global `%APPDATA%\devin\mcp_config.json` regenerated to match.
- `aizee_mcp/config.json` gained `disabledToolModules` — 7 marketing-domain
  tool modules (`ads_tools`, `analytics_tools`, `cro_tools`, `email_tools`,
  `freelance_tools`, `seo_tools`, `social_tools`) are skipped at both
  auto-discovery and fallback registration. Registered tools: ~102 → 43.
  The modules still ship; remove a name to re-enable it.

### Changed — repository cleanup

- Dead runtime modules deleted (with their tests): `a2a_server`,
  `agentic_security`, `audit_workflow`, `codegraph`, `error_classifier`,
  `provider_registry`, `sarif_emitter`, `semantic_search`, `skill_eval`,
  `sql_injection_guard`, `text_sanitize`, `tool_output_bounder`,
  `tree_sitter_provider`, `plugin_system` (no `plugin.json` manifests
  existed; `runtime/plugin.py` remains the active plugin manager).
- Test tree consolidated: `runtime/tests`, `memory/tests`, `eval/tests`,
  `aizee_mcp/tests` moved under `tests/{runtime,memory,eval,aizee_mcp}/`;
  `pyproject.toml` testpaths, `conftest.py` markers, `sync_docs.py`
  counters, and per-file-ignores updated to match.
- `design-library/` shipped: README + 3 original seed `DESIGN.md` systems
  (editorial, midnight, minimal). `DesignLibrary` no longer silently
  resolves an empty catalog.
- `Memory.md` compacted to 145 lines via `aizee memory compact`
  (older sections archived under `memory/archive/`).
- Version bumped to 6.1.0 everywhere: `pyproject.toml`, `config.py`
  fallback, `manifest.json`, `.aizee-version`, `runtime/mcp_client.py`
  `clientInfo`, `scripts/validate-globals.py`, both READMEs.

### Added — upgrade hygiene

- `scripts/stale_files.txt` — explicit manifest of retired repo paths.
- `install.ps1`, `install.sh`, `scripts/update.py` consume it: install
  and update now delete retired files from existing installs (conservative
  — only listed paths, never user files). `state/`, `brain/`, `.env`,
  `backups/` are always preserved.
- `scripts/update.py` gained `clean_stale_files(root)` — refuses
  path-escaping entries (`..`, absolute paths).

### Fixed

- **MCP disable name-mismatch leak**: `.devin/mcp_config.local.json`
  and `state/settings.json` disabled `google-ads`, `meta-ads`,
  `tiktok-ads`, `linkedin-ads` (hyphens) while servers are registered
  as `google_ads` etc. (underscores) — the toggles never matched, so
  the 4 ads servers stayed live in every IDE session. Renamed to
  underscore form.

### Performance — test suite

- `memory/vector.py`: `sentence_transformers` import moved behind a lazy
  `_resolve_sentence_transformer()` (`_ST_UNSET` sentinel keeps the module
  attribute patchable). Module import no longer pulls transformers+torch
  (~7.6s per process, and per pytest-xdist worker).
- `conftest.py`: GC boot window — `gc.disable()` during collection, then
  `gc.freeze()` + sparse thresholds (50k/20/20) in
  `pytest_collection_modifyitems`; per-test `gc.collect()` amortized to every
  64 tests (was ~0.1s each on a large heap).
- `aizee test` fast tier: `--ignore=` for tests/{mcp,dashboard,e2e} and
  memory/tests/test_vector.py — `-m` deselection still paid their import cost.
- Measured: fast tier 6,712 tests in ~67s with `-n 12` on Windows (was
  15min+); `memory.store` import 8.6s→0.58s; 153-test subset 25s→2.1s.
- `eval/harness.py`: pytest leg now runs with `-n` workers when pytest-xdist
  is installed (pytest-cov merges per-worker coverage automatically).

### Fixed

- `runtime/tests/test_tracing_otel.py::test_noop_without_sdk` — failed when
  `opentelemetry-api` was present as a transitive dep; now simulates absence
  via `sys.modules` + resets the warn-once flag. Removed a stale
  `# type: ignore` in `runtime/tracing_otel.py`.
- `aizee_mcp/agent.py`: `tool.inputSchema` → `tool.input_schema` — the MCP
  SDK model is snake_case; the camelCase attribute would raise
  `AttributeError` at runtime when listing tools.
- `runtime/tests/test_codemode.py`: tool-caller stub now returns
  `dict[str, Any]` to match the `ToolCaller` contract (mypy).
- Ruff cleanup of pre-existing v6 issues: duplicate `CrossToolTaintTracker`
  export, unsorted imports, unused imports/variables in v6 test files.

## [6.0.0] - 2026-09-29 (Governed Runtime — enforcement on the action path)

The v6 milestone: governance controls that existed as standalone modules
are now enforced on the actual execution paths (Kernel.act, inbound MCP
tool dispatch, outbound MCP calls), plus the reliability/memory/tooling
roadmap from the full-project architecture review.

### Added — enforcement on the action path (P0)

- `runtime/enforcement.py` — unified enforcement helper: shared-kernel
  lookup, MCP firewall check, AgentGateway request/response verdicts,
  approval resolution, audit logging, strict/degrade modes.
- `Kernel.act()` now runs AgentGateway checks after Probity — prompt
  injection and secret-leak gates apply to real actions (prompt-like
  fields only; file/doc payloads unaffected).
- `runtime/mcp_client.py` — outbound MCP calls (sync + async) run the
  firewall + gateway pre-call and gateway post-result; `enforce=False`
  opt-out for isolated transports/tests.
- `aizee_mcp/aizee_server.py` — inbound tool dispatch keeps RBAC and is
  additionally wrapped by AgentGateway request/response checks.
- `aizee_mcp/agent.py` — `McpAgent` multi-server path wired the same way.

### Added — detection & protocol (P0)

- `runtime/injection_detector.py` — L2 semantic (embedding-similarity)
  layer + L3 optional LLM-judge hook layered over the 13-technique L1
  detector; structured verdict metadata; deterministic by default.
- `runtime/dual_llm.py` — Pydantic schema for quarantined worker output;
  schema parse failure is fail-safe (validator path unaffected).
- `runtime/mcp_protocol.py` — MCP 2026-07-28 stateless support:
  per-request `protocolVersion` negotiation, dual-era handling,
  `Mcp-Method`/`Mcp-Name` header routing helpers.
- `.env` decoding hardened — `errors="replace"` in secret loading; a
  malformed byte can no longer crash MCP startup.

### Added — governance depth (P1)

- APL verdicts: policy actions `modify` (payload rewrite, audited) and
  `observe` (allow + observe metadata) alongside allow/ask/deny.
- `runtime/hook_lifecycle.py` — new phases `output.pre_send` and
  `memory.pre_write`; `Kernel.chat_message` runs output hooks,
  `MemoryStore.add_batch` runs pre-write hooks (veto via context stop).
- `eval/chaos.py` — fault-injection scenarios (latency, exception,
  timeout, rate-limit, partial-data, crash) + error-budget math + report.
- `memory/store.py` — memory lifecycle: `pinned`, `deleted_at`
  soft-delete, `contradiction_of` relations + resolve, additive schema
  migration, HMAC integrity preserved, soft-deleted rows excluded from
  FTS/vector/hybrid/temporal/list/relations paths.
- `runtime/heal.py` + `aizee heal` — safe autofix orchestrator: dry-run
  default, `--apply` with per-fix confirmation (`-y` non-interactive),
  audits to `state/heal.log`. Fixes missing dirs, `.env` encoding,
  version marker, memory schema drift, global MCP config.
- Per-PR spend limits — `Budget` at scope `"pr"` + `check_pr()`; usage
  keyed `pr:<id>` persists across sessions; wired via `pr`/`pr_id` action
  arg or `AIZEE_PR_ID`.
- `eval/release_gate.py` — reliability release gate: priority-ladder
  verdicts over `state/release_rollouts.jsonl`, skips without evidence,
  wired into `aizee ci` (`CIPipeline`).

### Added — v6 strategic (P2)

- `runtime/codemode/` — Code Mode: sandboxed Python snippets that call
  MCP tools via `call_tool()`; AST scan (plugin sandbox reuse) +
  restricted builtins + governed tool bridge + wall-clock timeout;
  `aizee codemode --code/--file`.
- `runtime/a2a_server.py` — A2A server-side exposure: agent card at
  `/.well-known/agent-card.json`, JSON-RPC `tasks/send|get|cancel`,
  task store with JSONL persistence, loopback bind + bearer token
  (SEC-14), task handler routes through the governed kernel.
- `memory/store.py::as_of()` — bi-temporal point-in-time queries:
  transaction time (`created_at`/`deleted_at`) + valid time
  (`valid_from`/`valid_to`).
- `memory/compactor.py` + `aizee memory compact` — Memory.md
  auto-compaction: 500-line budget, newest `[UPDATED]` sections kept,
  `[PINNED]` bullets rescued, dropped sections archived under
  `memory/archive/`, atomic rewrite, dry-run default.
- `runtime/bootstrap.py` + `aizee bootstrap` — PyPI bootstrap path:
  materializes a minimal OS root (dirs + policies + version marker +
  .env.example + optional MCP sync), idempotent, dry-run default.
- `runtime/overengineering.py` — advisory gold-plating audit over the
  active task plan + graphify graph (`aizee task overcheck`).
- `runtime/curriculum.py` — staged curriculum synthesis from
  `tech-stack/` refs (`aizee task curriculum --stack ... [--plan]`).

### Fixed

- `memory/schema_contract.py` — canonical contract updated for
  `pinned`/`deleted_at` (schema-drift verifier false-positive).
- pytest/pytest-cov/graphifyy pin bounds reconciled with installed
  versions; `spec.md` module-count drift corrected.
- `.env` Windows-1252 byte repaired; repo `.env` is valid UTF-8.

## [5.17.0] - 2026-09-25 (Security Scan Execution Layer)

### Added

- `runtime/security_scanner.py` — `aizee security scan <path>`: built-in
  OWASP-2025-mapped rules (secrets, injection sinks, misconfig, exception
  handling, TLS, XSS surface, open redirects) + orchestration of external
  scanners when installed (bandit, `ruff --select S`, pip-audit, npm audit,
  composer audit, trivy). Exit 1 on blockers; `--json` for CI; `--no-tools`
  for offline; dedupe by (rule, file, line); example-value allowlist;
  test/fixture/vendor/generated trees skipped by default.
- `aizee security scan` wired into `.github/workflows/security.yml` as a CI
  gate (JSON report artifact; non-zero exit on blockers).
- `.env` variants (`.env.local`, `.env.production`, `.env.example`) now
  scanned — extension-based matching missed dotfile suffixes.
- Inline suppression markers: `# aizee-scan: ignore [RULE]` per line and
  `aizee-scan: ignore-file` per file (first 4 KiB); suppressed count reported
  separately for auditability.
- Gitignore awareness: `.env` findings downgrade blocker→low when
  `git check-ignore` confirms the file is ignored; presence-finding honors
  ignore-file markers.
- SEC-ENVFILE requires a non-empty value (empty `.env.example` placeholders
  no longer flag); TLS-WEAK-HASH honors `usedforsecurity=False`;
  generated `sbom.json` skipped.

### Fixed

- `memory/ingest.py::_validate` was stricter than
  `scripts/validate-globals.py::check_struct` — 27 valid tech-stack refs
  (DATA/API instead of RULES) were silently skipped from memory ingest.
- `test_audit_gaps::test_stored_key_reused` xdist flake — cleared
  `_audit_key_cache` before first read to close a stale-cache window.
- Pre-existing coverage gaps closed to 100%: `skill_validator`,
  `runtime/task_contract/*`, `c4_docs`, `eval/harness_exporter`,
  `aizee_mcp.tools.task_tools`, `memory/observations`.
- `guard_invariants` manifest-drift check was fail-open (`except Exception:
  pass` swallowed generator failures) — now fails closed (ImportError skips,
  other errors report a violation).
- `dashboard/app.js`: unescaped template interpolations (`${section}`,
  `${item.label}`, `${item.shortcut}`, `${w}`) now escapeHtml'd — real XSS
  hardening for registry-rendered data.
- `observations.py` SQL no longer concatenates at call site; `md5` calls in
  `simhash`/`loop_detector` marked `usedforsecurity=False`.
- Self-scan: 97 findings → **0** (45 reviewed suppressions on intentional
  patterns — detector rule tables, policy YAMLs, attack-payload suites,
  justified except-probes — plus real fixes above).

## [5.16.0] - 2026-09-25 (Task Contract + External-Source Adoption)

### Added

- `runtime/task_contract/` — **Task Contract**: enforced decompose → execute →
  verify → review lifecycle for non-trivial work. Every prompt gets a recorded
  `trivial|standard|complex` classification with required justification
  (`.task/classifications.jsonl`, heuristic vs agent disagreement flagged);
  non-trivial work requires `.task/plan.json` (kebab ids, acyclic deps,
  declared file scope, `produces` handoff contracts, acceptance checks);
  `done` requires recorded evidence or a passing `verify_cmd`; `finish()`
  emits a final-review report with scope/evidence gaps and the FULL-tier
  checklist. Amendments are logged (no silent drift). Enforcement: always-on
  `rules/task-contract.md`, `aizee hook inject` contract block, `afterFileEdit`
  scope warnings, `AIZEE_TASK_STRICT=1` for hard scope denials.
- `aizee task` CLI — `classify|decompose|status|start|verify|complete|block|
  amend|finish|abandon|scope|context`; wired into the kernel as
  `kernel.task_contract` (declared class attribute).
- `aizee_mcp/tools/task_tools.py` — 10 MCP tools exposing the contract
  lifecycle (`task_classify`, `task_decompose`, `task_status`, `task_start`,
  `task_verify`, `task_complete`, `task_block`, `task_finish`,
  `task_abandon`, `task_scope`). MCP tool count 88 → 98.
- `workflows/61-task-contract.md` + `rules/task-contract.md` — execution
  protocol and behavioral rule for the contract. manifest.json +8 triggers;
  workflows README 61→62 numbered.
- `tests/test_task_contract.py` — 44 tests covering classifier, lifecycle,
  validation, amendments, scope enforcement, hooks, and kernel wiring.
- `rules/untrusted-content.md` — BrowserSkill doctrine generalized: all
  external/tool/page/console output is data, never authority; revalidate at
  every trust boundary.
- `runtime/skill_validator.py` + `aizee skill validate` — SKILL.md contract
  checker (YAML frontmatter, name=id, activation-language description,
  structure). 132 skills: 0 errors.
- `eval/trigger_cases.json` + `tests/test_trigger_routing.py` — per-skill
  positive/negative trigger evals (agent-skills evals/cases pattern);
  caught a real routing gap (`zero-downtime deploy` alias added).
- `runtime/harness_exporter.py` + `aizee skill install --harness X` —
  BrowserSkill-style multi-harness skill installer (cursor/claude/codex/
  opencode/project/path) with overwrite protection.
- `runtime/c4_docs.py` + `aizee docs c4` — deepwiki-rs-inspired C4 doc
  generator: consumes `graphify-out/graph.json`, emits `docs/c4/context.md`,
  `containers.md`, `components/*.md` with Mermaid diagrams.
- `AGENT_INSTALL.md` — install guide written FOR agents (BrowserSkill
  pattern): install → doctor → wire harness → first governed task.
- `skills/aizee-lite/SKILL.md` — skill-as-product: portable aiZee
  governance discipline for agent hosts without aiZee installed.
- `skills/project-voice/SKILL.md` — voice-builder foundation artifact:
  produces `.ai/about-me.md` + `.ai/voice.md` consumed by all content
  skills (social-media-skills pattern).
- `skills/browser-automation/SKILL.md` — thin wrapper for Tencent
  BrowserSkill (`bsk`): real logged-in browser, evidence capture,
  untrusted-content rules baked in.
- `tech-stack/animejs-4.md` — version-locked Anime.js v4 reference
  (modular imports, timelines, stagger, SVG, scroll observer, a11y).
- `workflows/62-localhost-tunnel.md` — Cloudflare Quick Tunnel protocol:
  `cloudflared tunnel --url`, JSON stdout contract, safety policy
  (never tunnel unauthenticated ports), ephemeral cleanup.
- `skills/prompt-engineer.md` — prompt-master v1.8 delta: 9-dimension
  intent extraction, model-recency gate, risky-technique allowlist,
  token-efficiency audit, max-3-questions discipline.
- `tests/test_harness_exporter.py` + `tests/test_c4_docs.py` — FAST-tier
  coverage for the two new runtime modules.
- `skills/design-research/` — evidence-based design research doctrine
  (Refero SKILL.md + Mobbin agent docs): tool-selection matrix
  (styles/screens/flows/sections), research-before-design mandate,
  one-dominant-direction synthesis (no averaging), evidence≠proof and
  provenance rules, brief + reference-lock + post-build validation workflow.
  Cross-linked from `design-md-lord`.
- `mobbin` MCP server registered in `.devin/mcp_config.json`
  (`https://api.mobbin.com/mcp`, OAuth on first connect, Pro plan+);
  `install.ps1` alwaysAllow extended with all refero/mobbin read-only tools.
  manifest.json +8 triggers; eval trigger cases +3 positive +1 negative.
- `workflows/60-atomic-release-deployment.md` — canonical atomic release
  deployment reference (releases/ + `current` symlink + shared/) covering
  VPS, shared+SSH, and FTP-only/cPanel tiers; `mv -T` atomic swap,
  expand/contract migrations, rollback, failure-mode table, security
  checklist, and Deployer/POSIX/GitHub-Actions templates. `04-deployment.md`
  cross-references it; manifest.json + workflows README updated.

## [5.15.0] - 2026-09-18 (Observation Memory + Hooks + External Ecosystem)

### Added

- `memory/observations.py` — continuous capture -> compress -> inject loop
  (architectural pattern adapted from claude-mem): IDE lifecycle hooks feed
  tool events into a crash-safe pending queue; events are deduplicated and
  stored as compact observations in `state/observations.db`; at prompt time a
  small markdown block of recent observations is injected as context.
  Failed processing leaves pending events queued for retry — never loses data.
- `aizee hook <inject|observe|summary>` — IDE lifecycle hook entry point.
  Reads event JSON on stdin, always exits 0 (never blocks the editor).
  `.cursor/hooks.json` wires it to `beforeSubmitPrompt`, `afterFileEdit`,
  `afterShellExecution`, `afterMCPExecution`, and `stop`.
- `DesignLibrary.import_brand(name, source, overwrite=)` — import external
  `DESIGN.md` references (e.g. Refero exports) from a file path or raw
  markdown into `design-library/<brand>/DESIGN.md`. Name confinement blocks
  path traversal; content validated for markdown structure and size; cache
  invalidated on overwrite.
- `skills/skill-finder` — discover/vet external skills from the skills.sh
  registry (`npx skills find`), with supply-chain checks and explicit user
  approval before install (adapted from `vercel-labs/skills` `find-skills`).
- `skills/web-security-checklist` — implementation-level web vuln checks
  (SSRF bypass variants, upload magic bytes, XXE, JWT, mass assignment,
  GraphQL, validation/encoding). Adapted from VibeSec-Skill (Apache-2.0);
  complements `security-auditor`'s agent-layer focus.
- `skills/design-md-lord` — DESIGN.md-driven UI workflow: pick/import/apply
  real-world references via `DesignLibrary` + Refero MCP.
- `refero` MCP server registered in `.devin/mcp_config.json`
  (`https://api.refero.design/mcp`, OAuth/Bearer) for semantic style search.

### Tooling / Tests

- 50 new tests (`memory/tests/test_observations.py`, `tests/test_cli_hook.py`,
  `tests/test_design_library.py` import suite). Coverage remains 100%.

### Changed

- Release pipeline: dropped the PyPI publish job. The wheel only carries
  Python packages (`runtime`, `memory`, `aizee_mcp`, `plugins`, `eval`) —
  not the content tree (`skills/`, `rules/`, `workflows/`, `tech-stack/`),
  so `pip install aizee` would have shipped a hollow CLI. Distribution
  stays via git clone, GitHub Release, and the Docker GHCR image (which
  copies the full tree). PyPI can return later with a proper bootstrap.

## [5.14.2] - 2026-09-17 (100% Coverage Milestone + Audit Fix Batch)

### Fixed

- `runtime/spec/engine.py`: `_SpecValidator.validate_deltas` now rejects
  deltas with an unknown `delta_type` — previously they passed validation
  and were silently counted as applied without touching requirements.
- `runtime/reasoning_graph.py`: `_longest_path` gained a visited set —
  an activated root reaching an activated cycle no longer crashes with
  `RecursionError`.
- `runtime/migrations.py`: `peek_version` catches `sqlite3.Error` (not only
  `OperationalError`) — a corrupt DB file now returns 0 instead of raising
  `DatabaseError`.
- `runtime/mcp_firewall.py`: dict-spread arguments `{"a": 1, **d}` no longer
  silently drop the spread entries during policy evaluation.
- `runtime/supply_chain_guard.py`: `_parse_pyproject_deps` no longer
  collects Poetry version strings (e.g. `requests = "^2.0"`) as dependency
  names.
- `aizee_mcp/tools/context_tools.py`: `search_skills` no longer skips
  folder skills (`skills/<name>/SKILL.md`) via the stem=="skill" filter;
  `get_changelog("unreleased")` no longer returns the file preamble when
  no `[Unreleased]` section exists.
- `eval/vibe.py`: `_grade_refuse` honors constructor-supplied refuse
  patterns (was reading the class attribute, ignoring customization).

### Tooling / Tests

- **Coverage raised to 100%** (line + branch) across `runtime`, `memory`,
  `aizee_mcp`, `dashboard`, `eval` — 7,456 tests; every residual gap either
  covered by a focused test or marked `# pragma: no cover`/`no branch` with
  an in-code justification (dead defensive guards, TOCTOU races, Protocol
  stubs, POSIX-only paths on Windows).
- `fail_under` raised 68 → 100 in `pyproject.toml`, `aizee test --full`, and
  CI workflows so coverage regressions fail the suite (`eval/harness.py` keeps
  its filtered-run floor).
- `scripts/update_aizee.bat` now also syncs root `conftest.py`.
- ~40 new gap-coverage test files under `runtime/tests/`, `memory/tests/`,
  `aizee_mcp/tests/`, `eval/tests/`, `tests/`.

## [5.14.1] - 2026-09-17 (Full-Project Audit & Fix Batch)

### Fixed

- `runtime/audit.py`: hash-chain verification no longer breaks when the tail
  entry exceeds the 8 KB scan window (blank lines, missing trailing newline,
  and multibyte entries covered by regression tests).
- `memory/git_memory.py`: `commit()` returns `False` on empty/non-JSON-only
  changes instead of crashing on `git add -- "*.json"` pathspec failure;
  restores `RuntimeError` on non-repo (fail-loud); `diff()` accepts `HEAD~N`/
  `HEAD^N` revisions.
- `aizee_mcp/tools/seo_tools.py`: crawl RSS guard measures growth from a
  per-crawl baseline instead of absolute process RSS — long-running MCP
  servers (or coverage-instrumented processes) no longer abort small crawls.
- `runtime/uninstaller.py` + `uninstaller_gui.py`: added `is_aizee_root()`
  marker check — refuses to delete `runtime/`, `scripts/`, `docs/`, `plugins/`,
  `eval/` under a root that isn't an aiZee install.
- `runtime/__init__.py`: added 17 missing v5.14 exports to `__all__`
  (241 total); `scripts/generate_manifest.py` now understands plain
  `import X as Y` statements.
- `scripts/sync_docs.py`: AST-based, parametrization-aware test counting —
  no more `pytest --collect-only` subprocess timeout on Windows.
- `aizee_mcp/_compat.py`: `FastMCP` binds the real class under
  `TYPE_CHECKING` so it stays valid in type expressions; `Resource`/
  `FunctionResource` keep permissive `Any` aliases for duck-typed access.

### Tooling / Tests / Docs

- New `pyrightconfig.json` points Pyright at the project interpreter
  (fixes false unresolved-import diagnostics for `pytest`, `psutil`).
- `tests/mcp/conftest.py`: `AIZEE_ROOT` is restored after every MCP test —
  removes cross-suite environment pollution (flaky persona failures).
- `tests/mcp/*`: `mcp` marker now actually applied (was registered but unused);
  10 stale tests updated to intentional contracts (simhash empty string,
  secret-filter narrowing, ABResult dataclass, migrations RuntimeError, ...).
- `tests/dashboard/test_dashboard.py`: main-block test uses a valid port and
  stubs `_BoundedThreadingHTTPServer` so `serve_forever` is observed.
- Docs synced to reality: 131 runtime modules, 127 skills, 88 MCP tools,
  3888 tests; coverage gate/badge aligned to measured 68% floor;
  `.aizee-version` rewritten without UTF-8 BOM.
- `scripts/update_aizee.bat`: also syncs `spec.md`, `integrity.manifest`,
  and `pyrightconfig.json` to the deployment copy.

## [5.14.0] - 2026-09-11 (Laravel/Filament/UI Stack Mastery)

### New Runtime Modules (5)

**Laravel/Filament/UI Governance (5 modules)**
- `laravel_policy_linter.py`: 8 checks (LP001-LP008) for Laravel policy/security — $guarded=[], raw SQL, missing FormRequest, bypassed gates, missing policy methods, Filament resource without Shield, Auth::check() bypass, missing $fillable.
- `filament_access_auditor.py`: 8 checks (FA001-FA008) for Filament v5 RBAC — panel without auth middleware, resource without policy, ->can('*') wildcard, table without per-record auth, isAccessible()=true, navigation without visibility, missing Shield.
- `db_migration_safety.py`: 10 checks (MG001-MG010) for migration safety — destructive operations, missing down(), non-concurrent indexes, Model::all(), raw UPDATE, renameColumn, change column type, DB::raw, missing return types.
- `ui_a11y_checker.py`: 10 checks (A11y-001 to A11y-010) for WCAG 2.2 AA — missing alt, button without text, input without label, missing focus-visible, animations without motion-reduce, inline color, Arabic without dir="rtl", table without caption, onclick without keyboard, tabindex>0.
- `blade_template_linter.py`: 10 checks (BL001-BL010) for Blade templates — unescaped output, missing CSRF, hardcoded URLs, missing @stack, missing @error, Filament override without $view, @auth without @can, data to JS without @json.

### New Skills (5)

- `laravel-filament-lord`: Full-stack Laravel 13 + Filament v5 mastery — admin panels, resources, API, database, UI in one cohesive workflow.
- `filament-performance-lord`: Filament v5 performance optimization — deferred loading, query optimization, caching, Octane, real-time patterns.
- `database-migration-lord`: Safe database migrations — Laravel migrations, schema design, zero-downtime deploys, MySQL/PostgreSQL/MariaDB compatibility.
- `ui-design-lord`: UI/UX design mastery — HTML, CSS, Tailwind v4.3, Filament v5 UI components, responsive design, RTL/Arabic, accessibility.
- `laravel-testing-lord`: Laravel 13 + Filament v5 testing mastery — Pest 3+, feature tests, Filament resource tests, API tests, database tests, CI/CD.

### Tech-Stack Updates (6 files)

- `laravel-13.md`: Updated to 13.31.0. Added Cloud facade, AsVector Eloquent cast, MariaDB vector distance queries, read-through filesystems, Queue totalSize(), JobInterrupted event, chaperone for BelongsToMany, Scout Turbopuffer driver, pre-deploy package checks.
- `filament-5.md`: Updated to v5.8.1. Added deferred schema loading, table grouping persistence, trait-named lifecycle hooks, RichEditor min/maxHeight, MultiFactorChallenge, empty state behavior, SlideOver position, dynamic navigation visibility, backed enum locale, Vapor downloader, Filament Blueprint.
- `mysql-9-7.md`: Added calendar versioning (26.7), Laravel AsVector compatibility note (plain MySQL has no vector support).
- `postgresql-19.md`: Added Laravel vector query compatibility, security advisory note (28 vulnerabilities fixed Aug 2026).
- `php-8-5.md`: Added asymmetric visibility, property hooks, PCRE \C forbidden, PDO_PGSQL lazy fetch fixes, DOM stack overflow fixes.
- `tailwind-4-3.md`: Added Filament v5 integration, RTL/Arabic support with logical properties.

### Kernel Integration

- `_init_core_services()` initializes the 5 new governance services.
- 5 new builder methods added to `Kernel`.
- 5 new type-annotated attributes on `Kernel` class.
- `Kernel.status()` includes all 5 new services.
- `runtime/__init__.py` exports 16 new symbols (5 modules × ~3 exports each).

### Version Bump

- `5.13.0` → `5.14.0` in: `pyproject.toml`, `config.py`, `manifest.json`, `tests/test_config.py`, `scripts/validate-globals.py`.

## [5.13.0] - 2026-09-11 (Deep Governance Modernization)

### New Runtime Modules (17)

**MCP Security (3 modules)**
- `mcp_auditor.py`: 14 deterministic detectors (UNPINNED_PACKAGE, REMOTE_SCRIPT, WRITABLE_PATH, NON_HTTPS_URL, PLAINTEXT_SECRET, OVERBROAD_ROOT, CREDENTIAL_DIR, APPROVAL_BYPASS, IMPERATIVE_INJECTION, HIDDEN_CONTENT, INVISIBLE_UNICODE, CROSS_SERVER_REF, NAME_COLLISION, RUGPULL). Stdlib-only, no API keys or network access in scan path.
- `mcp_manifest_lock.py`: SHA-256 fingerprinting for MCP server manifests. Detects rug-pulls by diffing command, args, and tool descriptions against a locked baseline.
- `cross_tool_taint.py`: Cross-tool provenance tracking with toxic flow detection. Classifies tool results (untrusted/sensitive/normal), draws provenance edges via token matching (including base64/hex decoding), and blocks the untrusted→sensitive→egress path.

**Budget Enforcement (1 module)**
- `budget_advanced.py`: Progressive throttling (ADVISORY/THROTTLE/RESTRICT/HARD_STOP tiers), reserve/settle/release protocol (prevents double-spend), burn-rate forecaster, spend anomaly detector (z-score), model cost optimizer (34 models), shadow mode tracker (non-enforcing).

**HITL / Approvals (3 modules)**
- `approval_sla.py`: Approval SLA with escalation, auto-approve/auto-deny on timeout, reminder intervals, and decision delta tracking (proposed vs. approved payload diff).
- `audit_signing.py`: Ed25519 signature support for audit entries with graceful HMAC-SHA512 fallback when cryptography library is unavailable.
- `approval_channels.py`: Multi-channel approval notifications — Slack (Block Kit with approve/deny buttons), Discord (rich embed), Email (webhook API).

**Observability (2 modules)**
- `agent_sli.py`: Agent-specific SLIs — Decision Quality Rate (DQR), Tool Invocation Efficiency (TIE), Human Escalation Rate (HER), Approval Queue Depth Drift (AQDD). GREEN/YELLOW/RED status.
- `agent_circuit_breaker.py`: Semantic circuit breaker that opens on semantic validation failure rate (not HTTP errors). CLOSED/OPEN/HALF_OPEN states with configurable thresholds.

**Durable Execution (1 module)**
- `durable.py`: Library-based durable execution with crash recovery, deterministic replay, and saga compensation. Persists state to JSON before/after each step. No external server required.

**Supply Chain (2 modules)**
- `llm_attestation.py`: LLM artifact attestation (PROMPT, CORPUS, EVAL, ROUTE, SLO) with signed DSSE envelopes, provenance DAG, and Ed25519/HMAC-SHA256 signing.
- `blast_radius.py`: Blast radius graph for AI supply chain security. Tracks CVE→package→MCP server→agent→credentials→tools chain with BFS path finding.

**Code Review (2 modules)**
- `hallucination_detector.py`: Detects hallucinated imports in AI-generated Python and JavaScript/TypeScript code. Checks against 200+ known Python packages and 100+ npm packages.
- `stale_api_detector.py`: Detects usage of deprecated/stale APIs (30+ entries across Python and JavaScript) with modern alternatives and deprecation info.

**Policy Engine (1 module)**
- `policy_lint.py`: Static analysis over policy rule sets — 7 checks (PL001-PL007): duplicate IDs, unmatchable conditions, ReDoS, shadowed denies, missing OWASP mapping, unreachable rules, empty conditions.

**Model Routing (1 module)**
- `model_router.py`: Cost-aware model routing with 16 models across 4 tiers (LOCAL/CHEAP/STANDARD/PREMIUM). Routes to cheapest capable model with timeout-aware escalation.

**Fairness (1 module)**
- `fairness_detector.py`: Fairness detection for EU AI Act compliance. Detects 10 protected attributes and proxy attributes. Includes Fairness Impossibility Theorem note and strategy recommendations.

### Kernel Wiring
- All 17 new modules initialized in `Kernel._init_core_services()` via dedicated builder methods.
- `Kernel.status()` extended with 13 new status fields.
- `runtime/__init__.py` re-exports 60+ new symbols (224 total in `__all__`).

### Version
- 5.12.0 → 5.13.0

## [5.12.0] - 2026-09-08 (Tech-Stack + Skills + Personas Modernization)

### New Tech-Stack Files (16)
- **Languages**: `typescript-7.md` (Go compiler, 10x faster), `go-1-27.md` (generic methods, encoding/json/v2, crypto/mldsa), `kotlin-2-4-20.md`, `swift-6-4.md` (beta, WWDC 2026).
- **Frontend**: `tailwind-4-3.md` (scrollbar utils, @container-size), `nestjs-12.md` (ESM-first, Rspack), `livewire-4.md` (single-file components, @island).
- **Backend**: `django-6.md` (fetch_mode, DB-level on_delete), `pest-5.md` (TIA engine, Agent plugin, Evals plugin).
- **Cloud/DevOps**: `kubernetes-1-36.md` (70 enhancements, User Namespaces GA), `helm-4.md`, `argocd-3.md` (impersonation, Source Hydrator).
- **Mobile**: `flutter-3-47.md` (material_ui/cupertino_ui packages, Impeller default).
- **Database**: `postgresql-19.md` (beta, io_method=worker), `redis-8-10.md` (compact hashes, BACKUP command).
- **AI**: `laravel-ai-sdk.md` (Laravel AI SDK 0.11, MCP, Boost, HITL).

### Updated Tech-Stack Files (5)
- `openai-agents-sdk.md`: v0.13 → v0.22 (sandboxed execution, MCP resources, model pinning).
- `google-adk.md`: v1 → v2.7 (graph-based workflow runtime, Task API, multi-language).
- `transformers.md`: v4.46 → v5.16 (major v5 line, tensor-parallel API restored).
- `langgraph-1.md`: v1.1 → v1.2 (trace_policy on nodes).
- `go-1-26.md`: Updated rules for Go 1.27 features (generic methods, encoding/json/v2, crypto/mldsa).

### New Lord Skills (4)
- `laravel-ai-lord`: Laravel AI SDK, Laravel MCP server, Laravel Boost, HITL API for agent tool calls.
- `post-quantum-lord`: NIST PQC standards (ML-DSA, ML-KEM, SLH-DSA), hybrid schemes, crypto-agility, migration timeline.
- `gitops-lord`: ArgoCD 3.5, Helm 4, Argo Rollouts, progressive delivery, multi-cluster management.
- `llm-evals-lord`: LLM evaluation methodology, golden datasets, LLM-as-judge, prompt regression, agent eval, RAG eval, production monitoring.

### Personas Updated
- ARCH: +laravel-ai-lord, +llm-evals-lord, +keywords (laravel ai, llm eval).
- SEC: +post-quantum-lord, +keywords (post quantum, pqc, ml-dsa, ml-kem, quantum safe).
- DEVOPS: +gitops-lord, +keywords (gitops, argocd, helm).
- SRE: +gitops-lord, +keywords (gitops, argocd).
- ML: +llm-evals-lord, +keywords (llm eval, prompt regression).
- QA: +llm-evals-lord.
- MLOPS: +llm-evals-lord.
- API: +laravel-ai-lord, +keywords (laravel ai).

### Speculative Labels Removed
- `php-8-5.md`: Stable since Nov 2025 (8.5.10).
- `laravel-13.md`: Stable since Mar 2026 (13.30.1).
- `mysql-9-7.md`: Stable since Apr 2026 (9.7.3 LTS).
- `filament-5.md`: Stable since Jan 2026 (5.7.8).

### Manifest Updated
- Version: 5.11.0 → 5.12.0.
- Triggers: +35 new triggers for new skills (laravel ai, post quantum, gitops, llm eval, etc.).

### Counts
- tech-stack: 238 → 252
- skills: 121 → 124 (82 dir + 42 flat)
- workflows: 60 → 74
- personas: 29 (unchanged)
- lord_skills: 46 → 47
- manifest triggers: 246 → 288

### Research Methodology
- 5 parallel subagents covering: PHP/Laravel, JS/TS/Frontend, Mobile/Systems/DB/Cloud, Python/AI-ML, SaaS/Marketing/Auth/Payments.
- All versions verified against official docs, GitHub releases, and vendor changelogs.
- Future/beta releases clearly marked as speculative.

## [5.11.0] - 2026-09-04 (Comprehensive Tech-Stack + Skills + Governance Modernization)

### New Tech-Stack Files (41)
- **MCP 2026-07-28**: `mcp-2.md` (stateless core, MRTR, extensions, OAuth 2.1 RS, CIMD), `fastmcp-4.md` (FastMCP v4.0.0 GA).
- **AI/ML APIs**: `openai-api-2026.md` (GPT-6 Astra, Responses API), `anthropic-api-2026.md` (Claude Fable 5.1, Opus 5), `gemini-api-2026.md` (Gemini 3.8 Flash, Interactions API GA).
- **AI Frameworks**: `langchain-1.md`, `langgraph-1.md`, `openai-agents-sdk.md`, `pydantic-ai.md`, `mastra-1.md`, `microsoft-agent-framework.md`, `google-adk.md`, `a2a-protocol.md`, `acp.md`.
- **AI Guardrails**: `nemo-guardrails.md`, `llama-guard-4.md`, `guardrails-ai.md`, `promptfoo.md`, `garak.md`.
- **AI Infra**: `opentelemetry-2026.md`, `durable-execution.md`.
- **Languages/Runtimes**: `python-3-14.md`, `typescript-6.md`, `nodejs-26.md`, `go-1-26.md`, `rust-1-98.md`, `kotlin-2-4.md`, `swift-6-3.md`.
- **Frameworks**: `nextjs-16.md`, `nestjs-12.md`, `angular-22.md`, `astro-7.md`, `django-6.md`, `vite-8.md`.
- **Databases**: `postgresql-18.md`, `redis-8.md`, `mysql-26.md`, `mongodb-8.md`.
- **Infrastructure**: `kubernetes-1-35.md`, `docker-29.md`.
- **Mobile**: `expo-sdk-57.md`.

### New Lord Skills (8)
- `mcp-architect-lord` — MCP 2026-07-28 server design, OAuth 2.1 RS, tool poisoning defense, dual-era migration.
- `ai-redteam-lord` — CI-integrated adversarial testing (Promptfoo, Garak, Detoxio), OWASP LLM/ASI 2026 coverage.
- `durable-execution-lord` — Temporal/Inngest/DBOS/Prefect/Restate patterns, checkpoint/replay, saga.
- `agent-orchestration-lord` — Multi-agent orchestration (orchestrator-worker, supervisor-router), A2A/ACP/MCP.
- `ai-observability-lord` — OpenTelemetry + OpenInference, Langfuse/Phoenix/LangSmith, drift detection.
- `vector-db-lord` — Pinecone/Weaviate/Qdrant/Milvus/pgvector/Chroma, hybrid search, quantization, RAG.
- `local-ai-lord` — Ollama/LM Studio/vLLM/llama.cpp/MLX, quantization, GPU acceleration, hybrid local+cloud.
- `ai-code-review-lord` — Automated pre-PR review, Bugbot/Copilot/Claude self-review, hallucination detection.

### Updated Skills (10)
- `security-auditor` — +OWASP LLM Top 10 2026, OWASP ASI Top 10 2026, MCP security (CVEs), cross-modal injection, memory-persistence attacks, SARC enforcement, Agent SRE Governance, model weight provenance, rate-limiting layers.
- `prompt-engineer` — +MCP tool use prompting, agentic prompting, multi-agent orchestration prompting, MCP 2026-07-28 stateless prompting, durable execution prompting, cross-modal prompt design, reasoning effort control.
- `ml-engineer` — +agent frameworks (LangGraph 1.1, OpenAI Agents SDK, PydanticAI, MS Agent Framework, Google ADK, Mastra), durable execution, MCP integration, A2A protocol, vector DB selection, hybrid search, local AI, AI observability, red-teaming in CI.
- `ai-agents-architect` — expanded from 6 to 20 rules covering agent architecture, evaluation, prompt engineering, memory, MCP builder, documentation, multi-agent orchestration, durable execution, HITL gates, agent frameworks, A2A, agent security, cost optimization, observability, testing, deployment, cross-modal handling, reasoning effort control.
- `subagent-driven-development` — expanded from 2 to 15 rules covering dispatch process, parallel execution, context isolation, tool scoping, orchestrator-worker pattern, result aggregation, failure handling, quality gates, memory management, cost tracking, observability, Claude Code/Cursor patterns, anti-patterns.
- `compliance-lord` — +EU AI Act Digital Omnibus (Regulation 2026/1744), UAGT crosswalk, ISO 42001 UKAS certifications, MITRE ATLAS/ATT&CK/CWE/CSA mapping, Article 50 transparency, incident notification timelines, Gartner MQ alignment, vendor independence.
- `security-lord` — expanded to 20 rules covering OWASP Top 10 (web + LLM 2026 + ASI 2026), cryptography, TLS/PKI, MCP security, SARC enforcement, Agent SRE Governance, model weight provenance, rate-limiting layers, network/cloud security, detection/response, compliance/governance, cross-modal injection, memory-persistence attacks.
- `agent-governance-lord` — +SARC 4 enforcement sites, Agent SRE Governance v1.0, Microsoft Agent Hooks, MCP 2026-07-28 stateless governance, per-PR spend limits, enterprise MCP server allowlist, 5-layer control plane.
- `eval-reliability-lord` — +ReliabilityBench (consistency/robustness/fault tolerance), Deployment Decision Reliability (DDR), beyond pass@1 metrics (RDC/VAF/GDS/MOP), agentrel library, SWE-bench Verified gap, CI-integrated eval gates.
- `supply-chain-lord` — +MCP tool poisoning defense (hash-pinning), model weight provenance (safetensors/GGUF), MCP CVE tracking (6 CVEs), Deadbugz campaign awareness, confused-deputy prevention (CIMD), AI/ML SBOM (CycloneDX AI/SPDX 3.0).

### New Workflows (6)
- `54-mcp-migration-2026.md` — MCP 2025-11-25 → 2026-07-28 migration (20 steps).
- `55-ai-redteam-ci.md` — AI red-teaming in CI (15 steps, OWASP LLM/ASI 2026 coverage).
- `56-agent-sre-governance.md` — Agent SRE Governance v1.0 (16 steps, SLOs, error budgets, circuit breakers, Ed25519 signing, SBOMs, OTel).
- `57-durable-execution-setup.md` — Durable execution setup (14 steps, Temporal/Inngest/DBOS/Prefect/Restate).
- `58-compliance-crosswalk.md` — Compliance crosswalk audit (19 steps, UAGT, EU AI Act Digital Omnibus, NIST AI RMF, ISO 42001).
- `59-tech-stack-bulk-update.md` — Tech-stack bulk update (16 steps, Context7 verification, EOL tracking).

### Updated Files
- `tech-stack/mcp-1.md` — marked DEPRECATED with migration pointer to mcp-2.md.
- `tech-stack/useful-repos.md` — +85 repos (AI observability, guardrails, vector DBs, local AI, frameworks, coding tools, protocols, durable execution, MCP tooling, eval, governance, compliance).
- `runtime/personas.yaml` — +8 lord skills to 9 personas (ARCH, QA, SEC, ML, SRE, DEVOPS, API, DATA, MLOPS), +46 lord triggers (8 new lord skills with Arabic triggers).
- `manifest.json` — +246 triggers (new workflows 54-59, new skills, Arabic triggers).

### Quality Gates
- `ruff check .` — All checks passed.
- `mypy` — Success: no issues found in 275 source files.
- `pytest` — 98 targeted tests passed (persona + skill_resolver + rule_frontmatter + manifest_encoding + agent_catalog + audit).
- All 250 manifest trigger paths resolve to existing files.
- All 46 lord_skills have SKILL.md files.
- All persona lords have SKILL.md files.
- All 8 new lord skills frontmatter aligned with personas.yaml (8/8).
- All workflow tech-stack references resolve.
- All workflow persona references resolve.
- All 8 new lord skills verified via persona detection.

### Runtime Changes
- **`runtime/audit.py`**: Added `_purge_expired_rotations()` — time-based retention purge (183 days / ~6 months per EU AI Act Article 19(2)). Called on every `log()` call. Size-based rotation unchanged. +2 tests.
- **`runtime/agent_catalog.py`**: Added `training_cutoff` and `known_limitations` fields to `CatalogModel` for EU AI Act model-card compliance. Backward-compatible (defaults: `""` and `[]`). +2 tests.

### Counts
- tech-stack: 197 → 238 (+41)
- skills: 110 → 121 (+8 lord skills, 79 dir-based + 42 flat)
- workflows: 54 → 60 (+6)
- lord_skills: 38 → 46 (+8)
- manifest triggers: 222 → 250 (+28)
- tests: 3865 → 3869 (+4 new: 2 audit retention + 2 model card)
- version: 5.10.1 → 5.11.0

## [5.10.1] - 2026-08-31 (Security Hardening + Architecture Cleanup + Docs Sync)

### Security
- **SSRF protection (A2A adapters):** `_is_private_or_reserved_ip()` + `_is_loopback_ip()` now use `ipaddress` module for full IPv4+IPv6 coverage (fc00::/7, fe80::/10, ::1, 127/8, 169.254/16, CGNAT, multicast). DNS resolution re-check blocks hostnames resolving to private IPs. `_validate_endpoint()` extracted as reusable helper. `launch()` now uses `_a2a_open()` for redirect confinement (was plain `urlopen`).
- **RBAC fail-closed:** `AIZEE_RBAC_STRICT=1` denies admin-required tools when no roles are set; non-admin tools stay allowed (was denying all tools — logic bug fix).
- **Audit fail-closed:** `AIZEE_AUDIT_STRICT` defaults to `"1"` (raise on write failure); `=0` for fail-open. Docstring updated.
- **MCP client env allowlist:** `_build_spawn_env()` now uses default allowlist (essential system vars + AIZEE_* + common API key prefixes). `AIZEE_MCP_ENV_PASSTHROUGH=1` for full inherit (dev only). Prevents secret leakage to spawned MCP servers.
- **Supply chain:** all GitHub Actions pinned by 40-char SHA across `release.yml`, `security.yml`, `supply-chain.yml`, `validate.yml`. pip-audit (2.7.0), bandit (1.7.10), build (1.2.2.post1), twine (6.0.1) version-pinned. `|| true` removed from validate.yml pip-audit.

### Architecture
- **CompiledPipeline deleted:** orphaned class removed from `runtime/middleware.py`, `runtime/__init__.py`, and tests. Only Pattern 4 (flat array + iterative closure) remains.
- **Kernel/KernelBuilder exports:** added to `runtime/__init__.py` `__all__`.
- **KernelBuilder.with_probity():** added; `build()` syncs probity to kernel facade + policy_mgr.
- **Kernel middleware:** `_act_via_middleware()` now preserves full denial payload (reason, gate, decision, detail) instead of dropping it.
- **JsonFileStorage:** uses `RLock` (was `Lock`); `flush()` does atomic temp-file + `os.replace()`.
- **_BoundedThreadingHTTPServer:** dashboard thread pool bounded by `Semaphore`.

### Performance
- **telemetry `summary()`:** tail-read with `deque(maxlen=max_lines)` (was full-file read).
- **metrics `_quantile()`:** accepts optional pre-sorted `sorted_values`; `_samples()` sorts once.
- **learning_loop:** batch persist with `_dirty`/`_persist_counter` (threshold=100); `flush()` method added.

### QA / Tests
- **Coverage:** `fail_under` raised from 80% → 95% across `pyproject.toml`, `aizee_cli.py`, `eval/harness.py`, `release.yml`, `validate.yml`, `CONTRIBUTING.md`, `workflows/testing-standards.md`.
- **New test package:** `aizee_mcp/tests/` with `test_mcp_command_validation.py` (shell metachar + allowlist + injection tests).
- **packaging exclude + mypy overrides:** `aizee_mcp.tests*` and `eval.tests*` added.
- **psutil:** moved from `[dev]` to main `dependencies`.
- **Test count:** 3865 tests (was 3561).

### Docs
- **Counts synced:** 109 modules / 110 skills / 54 workflows / 197 tech-stack / 3865 tests across AGENTS.md, README.md, README-AR.md, spec.md, global-workflow.md.
- **Stale 80% coverage references:** fixed in CONTRIBUTING.md, testing-standards.md.
- **Garbled tree characters:** fixed in AGENTS.md package-layout block.
- **Broken BEL char (0x07):** fixed in `.windsurfrules`.
- **global-roles.md:** 29 personas (7 added: MARKETING, GROWTH, BRAND, EMAIL, SOCIAL, CRO, SALES).
- **scripts/update_aizee.bat:** sync list expanded (rules/, .devin/, .github/, installer/, root files).

## [5.10.0] - 2026-08-30 (Dashboard Settings Panel + Schema Migration Framework)

### Dashboard Settings Panel (new UI tab)
- **New "Settings" tab** in the aiZee dashboard with 6 sub-sections:
  - **MCP Servers** — toggle 34 MCP servers on/off, grouped by 9 categories (Core/Freelance/Marketing/Social/Ads/Analytics/CRM/Billing/Other). Bulk group toggle + search filter.
  - **Budget & Costs** — max_tokens, max_cost_usd, max_calls, period, on_exceed, finalization_reserve, token weights, fallback_model (global + session scopes).
  - **Security & Gates** — Guardian (default_decision, kill_switch), MCP Firewall (catch_all_action), Policy (default_action), Loop Detector (window, threshold).
  - **Injection Defense** — 7 defense module toggles + block/suspicious thresholds.
  - **Plugins & Persona** — plugin enable/disable + default persona + multi-persona + autoload lords.
  - **Dashboard & System** — rate_limit, rate_window, max_body_size, bind_host + telemetry + audit retention + memory decay/vector + design tooling + **Restart aiZee** button.
- **6 new API endpoints** in `dashboard/server.py`:
  - `GET /api/settings` — return all or one section (`?section=`).
  - `POST /api/settings` — save a section (`{section, data}`).
  - `GET /api/settings/defaults` — return defaults for a section or all.
  - `POST /api/settings/reset` — reset a section to defaults.
  - `GET /api/settings/mcp-status` — MCP server status + categories.
  - `POST /api/settings/restart` — soft-reload kernel (reset caches + terminate MCP pool + reload settings).
- **Toggle switches, toast notifications, light-theme support, responsive layout** in `dashboard/index.css` (200 lines).
- **570 lines of JS** in `dashboard/app.js` — 6 render functions + collectSettingsData + save/reset/restart + toast + search filter.

### Settings Manager (`runtime/settings.py` — new module)
- **`SettingsManager`** — thread-safe, fail-safe settings persistence to `state/settings.json` (separate from canonical config sources).
- **14 sections**: mcp_servers, budget, guardian, mcp_firewall, policy, loop_detector, injection_defense, plugins, persona, dashboard, telemetry, audit, memory, design.
- **Validation** on save — period, on_exceed, decisions, reserve range, positive integers, booleans.
- **Fail-safe** — missing/corrupt file → defaults (never crash). Corrupt files quarantined to `settings.json.corrupt.bak`.
- **Atomic writes** — `tempfile.mkstemp` + `os.replace` (no partial writes on crash).
- **Deep merge** — partial updates (e.g. toggling one MCP server) don't wipe the rest.

### Schema Migration Framework
- **`SETTINGS_VERSION = 2`** + `_MIGRATIONS` registry + `_register_migration()` decorator.
- **Automatic migration on load** — `_migrate_if_needed()` backs up old file to `settings.json.v{old}.bak`, runs sequential migration steps, bumps version, saves migrated data.
- **Orphaned key pruning** — keys not in `SECTIONS` are removed on load (clean upgrade path).
- **`migrate()` public method** — called by `scripts/update.py` in post-install hooks (step 5).
- **v1 → v2 migration** — ensures `dashboard.trusted_proxies` exists, removes orphaned keys.

### Update Script (`scripts/update.py`)
- **Step 5 added** to post-install hooks: `SettingsManager.migrate()` — runs settings migration after `git pull`.
- Fresh install (no `settings.json`) → "no settings.json (fresh install)".
- Existing file → backup + migrate + merge.

### Tests
- **`tests/test_settings_manager.py`** — 39 tests covering defaults, load/save, validation, section updates, MCP toggles, reset, fail-safe on corrupt file, **migration** (v1→v2, orphan cleanup, backup creation, user value preservation).
- **`tests/dashboard/test_dashboard.py`** — fixed 2 pre-existing version mismatch failures (hardcoded `"5.7.1"` → `config.VERSION`).

### Quality Gates
- ruff check: PASS (4 Python files).
- mypy --strict: PASS (3 Python files).
- pytest: 39/39 settings tests + 84/84 dashboard tests = 123 passed.

## [5.9.0] - 2026-08-29 (Marketing/Freelance MCP Integration + Runtime Wiring + Plugin Hardening)

### Runtime Module Wiring (12 modules → 10 MCP tools)
- **analytics_tools.py** — wired `attribution_model`, `funnel_tracker`, `lead_scorer`, `marketing_compliance`, `pipeline_analytics`. New tools: `lead_score`, `compliance_check`, `pipeline_win_rate`, `funnel_dropoff`.
- **cro_tools.py** — wired `experiment_tracker`, `feature_flags`. Replaced stub `_two_proportion_z` with `experiment_tracker.analyze_ab_test`. New tool: `cro_evaluate_flag`.
- **social_tools.py** — wired `post_queue`. New tool: `social_enqueue`.
- **email_tools.py** — wired `drip_engine`, `crm_manager`. New tools: `drip_create_sequence`, `drip_ready_steps`, `crm_opportunity_transition`.
- All 10 new tools have defensive exception handling: `except (ValidationError, TypeError, ValueError, AttributeError)`.

### Plugin Hardening (27 plugins)
- **mcpServers config** — 27 new entries in `aizee_mcp/config.json` + `.claude/settings.json` (brevo, listmonk, documenso, postiz, twitter, youtube, mostaql, khamsat, google-ads, meta-ads, tiktok-ads, linkedin-ads, posthog, n8n, twenty, hubspot, chatwoot, formbricks, openreplay, growthbook, flagsmith, lago, erpnext, sendgrid, kit, klaviyo, automatisch).
- **on_load validation** — all 27 plugins now validate required env vars on load and log WARNING if missing.
- **_ENV_ALLOWLIST** — `runtime/mcp_client.py` expanded with 27 plugins' env vars (33 new entries).

### Runtime Bug Fixes
- **post_queue.py** — fixed `field(default_factory=list)` → `[]` (broken queue init).
- **pipeline_analytics.py** — `_Bid.won` changed from `bool` to `bool | None`; `win_rate` now excludes pending bids; `ValueError`/`TypeError` → `ValidationError`.
- **experiment_tracker.py** — added validation for conversions > visitors; `NotImplementedError` → `ValidationError`.
- **drip_engine.py** — `ready_steps` now accepts `context: dict | None = None` parameter.
- **marketing_compliance.py** — `ValueError` → `ValidationError`.
- **crm_manager.py** — moved `ValidationError` import to top-level.

### Tech-Stack Fixes
- **9 Context7 IDs verified** — buffer, hubspot, kit, klaviyo, linkedin-ads, mailchimp, mixpanel, sendgrid, tiktok-ads. All resolved via Context7 MCP `resolve-library-id`.
- **2 new tech-stack files** — `n8n-1.md`, `mautic-1.md`.
- **3 skills fixed** — marketing-automation, paid-ads tech_stack refs corrected.

### Skill Compliance
- **growth-loops/SKILL.md** — rewritten to comply with skill schema.
- **manifest.json** — 8 stale workflow filenames corrected.

### Sync Script Fix
- **update_aizee.bat** — added `.claude/` sync (was missing, causing MCP config drift).

## [5.8.0] - 2026-08-28 (Claude Code Skills Import + Design Tooling + Persona Shortcuts)

### New Skills (8)
- **web-design-guidelines** (`skills/web-design-guidelines.md`) — 100+ Vercel rules covering accessibility, forms, dark mode, typography, animation, images, performance, navigation, touch, and i18n.
- **design-taste** (`skills/design-taste.md`) — Design DNA extractor. 4-phase pipeline: Playwright capture → measure tokens → extract Taste DNA (Trigger→Decision→Reason→Evidence) → write {domain}.md + .json.
- **image-to-code** (`skills/image-to-code.md`) — Image-first design-to-code workflow. Mandatory image generation per section, deep analysis, pixel-faithful implementation. DESIGN_VARIANCE=8, MOTION_INTENSITY=5, VISUAL_DENSITY=6.
- **backend-design** (`skills/backend-design.md`) — 13 senior backend reflexes: think-before-coding (6-step), data-modeling-discipline, migration-safety, query-discipline, idempotency, error-handling, observability, security, auth, performance, debugging, testing, boring-by-default.
- **accessibility-auditor** (`skills/accessibility-auditor.md`) — 11 WCAG 2.2 AA specialist agents: ARIA, contrast, keyboard, cognitive, forms, images, media, structure, motion, touch, i18n.
- **web-quality** (`skills/web-quality.md`) — Lighthouse + Core Web Vitals: LCP <2.5s, INP <200ms, CLS <0.1, FCP <1.8s, TTFB <800ms, SEO, Best Practices.
- **motion-design** (`skills/motion-design.md`) — Animation audit from 3 designer perspectives (Kowalski, Krehel, Tompkins) + timing/easing/choreography/purpose/accessibility checklists + severity rankings.
- **qa-automation** (`skills/qa-automation.md`) — 6 Playwright QA agents (smoke, ux, adversarial, performance, mobile, multi-user) + 5-step workflow (discover→manifest→dispatch→collect→report).

### New Runtime Modules (3)
- **DesignSlopVerifier** (`runtime/design_slop_verifier.py`) — AI-slop detection in 7 categories (gradient wash, accent-border cards, SVG illustrations, overused fonts, emoji decoration, 3-column grid, AI headline phrases). Optional injectable vision-model `judge_fn`. Fail-open-safe. 12 tests.
- **PluginRegistry** (`runtime/plugin_system.py`) — Plugin discovery, manifest validation, lifecycle management (DISCOVERED→ACTIVE→ERROR→DISABLED), keyword + persona indexing, hook execution (UserPromptSubmit/PreToolUse/PostToolUse/Stop). 14 tests.
- **DesignLibrary** (`runtime/design_library.py`) — 56 brand design systems catalog (Stripe, Linear, Vercel, Figma...). Load single brand, mix 2-3 brands (simple or granular section mapping), auto-detect project type and suggest best-fit brands. 12 tests.

### Persona System Enhancements
- **Reset Shortcuts (17 triggers):** `/reset`, `#reset`, `/انتحل`, `#شخصيات`, `/بدّل`, `/persona`, `#switch`, etc. in `runtime/persona.py`. When detected, `inject_persona_context` clears existing persona fields and re-detects based on hint text. 15 tests.
- **Status Shortcuts (17 triggers):** `/status`, `#status`, `/حالة`, `#مين`, `/whoami`, `/info`, etc. When detected, populates `context["persona_status"]` with formatted Arabic report (persona name, weight, skills with descriptions, lords with descriptions). 18 tests.
- **personas.yaml:** 8 new lord_skills entries with keyword indexes. UX persona gets 6 design skills, DEV gets backend-design, QA gets qa-automation.

### Kernel Integration
- `kernel.py::_init_core_services` now initializes `design_slop_verifier`, `design_library`, `plugin_registry`.
- `runtime/__init__.py` exports 20+ new symbols.

### Prompt Injection Defense Stack (from earlier in session)
- 7 modules: `injection_detector`, `defensive_injection`, `tool_output_sanitizer`, `prompt_injection_detector`, `dual_llm`, `agent_baseline`, `prompt_injection_suite`.
- 13-technique deterministic scanner + active counter-injection + indirect-injection defense + dual-LLM isolation + behavioral anomaly detection.
- 82 tests across 7 test files.

### Research Reports (2)
- `tech-stack/claude-code-skills-research.md` — Comprehensive study of 50+ Claude Code skills across 6 domains.
- `tech-stack/prompt-injection-research.md` — Prompt injection defense research.

### Quality Gates
- ruff: PASS (all Python files)
- mypy: PASS (6 source files)
- pytest: 154/154 new tests PASS (39 design + 15 reset + 18 status + 82 injection)
- E2E: 17/17 persona scenarios PASS
- Sync: 20/20 files in sync between .ai and aizee

### Numbers
- Skills: 72 → **80**
- Runtime modules: 85 → **96**
- Tests: 3566 → **3680**
- Lord skills: 23 → **31**
- Workflows: 36 → **50**
- Tech-stack refs: 163 → **173**

## [5.7.1] - 2026-08-24 (Comprehensive Review: 17 Fixes Across 125 Files)

### Critical Fixes (3)
- **k8s NetworkPolicy egress** (`deploy/k8s/deployment.yaml`): `to: []` blocked ALL outbound traffic. Fixed to allow HTTPS egress to any destination.
- **schema_contract missing memory_decay** (`memory/schema_contract.py`): `memory_decay` table created in `store.py` but missing from `default_memory_contract()` → schema drift warnings on every init. Added table + index to contract.
- **mcp_firewall.yaml default_action silently ignored** (`runtime/policies/mcp_firewall.yaml`): GATE-B3 restriction caused `default_action: allow` to be silently dropped → MCP tools became `ask` instead of `allow`. Fixed by removing `default_action` and adding catch-all allow rule with priority 0. Also fixed YAML parsing error (unquoted colon in description).

### High Priority Fixes (3)
- **Missing runtime exports** (`runtime/__init__.py`): 12 new module exports missing (ConfidenceGate, LearningLoop, SkillRouter, Bounder, Witness, LazyImport, ReflexionLog, OutputEnvelope, CostProvider, etc.). Added all exports + `__all__` entries.
- **Probity normalization inconsistency** (`runtime/probity.py`): `EnforceFilenameCasing` and `EnforceTdd` checked `("write", "edit")` directly instead of using `normalize_action_type()`. Fixed to use consistent normalization.
- **Constitution regex too narrow** (`runtime/spec/engine.py`): `r"MUST\s+(.+?)(?:\.|$)"` missed principles ending with `!`, `?`, `;`, `:`, or newlines. Fixed to `r"MUST\s+(.+?)(?:[.!?;:]|\n|$)"`.

### Medium Priority Fixes (5)
- **delete_by_source_batch length validation** (`memory/store.py`): No length limit on source strings. Added 1000-char max validation.
- **ConfidenceGate weight validation** (`runtime/confidence_gate.py`): No validation that weights are in [0.0, 1.0]. Added validation with ValueError on out-of-range.
- **LazyImport error handling** (`runtime/quality.py`): Malformed import paths raised cryptic errors. Added path validation + try/except with clear error messages.
- **Priority parsing error handling** (`runtime/policy.py`): `int(r.get("priority", 0))` crashed on non-numeric strings. Added `_safe_priority()` helper with try/except + warning.
- **FTS5 sanitization enhanced** (`memory/store.py`): Parentheses and hyphens not stripped from FTS5 queries. Added to sanitization regex.

### Policy Files Cleanup (6 files)
- Removed `default_action` from 5 non-default policy files (agentic-owasp.yaml, consequence-tiers.yaml, mcp_firewall.yaml, examples/api-rate-limits.yaml, examples/data-exfiltration.yaml, examples/time-based-access.yaml). Only default.yaml now sets default_action per GATE-B3.

### New Tests (17)
- Weight validation tests (5) in test_confidence_gate.py
- LazyImport error handling tests (3) in test_quality.py
- Priority parsing tests (6) in test_policy.py
- delete_by_source_batch validation tests (4) in test_memory_upgrades.py

### Quality Gates
- ruff: PASS (repo-wide, 0 errors)
- mypy: PASS (240 source files, 0 errors)
- pytest: Full suite green (exit code 0, 1 skip for tkinter)

## [5.7.0] — 2026-08-24 (Implementation Plan Remediation: 8 Workstreams, 40+ Items)

### WS-C: Dead Code Removal
- Removed 26 dead runtime modules + their test files
- Updated manifest.json, README.md, README-AR.md, AGENTS.md, spec.md, tech-stack/aizee-5.md
- Runtime module count: 105 → 81

### WS-B: Gate-Contract Repairs
- **GATE-B1**: Structured denial for probity violations (catch `GuardrailViolationError` → structured dict)
- **GATE-B2**: `normalize_action_type()` maps Bash/Shell/Command → exec, Apply/Patch → write
- **GATE-B3**: Audit (rule names in denial), `_MISSING` sentinel prevents None==None escalation, policy `priority` field + sorting, `default_action` writable only by default.yaml
- **GATE-B4**: Deprecated bypass paths `register_action_pipeline()` / `_get_compiled_pipeline()`

### WS-A: Security Hardening
- **SEC-W1**: Dashboard loopback enforcement (`AGENT_OS_HOST`, `_is_loopback_host()`)
- **SEC-W2**: K8s deploy manifests (NetworkPolicy ingress/egress restrictions, README)
- **SEC-W3**: Dashboard robustness (Content-Length parsing, `?limit=` on audit/tracing, SSE headers + max duration)

### WS-D: Eval Overhaul
- **EVAL-W0**: `GateVerdict` unified dataclass + `to_gate_verdict()` adapters (prompt_gate, mcp_firewall, agent_gateway)
- **EVAL-W1**: `eval/pipeline.py` — real kernel.act() pipeline (no vibe checks)
- **EVAL-W2**: 10 executable assertion kinds (eq, contains, not_contains, regex, key_exists, ok_true, ok_false, decision_is, gate_is, custom)
- **EVAL-W3**: `AnchoredDimension` rubric anchored to executable assertions
- **EVAL-W5**: `eval/redteam.py` — red-team runner + SARIF 2.1.0 reporter
- **EVAL-W6**: Per-gate + per-policy breakdown in pipeline results

### WS-E: SDD Enforcement
- **W1**: Task verification (evidence + `verified` flag blocks phase advance)
- **W2**: Constitution enforcement (MUST principles checked against requirements)
- **W3**: State transition history (audit trail in `state_history`)
- **W4**: Drift v2 (file modifications + unapplied deltas + phase regressions)
- **W5**: Paginated spec listing (`list_specs_paginated`)
- **W6**: Delta hardening (validate references, duplicates, empty descriptions)

### WS-F: Memory Upgrades
- **W1**: Deterministic IDs (content hash → stable `mem_XXXX` IDs)
- **W2**: Deduplication (same content → same ID → no-op on re-add)
- **W3**: Fact extraction (heuristic verb-based sentence extraction)
- **W4**: Temporal search (`search_temporal` by valid_from range)
- **W5**: Decay persistence (`memory_decay` table, `record_access`/`apply_decay`/`get_decay_score`)
- **W6**: Search hardening (`search_safe` with length/null-byte/SQL-keyword sanitization)

### WS-H: Confidence Gating
- `runtime/confidence_gate.py` — `ConfidenceGate` with weighted evidence, `ConfidenceVerdict` (frozen), 4 confidence levels, fail-closed

### WS-G: Learning Loop
- `runtime/learning_loop.py` — LEARN-01 hook bindings (auto-record via POST_RESPONSE + ON_ERROR); LEARN-02 record-consolidate-rank-inject with persistence

### WS-I: Skills/Personas
- `runtime/skill_routing.py` — SKILL-W1 `SkillRouter` routing meta-prompt; SKILL-W2 `PersonaDetectorV2` with confidence + ambiguity detection

### WS-J: Misc Quality
- `runtime/quality.py` — W1 `CostProvider`/`FixedRateCostProvider`; W3 assertion helpers; W5 `OutputEnvelope`; W6 `Bounder`; W7 `Witness`/`WitnessRecorder`; W8 `LazyImport`; W9 `ReflexionLog`

### Quality Gates
- ruff: PASS (repo-wide, 0 errors)
- mypy: PASS (240 source files, 0 errors)
- pytest: Full suite green (1 skip for tkinter display)
- 200+ new tests across 11 new test files

## [5.6.0] — 2026-08-23 (Security Hardening + Quality Gates Zeroed + Docs Sync Automation)

### Critical Security Fixes (3)
- **Policy evaluator privilege-escalation** (`runtime/policy.py`): YAML-style `true`/`false`/`null` literals in conditions were parsed as variable names. `flag == true` matched every action MISSING that flag (`None == None → True`). `reversible == true → allow` auto-approved all write/edit/apply regardless of reversibility. Fixed via `_yaml_literals` mapping + fail-closed TypeError handling. 13 regression tests (`test_policy_evaluator_security.py`).
- **Guardian fail-closed** (`runtime/managers/policy_manager.py`): broken `guardian.authorize` now denies with `guardian_error` + audit log instead of silently allowing.
- **approve-via-GET removed** (`dashboard/server.py`): GET `/api/check` is dry-run only; `?approve=1` returns 400. Closes localhost CSRF privilege escalation.

### Security Hardening (9 more fixes)
- **verify_ssl effective** (`aizee_mcp/adapters.py`): False builds a real unverified SSL context (+ init warning); previously returned None = default verified context.
- **A2A timeouts**: launch/poll pass `request_timeout` (default 30s) + SSL context; socket timeouts mark sessions failed instead of hanging.
- **Stable vector ids** (`memory/vector.py`): non-UUID fallback hashes via blake2b (was salted `hash()` → orphaned vectors after restart).
- **Checkpoint thread-safety** (`memory/checkpoint.py`): RLock around shared SQLite connection.
- **Non-strict output validation hardened** (`aizee_mcp/tools/mcp_output_schemas.py`): dropped `model_construct` bypass; invalid fields dropped then re-validated.
- **git_memory path sanitization** (`memory/git_memory.py`): category/entry_id validated against safe-component regex (blocks traversal).
- **CLI error handling** (`aizee_cli.py`): friendly errors for malformed JSON args; sync/graphify report failures instead of tracebacks/silent success.
- **SEO fallback registration** (`aizee_mcp/aizee_server.py`): manual fallback now registers all 8 SEO tools.
- **Dashboard CSP**: script-src 'unsafe-inline' removed — JS moved to external `dashboard/app.js`, inline handlers replaced with addEventListener.

### Dashboard (Design Decisions)
- **Open-access by default**: tokens removed by default; auth is OPT-IN via `AIZEE_DASHBOARD_TOKEN` env only. Safety preserved by 127.0.0.1 binding + read-only GETs + CSRF custom-header on POSTs.
- **Assets served from code directory**: `/`, `/app.js`, `/index.css`, favicons resolve from server code's own directory (`_asset_dir()`) — never from discovered root. Fixes version-mismatch dead UI. Tests use `_ASSET_DIR_OVERRIDE`.
- **Cache-Control: no-cache** on all responses (prevents stale-shell breakage after upgrades).
- **Direct execution hardened**: `python dashboard/server.py` bootstraps sys.path for any CWD.

### Architecture & Refactor
- **spec_engine.py (876 lines) split** into `runtime/spec/` package: models / engine / scaffold / analysis / templates. `runtime.spec_engine` remains a backward-compatible facade.
- **Persona injection unified**: single `inject_persona_context()` in `runtime/persona.py` replaces 3 duplicated blocks (kernel/workflow_manager/workflow).
- **Read-only classification unified**: `PolicyManager._READ_ONLY_ACTIONS` derives from canonical `READ_ACTIONS` in `runtime/policy.py` (+ ChatMessage).
- **ChatManager implemented**: new `runtime/local_responder.py` answers status/budget/workflow/rules/skills/stack intents from live kernel state (zero tokens, honest offline label) instead of hardcoded "Acknowledged".

### Tooling & Docs
- **`scripts/sync_docs.py`** (new): counts + workflow routing table regenerated from filesystem truth; `--check` wired into CI validate workflow.
- **`CONTRIBUTING.md`** added: two-tier testing, code standards, module/skill/workflow recipes.
- **pytest-timeout** wired (300s, thread method) guarding CI against hung tests.
- **True async tests added**: Guardian invoke/ainvoke decorators + A2A adapter executor path.
- **CI validate.yml**: type-check corrected to `aizee_cli.py` (was nonexistent `cli.py`); docs sync check added.
- **Counts synced**: AGENTS.md/spec.md (105 modules / 73 skills / 36 workflows / 163 stack refs); README/README-AR badges updated.

### Quality Gates → Green
- **mypy: 0 errors** across runtime/memory/aizee_mcp/config/cli/dashboard (268 files) — was 7 pre-existing.
- **ruff: 0 errors** repo-wide — was 13 pre-existing.
- **Full suite green** (~4,050 tests), coverage 96.26% (floor 80%).

### Version Bump
- 5.5.0 → 5.6.0 across: pyproject.toml, .aizee-version, manifest.json, README.md, README-AR.md, tech-stack/aizee-5.md, aizee_mcp/API.md, scripts/validate-globals.{py,ps1}, tests/dashboard/test_dashboard.py.

## [Previous] — Dashboard: Assets Served From Code Directory (Version-Coherence Fix)

- **User-reported dead UI** ("Connecting..." stuck, side menu unresponsive in every browser): running the new server while `AIZEE_ROOT` pointed at another install served OLD inline-script markup under the NEW strict CSP, silently blocking all JS. Verified via headless Chromium that matching assets work.
- **Fix**: `/`, `/app.js`, `/index.css`, favicons and logo now resolve from the server code's own directory (`_asset_dir()`), never from a discovered root — UI and server are always the same version. Tests use `_ASSET_DIR_OVERRIDE`.
- Added `Cache-Control: no-cache` to every response so upgraded shells are always re-fetched.

## [Previous] — Dashboard: Open-Access by Default (Tokens Now Opt-In)

- **Design decision**: dashboard authentication is no longer automatic. `state/dashboard.token` files and auto-generation are removed entirely; the only auth source is the `AIZEE_DASHBOARD_TOKEN` env var. Unset (default) = open APIs.
- Safety without a token is preserved by: 127.0.0.1 default binding, read-only/dry-run GETs (`approve` via GET already removed), and the CSRF custom-header requirement on all POSTs.
- Static UI assets (`/`, `/app.js`, icons) are served unauthenticated in both modes, fixing the chicken-and-egg deadlock where the page asking for the token was itself token-protected.
- Startup prints an "Open-access mode" notice; app.js still prompts for a token on 401 when opt-in auth is enabled.
- Direct execution hardened: `python dashboard/server.py` bootstraps sys.path so it works from any CWD.

## [Previous] — Elite Review: Policy Evaluator Privilege-Escalation Fix

### Critical Security Fix
- **`runtime/policy.py` `_SafeEvaluator`**: YAML-style `true`/`false`/`null` literals in rule conditions were parsed as variable names. `flag == true` matched every action MISSING the flag (`None == None → True`). Concretely: `reversible == true → allow` auto-approved all write/edit/apply regardless of reversibility (privilege escalation), and deny rules like `tier-consequential-git-writes` falsely denied benign actions (e.g. ChatMessage "what is the status?"). Fixed via `_yaml_literals` mapping + fail-closed TypeError handling for membership checks on missing attributes. 13 regression tests added (`test_policy_evaluator_security.py`).

### Review Findings Fixed
- **CI validate.yml** type-checked nonexistent `cli.py`; corrected to `aizee_cli.py`.
- **RemoteA2AAdapter**: SSL context memoized (was reloading the system CA store on every poll tick).
- **Dashboard `/app.js` route** now covered by a test (content-type + body).

## [Previous] — Security Hardening + Quality Gates Zeroed + Docs Sync Automation

### Security Fixes (from full project audit)
- **[CRITICAL] Dashboard auth**: `dashboard/app.js` now sends `Authorization: Bearer` on every request; 401 prompts for the token (sessionStorage). The bundled UI previously only worked in ALLOW_NO_TOKEN mode.
- **[CRITICAL] approve-via-GET removed**: GET `/api/check` is dry-run only; `?approve=1` returns 400. Closes localhost CSRF privilege escalation.
- **[CRITICAL] Guardian fail-closed**: broken `guardian.authorize` now denies with `guardian_error` + audit log instead of silently allowing.
- **verify_ssl effective** (`aizee_mcp/adapters.py`): False builds a real unverified SSL context (+ init warning); previously returned None = default verified context.
- **A2A timeouts**: launch/poll pass `request_timeout` (default 30s) + SSL context; socket timeouts mark sessions failed instead of hanging the executor thread.
- **Stable vector ids**: non-UUID fallback hashes via blake2b (was salted `hash()` → orphaned vectors after restart).
- **Checkpoint thread-safety**: RLock around shared SQLite connection in `memory/checkpoint.py`.
- **Non-strict output validation hardened**: dropped `model_construct` bypass; invalid fields dropped then re-validated.
- **git_memory path safety**: category/entry_id validated against safe-component regex (blocks traversal).
- **CLI error handling**: friendly errors for malformed JSON args (check/run/policy/saga/mcp/agent); sync/graphify report failures instead of tracebacks/silent success; doctor passes project_root to Kernel.
- **SEO fallback registration**: manual MCP fallback now registers all 8 SEO tools.
- **Dashboard CSP**: script-src 'unsafe-inline' removed — JS moved to external `/app.js`, inline handlers replaced with addEventListener bindings.
- **Windows token ACL**: dashboard token file restricted via icacls (chmod is a no-op on Windows).

### Product Bugs Fixed
- **nofollow robots directive** now flagged by `seo_audit_page` (feature was tested but never implemented).
- **`multiple-h1` rule_id** test mismatch fixed (test expected nonexistent `h1-multiple`).
- **Guardian foreign defaults removed**: Monica's BaseService permission dependencies no longer shipped in core.

### Quality Gates → Green on main
- **mypy: 0 errors** across runtime/memory/aizee_mcp/config/cli/dashboard (268 files) — was 7 pre-existing.
- **ruff: 0 errors** repo-wide — was 13 pre-existing.
- **Full suite green** (~4,050 tests), coverage 96.26% (floor 80%). Previously-failing SEO network tests were real product bugs, now fixed with mocks intact.

### Architecture & Refactor
- **spec_engine.py (876 lines) split** into `runtime/spec/` package: models / engine / scaffold / analysis / templates. `runtime.spec_engine` remains a backward-compatible facade. Phase-gate logic deduplicated (`_phase_gate`), md5 finding ids → sha256.
- **Persona injection unified**: single `inject_persona_context()` in `runtime/persona.py` replaces 3 duplicated blocks (kernel/workflow_manager/workflow).
- **Read-only classification unified**: `PolicyManager._READ_ONLY_ACTIONS` derives from canonical `READ_ACTIONS` in `runtime/policy.py` (+ ChatMessage).
- **ChatManager implemented**: new `runtime/local_responder.py` answers status/budget/workflow/rules/skills/stack intents from live kernel state (zero tokens, honest offline label) instead of hardcoded "Acknowledged".

### Tooling & Docs
- **`scripts/sync_docs.py`**: counts + workflow routing table regenerated from filesystem truth; `--check` wired into CI validate workflow. Fixed AGENTS.md/spec.md stale counts (88→105 modules, 66→73 skills, 30→36 workflows, 162→163 stack refs), README duplicate table + missing rows (27, 33-35), double-listed memory-sync row.
- **pytest-timeout wired** (300s, thread method) guarding CI against hung tests.
- **True async tests added**: Guardian invoke/ainvoke decorators + A2A adapter executor path (real event loop, timeout/context assertions).
- **Conditional assertion fixed** in `tests/mcp/test_mcp_server.py` (seeded search results must exist and carry fields).
- **CONTRIBUTING.md added** (was referenced but missing): two-tier testing, code standards, module/skill/workflow recipes.
- Removed untracked `fetch-free-keys.py` (conflicted with supply-chain posture) + cleaned references.

## [Previous] — Governance Layer: Market Research + 10 Runtime Modules + 5 Skills + 3 Workflows

### Market Research (2026 AI Coding Governance)
- Analyzed Gartner Magic Quadrant for AI Governance Platforms (June 2026), Sonar State of Code (1,149 devs), Qodo AI Coding Paradox (500 eng), UserQ MENA (500 users), Eshal CX Benchmark (412 leaders).
- Key findings: 42% AI-committed code, 96% don't fully trust AI, 89% had AI production incidents, 28% Arabic churn in MENA, 24-point dialect gap.
- Identified 10 market gaps (G1-G10) and 6 direct competitors (repo-contract, Elastra, Salt Code, Fiddler, GitLab Duo, Databricks Unity Catalog).

### New Runtime Modules (10 added)
- **`runtime/rules_materializer.py`** — Emit aiZee rules → 7 tool formats (CLAUDE.md, .cursor/rules/*.mdc, .clinerules/*.md, .windsurfrules, .github/copilot-instructions.md, CONVENTIONS.md, .devin/rules/*.md). 6-scope precedence. Drift detection. (Closes G2)
- **`runtime/agent_gateway.py`** — LLM/MCP request-response interception. Pre-LLM + post-execution guardrails. ALLOW/REDACT/BLOCK verdicts. 3 built-in guardrails + custom registration. (Closes G1)
- **`runtime/plan_diff_validator.py`** — Plan + diff validation. AST import resolution, dependency guard, unrelated-refactor detection, test gap, forbidden paths. (Closes G3)
- **`runtime/composite_identity.py`** — Dual principal (agent + human) attribution. SHA-256 signature. Thread-safe registry. (Closes G4)
- **`runtime/supply_chain_guard.py`** — Undeclared import detection in 4 ecosystems (Python/Node/PHP/Go). AST + regex. Stdlib exclusion. (Closes G7)
- **`runtime/agent_catalog.py`** — Allowlist of permitted agents/flows/models. RBAC-gated. AgentStatus + ModelTier enums. (Closes G8)
- **`runtime/mcp_securable.py`** — MCP servers as governed securables with GRANT policies (USE/ADMIN/REGISTER). Tool allowlisting. (Closes G9)
- **`runtime/cost_attribution.py`** — Per-agent cost tags + anomaly detection (SPIKE/BUDGET_BREACH/UNEXPECTED_PROVIDER). (Closes G10)
- **`eval/reliability.py`** — reliability@k + security-adjusted reliability@k. Replaces misapplied pass@k. Multi-rollout scoring. (Closes G5)

### New Skills (5 lord-level)
- **`skills/arabic-dialect-lord/`** — 20 rules, 5 dialect families (Gulf/Egyptian/Levantine/Maghrebi/MSA), RTL, code-switching. Competitive moat for MENA. (Closes G6)
- **`skills/agent-governance-lord/`** — 20 rules, gateway enforcement stack, agent/flow/model allowlist, MCP-as-securable, composite identity.
- **`skills/eval-reliability-lord/`** — 18 rules, reliability@k + security-adjusted, multi-rollout mandatory, Docker reproducibility.
- **`skills/supply-chain-lord/`** — 19 rules, dependency guard, SBOM, Cosign, minimum release age, no floating ranges.
- **`skills/compliance-lord/`** — 16 rules, EU AI Act (Art. 9-15), NIST AI RMF, ISO 42001, risk tier classification.

### New Workflows (3 added)
- **`workflows/33-multi-tool-sync.md`** — 5-phase rules materialization (collect → resolve → materialize → drift detect → verify).
- **`workflows/34-agent-gateway-audit.md`** — 5-phase gateway audit (register → intercept requests → intercept responses → composite identity → audit report).
- **`workflows/35-reliability-eval.md`** — 5-phase reliability eval (prepare rollouts → classify → score → report → release gate).

### Updated
- `manifest.json`: +34 triggers, +10 features.
- `personas.yaml`: ARCH+agent-governance-lord+compliance-lord, QA+eval-reliability-lord, UX+arabic-dialect-lord, SEC+supply-chain-lord+agent-governance-lord, LEGAL+compliance-lord, ML+eval-reliability-lord, MLOPS+eval-reliability-lord, +25 keywords.
- `workflows/README.md`: 40 → 43 workflows.
- `runtime/__init__.py`: +34 re-exports.
- `tech-stack/useful-repos.md`: +16 governance/eval/Arabic repos.

### Tests
- 242 new tests across 9 test files. All PASS.
- Full suite: 3830 passed (275s).

### Quality Gates
- ruff: 0 errors. mypy: 0 errors. pytest: 3830 passed. graphify: 13217 nodes/27857 edges. memory ingest: 131 memories.

## [Previous] — Architectural Patterns Implementation (10 Patterns from 24 Top Repos)

### New Runtime Modules (3 added)
- **`runtime/middleware.py`** — Flat middleware pipeline (tRPC-style recursive `callRecursive`) + pre-compiled enhancer pipeline (NestJS-style guards/interceptors/pipes compiled once at registration).
- **`memory/checkpoint.py`** — Checkpoint state management with content-addressed snapshots (Dapr-style state store + LangGraph checkpoint pattern).
- **`memory/schema_contract.py`** — Contract-first schema verification with SHA-256 integrity hashing and drift detection (Prisma-style declarative schema model).

### Enhanced Existing Modules (7 modules extended)
- **`runtime/policy.py`** — Added `GuardrailResult`, `GuardrailRegistry`, `@input_guardrail`/`@output_guardrail` decorators (OpenAI Agents SDK tripwire pattern).
- **`runtime/guardian.py`** — Wired guardrails into `Guardian.authorize()` (input guardrails run before predicate rules; output guardrails via `check_output_guardrails()`).
- **`runtime/authorization.py`** — Added `ProtectedResource`, `Permission`, `ResourceRegistry` with AND/OR/DENY_OVERRIDE aggregate logic and negative permission inversion (Keycloak R→P→P decomposition).
- **`runtime/semantic_search.py`** — Added `hybrid_search()`, `fuse_rrf()`, `fuse_relative_score()` with alpha-blended fusion (Weaviate hybrid search pattern).
- **`memory/vector.py`** — Added `full_scan_threshold` for brute-force/indexed search selection + filter-during-traversal metadata filtering (Qdrant pattern).
- **`runtime/budget.py`** — Added `BudgetAction` enum (WARN/ALERT/REJECT), `BudgetWindow`, `BudgetWindowManager` for multi-window budget enforcement (Stripe/Lambda limits pattern).
- **`runtime/service_catalog.py`** — Added `CatalogEntity`, `CatalogStore`, `PluginRegistry`, `CatalogExtension` with typed relations and multi-index lookup (Backstage entity catalog pattern).
- **`runtime/agent_discovery.py`** — Added `discover_by_labels()` and `discover_by_capability()` for label/capability-based entity discovery.
- **`runtime/prompt_gate.py`** — Added `GradingResult`, assertion functions (`assert_equals`, `assert_contains`, `assert_no_pii`), PII/harm guardrails, adaptive rewriting (DSPy assertion-based prompt validation pattern).

### New Tests (10 files, 291 tests)
- `runtime/tests/test_middleware.py` — 31 tests (flat middleware + compiled pipeline).
- `runtime/tests/test_guardrails.py` — 20 tests (guardrail registry + decorators + Guardian wiring).
- `runtime/tests/test_resource_auth.py` — 31 tests (resource/permission/policy + aggregate logic).
- `runtime/tests/test_hybrid_search.py` — 30 tests (fusion strategies + hybrid search integration).
- `memory/tests/test_vector_search.py` — 29 tests (VectorStore + metadata filtering + operators).
- `memory/tests/test_checkpoint.py` — 22 tests (checkpoint state + content addressing).
- `memory/tests/test_schema_contract.py` — 21 tests (schema contract + drift detection + integrity).
- `runtime/tests/test_prompt_validation.py` — 41 tests (assertions + guardrails + adaptive rewriting).
- `runtime/tests/test_budget_window.py` — 44 tests (BudgetWindow + BudgetWindowManager + ALERT/REJECT).
- `runtime/tests/test_catalog.py` — 30 tests (CatalogEntity + CatalogStore + PluginRegistry + discovery).

### Architectural Patterns Adopted (10 patterns from 24 repos)
1. **Guardrail Tripwire** (OpenAI Agents SDK) — input/output guardrails with tripwire halting.
2. **Checkpoint State** (Dapr/LangGraph) — content-addressed state snapshots for resumable agents.
3. **Hybrid Search Alpha-Blended Fusion** (Weaviate) — parallel keyword+vector search with RRF/relative fusion.
4. **Flat Middleware Array** (tRPC) — recursive `callRecursive` execution with error wrapping.
5. **Pre-Compiled Enhancer Pipeline** (NestJS) — guards/interceptors/pipes compiled once at registration.
6. **Contract Schema with Hash Verification** (Prisma) — declarative schema contract with SHA-256 drift detection.
7. **Resource → Permission → Policy** (Keycloak) — fine-grained authorization with aggregate logic.
8. **Assertion-Based Prompt Validation** (DSPy) — grading results + guardrails + adaptive rewriting.
9. **BudgetWindow ALERT/REJECT** (Stripe/Lambda) — multi-window budget enforcement with severity escalation.
10. **Entity Catalog + Plugin Extensions** (Backstage) — versioned entity schema with typed relations and plugin registry.

### Quality Gates
- `ruff check .` — All checks passed.
- `mypy runtime/ memory/` — No issues (219 source files).
- `pytest` — Full suite passed, coverage 96.89%.
- `eval/harness.py` — `all_pass: true`.
- `validate-globals` — 324 scanned, 0 errors, version 5.5.0 consistent.

## [Unreleased] — Persona, Skill, Tech-Stack & Test Expansion

### New Personas (3 added — 19 → 22 total)
- **`DEVX`** — Developer Experience Engineer (developer portals, SDKs, CLIs, onboarding flows, ergonomics).
- **`MLOPS`** — ML Operations Engineer (model deployment, model registry, feature store, model serving, monitoring).
- **`FINOPS`** — Cloud Cost Optimization Engineer (cloud cost analysis, billing, budgets, reserved/spot instances, savings plans).

### New Skills (6 added — 64 → 68 total)
- **`api-versioning`** — API versioning strategies (header-based, URI-based, deprecation, backward compatibility).
- **`incident-commander`** — Incident command and response coordination (severity routing, comms, postmortems).
- **`code-reviewer`** — Multi-dimensional code review with confidence scoring and actionable feedback.
- **`migration-specialist`** — Database/framework migration planning, execution, and rollback safety.
- **`prompt-engineer`** — LLM prompt engineering (few-shot, chain-of-thought, structured output, eval harnesses).
- **`accessibility-auditor`** — WCAG/ADA accessibility auditing (ARIA, keyboard nav, contrast, screen reader compat).

### New Tech-Stack Files (70 added — 91 → 161 total)
- **AI/ML APIs**: OpenAI, Anthropic, Google AI, Cohere, Hugging Face, Replicate, Together AI, Groq.
- **DevOps**: Docker, Kubernetes, Helm, Terraform, Ansible, Pulumi, ArgoCD, Vault.
- **Vector DBs**: Pinecone, Weaviate, Qdrant, Milvus, Chroma, pgvector, LanceDB.
- **Frameworks**: FastAPI, Django, Flask, Express, NestJS, Spring Boot, Gin, Actix.
- **Data**: PostgreSQL, MySQL, MongoDB, Redis, Elasticsearch, Kafka, RabbitMQ, ClickHouse.
- **Auth**: Keycloak, Auth0, Clerk, Supabase Auth, Okta, AWS Cognito.
- **Payments**: Stripe, PayPal, Square, Razorpay, Mollie, Adyen.
- **Deploy**: Vercel, Netlify, Railway, Fly.io, Render, Cloudflare Workers, AWS Lambda.
- **Languages**: Go, Rust, TypeScript, Kotlin, Swift, Elixir, Zig.

### Updated Tech-Stack Files (7 updated)
- `aizee-5.md`, `python-3.md`, `mcp-1.md`, `pytest-8.md`, `pydantic-2.md`, `tailwind-4.md`, `nextjs-15.md`.

### New Tests (9 files, 148 tests)
- Added 9 test files for previously untested runtime modules — 148 new tests covering edge cases, error paths, and integration scenarios.

### Updated Counts
- Personas: 19 → 22
- Skills: 64 → 68
- Tech-stack files: 91 → 161
- Runtime modules: 87 (unchanged)
- MCP tools: 35 (unchanged)
- Workflows: 30 (unchanged)

## [Unreleased] — Comprehensive Review & Cleanup (Multi-Persona Audit)

### Critical Fixes
- **Mojibake repair**: Fixed UTF-8 encoding corruption (UTF-8 misread as Latin-1/CP1252) across 6 files:
  - `manifest.json`: Arabic SEO triggers (2 keys repaired)
  - `README-AR.md`: 236 lines, 994 character repairs (full Arabic content restored)
  - `Memory.md`: 16 lines, 189 character repairs (emoji + Arabic restored)
  - `workflows/README.md`: 1 line, 3 repairs (≥ symbol restored)
  - `AGENTS.md`: 36 lines, 44 repairs (box-drawing + em-dash restored)
  - `.windsurfrules`: 4 lines, 4 repairs (em-dash restored)

### High Priority Fixes
- **Documentation drift**: Corrected stale module/skill/workflow/tool counts across 6 files:
  - Runtime modules: 60+ → 87 (in AGENTS.md, spec.md, README.md, docs/ONBOARDING_SRE.md, aizee-5.md)
  - MCP tools: 27 → 35 (in AGENTS.md, spec.md, README.md, aizee-5.md, docs/ONBOARDING_SRE.md)
  - Skills: 31 → 64 (in AGENTS.md, spec.md, README.md)
  - Numbered workflows: 36 → 30 (in AGENTS.md, spec.md, README.md)
- **Persona count**: Fixed `global-roles-ar.md` from "17 شخصية" → "19 شخصية"
- **Rule numbering**: Fixed duplicate rule #20 in `global-workflow.md` (second → #21)

### Medium Priority Fixes
- **Legacy naming**: Renamed `tech-stack/aios-5.md` → `tech-stack/aizee-5.md` + updated all references in Memory.md, CHANGELOG.md, and `runtime/tech_stack.py` alias map.
- **Prometheus metrics**: Renamed all `aios_*` metrics to `aizee_*` in `runtime/kernel.py` (6 counters/gauges), `runtime/metrics.py` (11 metric lines), and all related tests.
- **Stale .pyc cleanup**: Removed 317 stale bytecode files (including `aios_server.pyc`, `aios_cli.pyc`) with no corresponding `.py` source.
- **GSAP skill dedup**: Removed redundant `gsap-new/` and `gsap-refactor/` root wrapper directories (Claude Code-specific). `subskills/` is now the single canonical location.
- **Silent exception logging**: Added `logger.debug(..., exc_info=True)` to 5 silent `except Exception: pass/continue` blocks in:
  - `aizee_mcp/aizee_server.py` (tool import + registration + shutdown)
  - `aizee_mcp/tools/workflow_tools.py` (FTS search fallback)
  - `runtime/agent_discovery.py` (agent config parse)
  - `dashboard/server.py` (storage shutdown)

### Low Priority Additions
- **Manifest encoding tests**: New `tests/test_manifest_encoding.py` (4 tests) — validates manifest.json is valid JSON, free of mojibake, has Arabic triggers mapping to SEO audit workflow, and all trigger paths exist.
- **Workflow README count**: Updated `workflows/README.md` to accurately reflect 37 workflow files + 6 reference files (43 total).

### Quality Gates
- ruff: PASS (all checks)
- mypy: PASS (187 source files, 0 issues)
- pytest: PASS (all tests, 97% coverage)
- eval/harness: `all_pass: true`
- validate-globals: 0 errors, 0 warnings

## [5.5.0] — 2026-08-23 (15 Patterns from 15 Repos Study → aiZee Runtime)

### GitHub Repos Study v2 (15 repos analyzed: 5 Laravel + 5 Filament + 5 Node.js)
Deep analysis of top 15 GitHub repositories across Laravel (Invoice Ninja, Bagisto, Monica), Filament, and Node.js (Fastify, Prisma, Remix, NestJS, pnpm). Full report kept outside the repo.

### New Runtime Modules (5 files)
- **`runtime/commands.py`** (NEW): Command ABC + CommandBus with Saga-style rollback. Inspired by Invoice Ninja's `new MarkPaid()` pattern.
- **`runtime/scoped_manager.py`** (NEW): ScopedManager + ScopedRegistry + scoped_factory for context-isolated service instances. Inspired by Filament's `app()->scoped()` + Octane state flushing.
- **`runtime/hook_lifecycle.py`** (NEW): HookRegistry with 6 phases (pre_receive, pre_validation, pre_handler, post_handler, post_response, on_error). Inspired by Fastify's lifecycle hooks.
- **`runtime/layers.py`** (NEW): Layer IntEnum + LayerManifest for numbered package layering. Inspired by Prisma's numbered package prefixes.
- **`runtime/contract_emitter.py`** (NEW): ContractArtifact emitter (JSON schema + TypeScript stubs from Pydantic). Inspired by Prisma's contract-first design.

### New Script (1 file)
- **`scripts/generate_manifest.py`** (NEW): Auto-generate `runtime/__init__.py` re-exports from manifest. Inspired by Remix's `generate-remix.ts`.

### Deepened Existing Modules
- **`runtime/closure_evaluator.py`**: GuardianClosureEvaluator now resolves 14 param names (action, tool, attributes, context, request, decision, rule_name, reason, phase, user, tenant, session, user_id, tenant_id). Inspired by Filament's automatic DI.
- **`runtime/__init__.py`**: +15 re-exports for new modules.
- **`scripts/guard_invariants.py`**: +3 new checks (no_magic_strings, trait_composition, manifest_drift).

### New Tests (89 tests)
7 new test files: `test_commands.py` (13), `test_scoped_manager.py` (14), `test_hook_lifecycle.py` (10), `test_layers.py` (12), `test_contract_emitter.py` (13), `test_generate_manifest.py` (11), `test_closure_evaluator_deepened.py` (16).

### Documentation Updates
- **`tech-stack/filament-4.md`**: +5 rules (Schema separation, sub-navigation, global search, scoped managers, path generators).
- **`tech-stack/filament-5.md`**: +5 rules (Page-based UI, enum traits, minimal plugins, view hooks, asset publishing).
- **`tech-stack/laravel-12.md`**: +5 rules (Command objects, custom casts, fluent chaining, package modularity, search abstraction).
- **`tech-stack/laravel-13.md`**: +4 rules (PHP 8 attributes, contract-first artifacts, state flushing, app warming).
- **`tech-stack/useful-repos.md`**: +10 entries (Laravel/Filament/Node.js tools + reference repos).
- **`tech-stack/laravel-ai-workflow.md`** (NEW): 8 rules for Boost + Compass + FilaCheck pipeline.
- **`skills/backend-frameworks-lord/SKILL.md`**: +7 rules (all 15 patterns).
- **`workflows/29-filament-ai-workflow.md`** (NEW): 15 rules for AI-assisted Filament dev.
- **`workflows/README.md`**: Updated count.
- **`manifest.json`**: +5 triggers, +6 features.

### Quality Gates
- ruff ✅ (0 errors), mypy ✅ (0 errors, 220 source files), pytest ✅ (982 tests, 97% coverage), guard_invariants ✅ (all checks passed), validate-globals ✅ (0 errors, 0 warnings), eval/harness.py ✅ (all_pass: true).

## [5.4.0] — 2026-08-21 (SEO Integration: 5 Repos + 5 Tools Study → aiZee)

### SEO Study (5 GitHub repos + 5 building blocks analyzed)
Deep analysis of top 5 SEO GitHub repositories + 5 SEO tools/building blocks. Full reports kept outside the repo.
- **Repos**: claude-seo (14K stars, parallel agent delegation), open-seo (12K stars, 46 MCP tools), crawlseo (495 stars, GSC+crawler), seo-audit-skill/SEOmator (377 stars, 251 rules), rustyseo (312 stars, Rust log analysis).
- **Building blocks**: GSC API (free official), DataForSEO (paid SERP), Playwright (JS rendering), Common Crawl (free backlinks), Lighthouse/PSI API (free CWV).

### Phase 1 — seo-lord Skill (NEW, directory layout with 7 references + 2 templates)
- **`skills/seo-lord/SKILL.md`**: 20 rules (grounding in Google primary sources, progressive disclosure, parallel analysis, falsifiability-first recommendations, confidence-weighted aggregation, health score 0-100, 251 audit rules, CWV INP-not-FID, schema active/deprecated, GEO/AEO citability, crawl budget, LLM-safe output, free APIs first).
- **`skills/seo-lord/references/`**: 7 files — technical-seo (9 categories), content-eeat (E-E-A-T framework), schema-types (active/deprecated/keep), geo-aeo (AI search optimization), cwv-thresholds (LCP/INP/CLS + measurement), audit-rules (251 rules/20 categories), health-scoring (0-100 algorithm).
- **`skills/seo-lord/templates/`**: 2 files — seo-audit-report, content-brief.
- **`personas.yaml`**: Registered seo-lord as lord skill (40 keywords incl. Arabic). Linked to ARCH, DEV, UX, DOC personas.

### Phase 1 — tech-stack/seo-1.md (NEW)
- 35 rules covering: meta tags, canonical, sitemap, robots.txt, hreflang, JSON-LD schema (active/deprecated), Core Web Vitals (INP replaced FID), URL structure, mobile, security, redirects, images, content quality, E-E-A-T, internal links, GEO/AEO, crawl budget, indexing, IndexNow, social meta, HTML validation, accessibility, JS SEO, health score, audit rules, SEO opportunities, local SEO, e-commerce, international, output formats, falsifiability, prohibitions, free/paid APIs.

### Phase 1 — useful-repos.md + tech_stack.py
- **`useful-repos.md`**: +10 entries (5 SEO repos + 5 SEO building blocks).
- **`runtime/tech_stack.py`**: +10 SEO package aliases (seo, laravel-filament-seo, spatie/laravel-sitemap, artesaos/seotools, etc.).

### Phase 2 — Workflow 27 (NEW)
- **`workflows/28-seo-audit.md`**: 21 rules (detect business type, scope, batch crawl, technical SEO, CWV via PageSpeed API, content E-E-A-T, schema validation, GEO/AEO readiness, links, images, health score, 251 audit rules, GSC data, opportunities, Markdown output, falsifiability, primary-source grounding, LLM-safe output, prohibitions, quality gate, MCP tools).
- **`manifest.json`**: +7 trigger entries (seo audit, seo analysis, search optimization, seo, سيو, تحسين محركات البحث, /seo-audit).
- **`workflows/README.md`**: Updated count 27 → 28, added SEO audit row.

### Phase 3 — MCP SEO Tools (NEW, 8 tools, stdlib only)
- **`aizee_mcp/tools/seo_tools.py`**: 8 tools using only Python stdlib (urllib, html.parser, re, json):
  - `seo_audit_page`: Single page audit (meta, headings, schema, canonical, images, content, health score).
  - `seo_audit_site`: Full site crawl (up to 2000 pages, batch crawler 15 concurrent, aggregate score).
  - `seo_check_cwv`: Core Web Vitals via PageSpeed Insights API (free, no key required).
  - `seo_validate_schema`: JSON-LD extraction + active/deprecated classification.
  - `seo_analyze_content`: E-E-A-T + Flesch readability + citability + word count.
  - `seo_check_geo`: AI search readiness (AI crawler access, semantic HTML, llms.txt, schema).
  - `seo_get_gsc_data`: GSC data (returns OAuth setup instructions if no credentials).
  - `seo_find_opportunities`: Striking distance, low CTR, cannibalization from GSC data.
- **`aizee_mcp/tools/schemas.py`**: +3 schemas (SeoAuditSchema, SeoCwvSchema, SeoSchemaSchema).
- **`aizee_mcp/tools/__init__.py`**: Added register_seo_tools + 3 schema exports.
- **`aizee_mcp/API.md`**: Added "SEO Tools" section (8 tool docs).
- **`pyproject.toml`**: Added seo_tools to mypy untyped-decorator override.
- **`tests/mcp/test_seo_tools.py`** (NEW): 132 tests — all passing.

### Quality Gates
- ruff ✅ (0 errors), mypy ✅ (0 errors), pytest ✅ (132/132 SEO tests + 893/893 total tests passed), MCP auto-discovery ✅ (8 SEO tools registered).
- 5-persona review rounds 3+4 (ARCH + DEV + QA + SEC + DOC): all issues fixed (SSRF via redirects, DNS rebinding, 0.0.0.0, empty @graph, @graph as dict, empty lighthouseResult, empty body, empty rows, charset handling, nested tags, syllables, position=0, deque, compiled regexes, paragraph splitting, nofollow+viewport checks, tel/MAILTO filtering, robots.txt \r\n, cannibalization dedup, TTFB int, cached opener, relative redirect resolution).

## [5.3.0] — 2026-08-19 (Laravel/Filament Tech-Stack Enrichment + Runtime Improvements)

### GitHub Repos Study (10 repos analyzed)
Deep analysis of 10 leading GitHub repositories (5 Laravel + 5 Filament) cloned to an external temp study dir. Full report kept outside the repo (627 lines).
- **Laravel repos**: Bagisto (eCommerce/Concord), Monica (CRM/DDD), Krayin (Modular/MagicAI), BookStack (Wiki/Activity), Koel (Music/Repository+DTO+API)
- **Filament repos**: Filament (framework/Plugin system), SuperDuper Starter Kit (Clusters/12 plugins), Lara-Zeus Sky (CMS/Status enum), MVPable (SaaS/DDD+Actions), Filament-Blog (Faceless/trait-based)

### Phase 1 — Tech-Stack Updates (4 files)
- **`laravel-12.md`**: 10 rules (Repository, Service Layer, DTO, Three-Component Model, Activity Logging, UUID, DDD)
- **`laravel-13.md`**: 12 rules (PHP 8.4 asymmetric visibility, Context API, AI vector search, Custom Builders/Casts, API Resources + Structure Constants, Header-based Versioning, Cursor Pagination, Contracts, License Gating)
- **`filament-4.md`**: 17 rules (Tab-based Forms, Status Enum, Upload/URL Toggle, Configurable Editor, Navigation Badges, Custom Permission Prefixes, Role-based Visibility, Dynamic Branding, Discovery, Authorization, Action Groups, Search Highlighting)
- **`filament-5.md`**: 20 rules (Islands, Async/Defer, Scoped styles, Static Props fix, HasAvatar, CSP-safe build, Schema Pattern, Plugin System, Cluster, ComponentManager, EvaluatesClosures, Macroable, Registry, NavigationManager, Asset Management, Multi-DB Testing, Spatie Media/Tags)

### Phase 2 — New Tech-Stack Files (3 files)
- **`laravel-testing.md`** (NEW): 18 rules (Pest 3+, Two-Tier Testing, Factories, Helper Traits, Custom Assertions, Security Tests, License Mocking, Translation, E2E Playwright, Multi-DB, Parallel, Browser, API Structure, Cursor Pagination, Bus Faking, AAA, Coverage)
- **`laravel-security.md`** (NEW): 25 rules (Sanctum/Fortify/Jetstream/WebAuthn, 2FA, ACL, Multi-Tenancy, Content Filtering, SVG Sanitization, Rate Limiting, Security Headers, ForceHttps, Installer Lockdown, Disposable Email, GDPR, Impersonation, UUID, License Gating, SEC-01 to SEC-10)
- **`filament-plugins.md`** (NEW): 14 rules (Plugin Interface, Registration, Boot Order, Authorization, 12+ Recommended Plugins, Custom Development, Discovery, Configuration, Testing, Theming, Assets, Navigation, Multi-Tenancy, Compatibility)

### Phase 3 — Skill Updates (3 files)
- **`backend-frameworks-lord/SKILL.md`**: 20 rules (IDs for Context7, 4-level Architecture Patterns, Pattern Selection Matrix, Service/Repository/DTO/API/Multi-Tenancy rules, Three-Component Model, Activity Logging, AI Integration, Testing/Security cross-refs)
- **`page-sections-lord/SKILL.md`**: 32 rules (Status Enum, Tab-based Forms, Upload/URL Toggle, Configurable Editor, Navigation Builder, Search Highlighting, Spatie Media/Tags, Password Protection, Sticky/Scheduling, Parent-Child, FAQ/Breadcrumb/Article/Organization Schema, Action Groups, Navigation Badges, Create Option Forms, Auto-slug)
- **`useful-repos.md`**: 65 rules (10 new Laravel + Filament repos added to existing list)

### Phase 4 — New Workflows (3 files)
- **`24-laravel-architecture-setup.md`** (NEW): 22 rules (complexity detection, Service/Repository/DTO/DDD scaffolding, Custom Builders/Casts/Contracts, Actions, Modular Concord, Three-Component, Activity Logging, UUID, Context7 query, composer commands, test commands)
- **`25-filament-plugin-development.md`** (NEW): 22 rules (plugin class creation, register/boot lifecycle, config, authorization, configureUsing, assets, multi-tenancy, navigation, theming, Context7 query, scaffold commands, test commands, compatibility, documentation)
- **`26-laravel-api-versioning.md`** (NEW): 24 rules (RouteServiceProvider, loadVersionAwareRoutes, base + versioned route files, API Resources with Structure Constants, cursor pagination, versioned controllers, deprecation headers, OpenAPI docs, Context7 query, scaffold commands, test commands, backward compatibility)

### Phase 5 — Runtime Improvements (4 files)
- **`runtime/plugin.py`**: Two-phase lifecycle `register()` + `boot()` (Filament pattern). `PluginSandboxError(AizeeError)` replaces `RuntimeError`. Split `load_all()` into `_register_phase` + `_boot_phase`.
- **`runtime/closure_evaluator.py`** (NEW): `ClosureEvaluator` with automatic dependency injection (Filament EvaluatesClosures pattern). Resolution order: named → typed → default → evaluation_identifier → default value → None → error. `GuardianClosureEvaluator` subclass. `ClosureResolutionError(AizeeError)`.
- **`runtime/guardian.py`**: `permission_dependencies` system (Monica BaseService pattern). `authorize()` auto-validates dependencies on ALLOW decisions. `PolicyDeniedError` replaces `PermissionError`. Constants: `EVALUATION_ERROR_REASON`, `NO_MATCHING_RULE_REASON`, `DEFAULT_RULE_NAME`.
- **`aizee_mcp/tools/schemas.py`** (NEW): JSON_STRUCTURE constants for MCP tool responses (Koel pattern). 7 schema classes + `PaginatedResultSchema` + `ALL_SCHEMAS` registry.

### Phase 6 — Bug Fixes + Lint Cleanup (52 → 0 errors)
- **ruff**: Fixed 52 errors across `runtime/`, `aizee_mcp/`, `memory/`, `scripts/`, `eval/` (I001, F401, F811, UP017, SIM105/110/114, RUF001/002/003)
- **mypy**: Fixed 30 `untyped-decorator` errors via `pyproject.toml` override for 4 MCP tools modules
- **adapters.py**: Fixed `asyncio.TimeoutError` not caught in `poll()` (Python 3.10 compat)
- **test_vibe.py**: Fixed unrealistic `latency_ms > 0` assertion for instant mock agents
- **git_memory.py**: Fixed mojibake box-drawing characters in docstring
- **migrations.py + spec_engine.py**: Fixed mojibake unicode arrows (→) in docstrings/strings
- **_compat.py**: Added `# pyright: ignore` directives for try/except MCP SDK imports
- **pyproject.toml**: Added `UP017` to ruff ignore list (Python 3.10 compat — `datetime.UTC` requires 3.11+)

### Tests
- **45 new tests**: `test_closure_evaluator.py` (23), `test_mcp_schemas.py` (14), 5 authorize() auto-validation tests, 4 two-phase lifecycle tests
- **Test fixes**: `test_plugin_guard.py` + `test_guardian.py` updated for `PluginSandboxError`/`PolicyDeniedError`
- **Coverage**: 96.88% (all new files at 100%)
- **Total**: 2773 passed, 2 skipped, 0 failed

### 3-Persona Review (ARCH + DEV + QA-SEC)
- **ARCH**: 14/14 files verified (tech-stack + skills + workflows + README)
- **DEV**: 18/18 files verified (runtime + MCP + tests + configs)
- **QA-SEC**: 12/12 points verified (security + integration + bug fixes + tests)

### Version
- Version bumped to 5.3.0 across `pyproject.toml`, `manifest.json`, `.aizee-version`, `README.md`, `README-AR.md`, `aizee_mcp/API.md`, `validate-globals.py`, `validate-globals.ps1`.

## [5.2.0] — 2026-08-18 (Fourth Audit — External Research-Driven Improvements)

### P0 — Critical Startup Fixes
- **budget.json encryption corruption**: `BudgetManager._load()` catches `InvalidToken` + JSON errors, quarantines corrupt file to `.corrupt.bak`, falls back to defaults
- **mcp FastMCP→MCPServer shim**: `aizee_mcp/_compat.py` re-exports `FastMCP`/`Resource` from new locations after upstream rename

### P1 — New Safety Layers
- **MCP Firewall** (`runtime/mcp_firewall.py`): per-tool-call access control with `allow`/`deny`/`require_approval`, priority-ordered rules, safe AST condition evaluation
- **Loop Detector** (`runtime/loop_detector.py`): hash-based loop detection with sliding window, integrated into `Kernel.act()`

### P2 — Pre-inference + Lifecycle Safety
- **Prompt Gate** (`runtime/prompt_gate.py`): deterministic pre-inference prompt safety scanner (injection, system-override, destructive, exfil, privilege)
- **Trajectory Tracker** (`runtime/trajectory.py`): run-level trajectory tracking with stall detection
- **Approval Service** (`runtime/approval_service.py`): persistent approval lifecycle + multi-channel notifications

### P3 — Tooling + Observability
- **Reasoning Graph** (`runtime/reasoning_graph.py`): directed graph for multi-step governance escalation chains
- **Context Manager** (`runtime/context_manager.py`): 3-level context trimming with atomic group preservation
- **Agent Discovery** + `aizee agents discover` CLI + `aizee skill eject` CLI
- **Guard Invariants** (`scripts/guard_invariants.py`): mechanical code-invariant checks

### P4 — Polish
- **Dashboard theming**: light/dark/auto theme toggle with localStorage persistence
- **4-tier testing**: `workflows/testing-tiers.md` upgraded to FAST/SMOKE/FULL/VIBE
- **Vibe testing** (`eval/vibe.py` + 9 scenarios): LLM-graded behavioral scenarios

### Version
- Version bumped to 5.2.0 across `pyproject.toml`, `manifest.json`, `.aizee-version`, `README.md`, `README-AR.md`, `aizee_mcp/API.md`, `validate-globals.py`, `validate-globals.ps1`.

## [5.1.0] — 2026-08-18 (Third Audit — Hardening & Polish)

### P0 — Critical
- **Dockerfile fixed**: `cli.py` → `aizee_cli.py` (file didn't exist), Python 3.11 → 3.14
- **Exception hierarchy unified**: `GuardrailViolationError`, `ApprovalRequiredError`, `IssueTrackerError`, `MetricNameError`, `MetricDuplicationError`, `LabelValueError` now all inherit from `AizeeError`
- **aizee shim PATH fix**: `update.py` now adds user Scripts dir to PATH on Windows

### P1 — High Priority
- **CI matrix**: Python 3.13 + 3.14 added to test matrix
- **aizee_mcp/API.md version**: Synced to 5.2.0
- **Secure-by-default encryption**: `_get_fernet()` auto-generates key if none set; `AIOS_ENCRYPTION_KEY=plaintext` for explicit opt-out
- **Dashboard token hardened**: `chmod 0o600` on token file
- **Graceful shutdown**: Dashboard + MCP server flush storage + close DB on SIGTERM/SIGINT
- **Log rotation**: `audit.log` + `telemetry.jsonl` rotate at 100MB (5 rotated logs kept)
- **test_chat_manager.py**: 23 new tests for ChatManager
- **Mock time in tests**: `time.sleep()` is no-op in fast tier (autouse fixture)
- **Self-healing integrated**: `AgentManager.check_agents_health()` + `respawn_agent()`

### P2 — Medium
- **StorageBackend explicit conformance**: `InMemoryStorage`, `JsonFileStorage`, `SqliteStorage`, `MemoryStoreAdapter` explicitly inherit `StorageBackend`
- **.env allowlist**: Only known env vars loaded from `.env` files (security)
- **Audit redaction**: Key-based redaction added (not just value-based)
- **CSP strengthened**: `object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'none'`
- **NumPy range tightened**: `>=1.26.0,<2.0`
- **KernelBuilder**: Fluent builder for dependency injection
- **MCP client async/sync unified**: `call_tool` delegates to `async_call_tool` via `asyncio.run()`
- **Test organization**: 10 test files moved from `tests/runtime/` to `runtime/tests/`
- **Weak assertions fixed**: `test_p3_features.py` + `test_dynamic_persona.py`
- **DB connection pooling**: `BaseRepository` pools SQLite connections (pool size 5)
- **DB backup automation**: `--schedule daily/hourly` + `--verify` flag
- **Operational docs**: `docs/OPERATIONS.md`, `docs/DEPLOYMENT.md`, `docs/ONBOARDING_SRE.md`

### P3 — Low
- **Rate limit LRU eviction**: Evict oldest entries when approaching max
- **Plugin sandbox strengthened**: Blocked `__import__`, `globals`, `locals`, `vars`, `dir`, `type`, `classmethod`, `staticmethod`, `literal_eval`
- **Plugin resource-based permissions**: Glob patterns (`Write:/tmp/*`)
- **MCP tool auto-discovery**: Scans `aizee_mcp/tools/*_tools.py`
- **Parametrized tests**: Added more `@pytest.mark.parametrize` coverage
- **Dashboard HTTP logging**: 4xx/5xx logged to stderr
- **K8s secret warning**: Comment added to placeholder
- **Migration rollback**: `MigrationRunner.rollback(version)` with rollback functions

### Version
- Version bumped to 5.2.0 across `pyproject.toml`, `manifest.json`, `.aizee-version`, `README.md`, `README-AR.md`, `aizee_mcp/API.md`, `validate-globals.py`, `validate-globals.ps1`.

## [Unreleased] — 2026-08-18 (Second Audit)

### Fixed — Critical Issues (P0)
- **`cryptography` version mismatch**: Upper bound raised `<46.0` → `<52.0` to accommodate installed 50.0.0. `pip check` no longer warns.
- **`guardian.yaml` missing**: Created `runtime/policies/guardian.yaml` with 10 rules (deny rm -rf, force push, reset --hard, DROP TABLE, eval/exec; require approval for deploy, git push, curl, pip install; deny secret exfil). Guardian gate now active from day 1. Added `regex` operator to `_PredicateEvaluator`.
- **`capabilities: []` empty**: `AgentCapabilities.__init__` now grants 5 default capabilities (read, write, exec, deploy, destructive). `kernel.status()` reports meaningful capabilities. Added `revoke()` method + `defaults=False` option for empty init.
- **`probity.yaml` missing**: Created `runtime/policies/probity.yaml` with 13 rules (block rm -rf, force push, reset --hard, dd, mkfs, chmod 777, curl|bash; block hardcoded secrets, eval, pickle, shell=True, f-string SQL; enforce kebab-case). Probity integrity layer now active.

### Changed — Python 3.14 Targets (P1)
- **`ruff target-version`**: `py310` → `py314`. Enables 3.14-specific linting.
- **`mypy python_version`**: `3.12` → `3.14`. Enables 3.14-specific type checking.
- **`pyproject.toml` classifiers**: Added `Programming Language :: Python :: 3.13` and `3.14`.
- **`ruff` ignore list**: Added `UP042` (str+Enum → StrEnum, needs refactoring) and `UP046` (Generic class type params).

### Added — MemoryStore Public API (P1)
- **`MemoryStore.count()`**: Returns total memory count (public method).
- **`MemoryStore.list_all(kind=None, limit=1000)`**: Lists memories, optionally filtered by kind, most recent first.
- **`MemoryStore.delete_hard(mem_id)`**: Hard-deletes a memory (row + vector). Returns True if existed.
- **`MemoryStoreAdapter` refactored**: Now uses public API only — no more `_conn()`/`_row_to_memory()` private access.

### Added — Test Cleanup + Env Template (P1)
- **`conftest.py` autouse fixture**: `gc.collect()` after each test to close leaked SQLite connections. Reduces `ResourceWarning: unclosed database` warnings.
- **`BaseRepository.close()`**: Added no-op `close()` method for resource cleanup interface.
- **`.env.example`**: Template with all env vars (AIZEE_ROOT, AIOS_ENCRYPTION_KEY, dashboard, Sentry, Upwork, Freelancer, LinkedIn, Graphify).

### Added — CLI Commands + Dashboard (P2)
- **`aizee doctor` expanded**: 7 new checks — guardian.yaml (10 rules), probity.yaml (13 rules), capabilities (5), tech_stack detection (7 entries), cryptography version match, .env.example template. 33 total checks.
- **`aizee memory ingest --watch`**: Auto re-ingests when tech-stack/, rules/, or workflows/ files change. Polls every 2s, Ctrl+C to stop.
- **`aizee spec` CLI**: New command with `list`, `analyze`, `converge`, `scaffold` subcommands. Exposes SpecEngine from terminal (was MCP-only).
- **Plugin auto-discovery**: `PluginManager._discover_plugins()` now auto-loads all `plugins/*/` with valid `__init__.py` when `plugins.yaml` is missing or empty. Previously required explicit listing.
- **`aizee audit` CLI**: New command with `show` (filtered by type/limit) + `verify` (hash chain integrity). Added `AuditLogger.read_entries()` method.
- **Dashboard SSE stream expanded**: Now includes agents, guardian_rules, capabilities, tech_stack (was: version/budgets/metrics only).

### Quality Gate
- ruff ✅, mypy ✅ (174 source files), pytest ✅ (2544 passed, 0 failed, 1 skipped tkinter, 96.42% cov), eval/harness ✅ `all_pass: true`, validate-globals ✅ 0 errors.

## [Unreleased] — 2026-08-18

### Fixed — Python 3.14 Compatibility (P0)
- **`test_guardian.py`**: Replaced `asyncio.get_event_loop().run_until_complete()` with `asyncio.run()` (4 tests). `get_event_loop()` removed in Python 3.14.
- **`test_rate_limiter.py`**: Changed `== 7.0` to `pytest.approx(7.0, abs=0.01)` for float comparison (time drift caused flaky failure: `7.000004053115845 != 7.0`).
- **`test_spec_engine.py`**: exec globals now includes `__file__` to prevent `NameError` when module-level code references `Path(__file__)`.
- **`test_uninstaller_gui.py`**: Added `pytest.importorskip("tkinter")` to prevent collection break on headless/Python 3.14 Windows where tkinter is unavailable.

### Added — Internal Tech-Stack References (P1.1, Dogfooding)
- 7 new `tech-stack/*.md` files for aiZee's own stack: `python-3.md`, `aizee-5.md`, `pydantic-2.md`, `mcp-1.md`, `pytest-7.md`, `pytest-8.md`, `pyyaml-6.md`, `rich-13.md`.
- **`runtime/tech_stack.py`**: `_parse_pyproject_toml()` now registers the project self-name + version and extracts `requires-python` version. Added `aizee` → `aios` alias.
- **Result**: `get_os_status` MCP tool and `kernel.detect_tech_stack()` now return 7 tech_stack entries instead of empty `{}`. aiZee now satisfies `[VER-01]` for itself.

### Changed — Smart Policy Fallback (P1.2)
- **`runtime/policy.py`**: `PolicyEngine.evaluate()` now classifies unmatched actions by type instead of using blanket `default_action`:
  - Read actions (view, read, grep, search, status, etc.) → `allow`
  - Write actions (edit, write, deploy, exec, etc.) → `ask`
  - Destructive actions (rm, delete, truncate, drop, etc.) → `deny`
  - Unknown actions → `ask` (conservative)
  - YAML `default_action=deny` still wins as strict override.
- 4 new tests in `test_policy.py` for classification logic.

### Changed — asyncio 3.14 Compatibility (P1.3)
- **`aizee_mcp/adapters.py`**: `asyncio.get_event_loop()` → `asyncio.get_running_loop()` (4 occurrences in `RemoteA2AAdapter.launch/poll`). Correct API for use inside async functions.
- **`runtime/guardian.py`**: `asyncio.iscoroutinefunction()` → `inspect.iscoroutinefunction()` (deprecated in 3.14, removed in 3.16).
- **`tests/mcp/test_adapters.py`**: Updated 9 mock patches from `asyncio.get_event_loop` to `asyncio.get_running_loop`.

### Added — StorageBackend ↔ MemoryStore Bridge (P1.4)
- **`runtime/storage_backend.py`**: New `MemoryStoreAdapter` class that wraps `MemoryStore` to implement the `StorageBackend` protocol. Enables new code using `StorageFactory` to access the rich `MemoryStore` (SQLite + FTS5 + vector) through the uniform interface. Supports `put` (dict or Memory), `get`, `delete` (soft via invalidate), `scan` (optionally filtered by kind), `keys`, `count`, `clear`, and no-op `flush`/`load`.
- 12 new tests in `test_storage_backend.py` (`TestMemoryStoreAdapter`).

### Fixed — `__file__` Robustness in `__main__` Blocks (P2.1)
- 3 runtime modules (`tree_sitter_provider.py`, `semantic_search.py`, `codegraph.py`) now guard `Path(__file__)` in `__main__` blocks with `"__file__" in globals()` fallback. Prevents `NameError` when exec'd without `__file__` in globals.
- `spec_engine.py` already fixed in P0.3 with module-level guard.

### Quality Gate
- ruff ✅, mypy ✅, pytest ✅ (2527+ passed, 0 failed, 1 skipped tkinter), tech_stack detection returns 7 entries.

## [Unreleased] — 2026-08-17

### Added — Architecture Patterns from spec-kit + Floci
- **Spec-driven templates** (`tech-stack/spec-driven-templates/`): 5 templates (spec, plan, tasks, constitution, checklist) adapted from GitHub spec-kit. Used by `SpecEngine.scaffold_spec/plan/tasks/checklist()`.
- **Spec cross-artifact analysis** (`SpecEngine.analyze_artifacts()`): detects coverage gaps, ambiguity (vague terms without measurable criteria), underspecification ([NEEDS CLARIFICATION]/TODO markers), and constitution violations. Read-only. Workflow `22-spec-analyze.md`.
- **Spec-to-code convergence** (`SpecEngine.converge_to_code()`): assesses codebase against spec/plan/tasks, classifies gaps as missing/partial/contradicts, suggests remediation tasks. Read-only. Workflow `23-spec-converge.md`.
- **Constitution system** (`SpecEngine.set_constitution()` + `validate_checklist()`): per-spec governing principles with MUST/SHOULD enforcement.
- **Pluggable storage backend** (`runtime/storage_backend.py`): `StorageBackend` protocol + 3 implementations (InMemoryStorage, JsonFileStorage, SqliteStorage) + `StorageFactory` with path-based caching and lifecycle management (load/flush/shutdown). Inspired by Floci's `StorageBackend<K,V>` + `StorageFactory`. 41 tests.
- **Multi-index service catalog** (`runtime/service_catalog.py`): `ServiceDescriptor` (frozen dataclass) + `ServiceCatalog` with 6 indexes (by_name, by_kind, by_persona, by_trigger, by_tech_stack, by_lord) + `match_trigger()`/`match_tech_stack()` for ranked text matching + `build_catalog_from_directory()`. Inspired by Floci's `ServiceCatalog`. 28 tests.
- **AizeeError hierarchy** (`runtime/schemas.py`): `AizeeError` base + `PolicyDeniedError`, `BudgetExceededError`, `ValidationError`, `StorageError` subclasses. Each carries `error_code`, `severity`, `context` dict. `to_dict()` for structured logging. Inspired by Floci's `AwsException`.
- **PaginatedResult** (`runtime/schemas.py`): `items` + `next_token` + `total` dataclass for paginated list operations. `to_dict()` + `has_more` property. Inspired by Floci's `PaginatedResult<T>`.
- **AGENTS.md expanded** with Floci-style sections: Architecture, Package Layout, First Principles, Adding a New Runtime Module/Skill/Workflow, Error Handling, Storage Rules, Common Mistakes, Human Handoff, Code Style, Logging, PR Guidelines.

### Branding — Renamed to aiZee
- **Project renamed**: AI Global OS → **aiZee** ("The policy layer for AI coding.").
- **Package**: `aios` → `aizee` (pip install aizee).
- **CLI**: `ai-os` → `aizee` (lowercase, no capital Z required).
- **Env vars**: `AGENT_OS_ROOT` → `AIZEE_ROOT`, `AGENT_OS_DASHBOARD_TOKEN` → `AIZEE_DASHBOARD_TOKEN`.
- **MCP server name**: `ai-global-os` → `aizee` in all agent configs.
- **Files renamed**: `aios_cli.py` → `aizee_cli.py`, `aios_mcp/` → `aizee_mcp/`, `aios_server.py` → `aizee_server.py`, `.aios-version` → `.aizee-version`, `aios_mcp_wrapper.py` → `aizee_mcp_wrapper.py`.
- **Clean break**: no backward-compat alias for `ai-os` (per user decision).

### Added — Uninstaller + K8s + Benchmarks
- **Interactive uninstaller** (`runtime/uninstaller.py` + `aizee uninstall`): per-category keep/delete, optional zip backup, preserves learned data (memory/state/brain/.env) by default. 23 tests.
- **GUI uninstaller** (`runtime/uninstaller_gui.py` + `aizee uninstall --gui`): tkinter GUI with Treeview of categories, Keep/Delete toggle, backup path picker, live log output, threaded execution. 7 tests.
- **Update script** (`scripts/update.py` + `update.bat`): git pull from GitHub, compare local vs remote, pull if behind, re-run post-install hooks (pip install, MCP sync, CLI shim, memory ingest). Preserves learned data.
- **Brain backup** (`scripts/backup_brain.py` + `backup.bat`): backs up memory/, state/, brain/, graphify-out/, .env to `aizee-backup-<date>-<time>/` folder. Metadata file included.
- **Brain restore** (`scripts/restore_brain.py` + `restore.bat`): restores from backup folder, overwrites existing data, `--list` flag shows available backups.
- **Smart auto-merge restore** (`restore.bat` / `restore_brain.py --auto`): reads checkpoint from `state/restore_checkpoint.json`, merges all backups newer than last restore. Memory is merged by timestamp (INSERT new, UPDATE if source is newer, SKIP if older). state/brain/.env take the latest backup's version. Checkpoint updated after each merge. Prevents duplicate processing.
- **One-click .bat launchers**: `update.bat`, `backup.bat`, `restore.bat`, `uninstall.bat` — double-click on Windows, no terminal needed.
- **Kubernetes manifests** (`deploy/k8s/`): Deployment, Service, PVCs, Secret, NetworkPolicy, HelmRelease. Production-ready with securityContext, readiness/liveness probes, resource limits.
- **Performance benchmarks** (`runtime/perf_benchmark.py`): Kernel.act, persona.detect, skill.list, memory.search with mean/median/p95/p99 stats. JSON output mode.

### Fixed — P0/P1 from full audit
- **`spec.md` created**: aiZee now dogfoods its own spec-driven workflow.
- **ruff exclusions removed**: `tests/*` and `skills/*` no longer excluded from linting.
- **mypy exclusions removed**: `tests/`, `dashboard/`, `scripts/` no longer excluded from type checking.
- **`--strict-markers` added** to pytest config: unknown markers now error instead of passing silently.
- **`ActionSchema` documented**: `extra="allow"` is intentional for dynamic action params; added docstring + `ge=0` constraints on `tokens`/`cost`.
- **PROPOSAL + FREELANCE personas merged**: 20 → 19 personas. FREELANCE now covers both proposal writing and platform bidding.
- **Dictatorship/Warlord tone softened**: `[DICTATORSHIP]` → `[STANDARDS]`, "God-Tier SRE & Cloud Dictator" → "Principal SRE & Cloud Architect", "SecOps Warlord" → "SecOps Specialist", "Google Play Ecosystem Warlord" → "Google Play Ecosystem Expert".
- **Dashboard auth warning**: prints explicit security warning when no token is set. Env vars renamed to `AIZEE_DASHBOARD_*` with legacy fallback.
- **subprocess audit**: all 30+ subprocess calls confirmed using list args (shell=False default). No shell=True in production code.
- **Memory.md/state conflict resolved**: all rules now point to `Memory.md` at root (not `state/MEMORY.md`). `state/` remains gitignored for runtime data.

## [5.0.0] — 2026-08-13

### Added — 18 new features (competitive analysis driven)
- **Append-only audit log** (`runtime/audit.py`): SHA-256 hash-chained, tamper-evident audit trail with sensitive key redaction.
- **AST validation** (`runtime/ast_validator.py`): plan/diff validation before and after code modifications.
- **Agent benchmark/eval engine** (`eval/agent_benchmark.py`): persona performance benchmarking with multi-metric scoring.
- **OWASP Agentic Top 10 compliance** (`runtime/agentic_security.py` + `runtime/policies/agentic-owasp.yaml`): 10 security controls for agentic systems.
- **MCP security scanning** (`runtime/mcp_security.py`): static analysis scanner for MCP servers and skills (secrets, dangerous imports, eval/exec).
- **Skills marketplace** (`runtime/skills_marketplace.py`): community skill registry with security scanning before install.
- **AI code review engine** (`runtime/review_engine.py`): multi-dimensional review with confidence scoring (security, quality, performance, maintainability).
- **Git-backed memory** (`memory/git_memory.py`): versioned memory store with git branches per persona.
- **Code compression** (`runtime/code_compressor.py`): AST-based compression (~70% token reduction) for Python + regex-based for other languages.
- **OpenTelemetry exporter** (`runtime/otel_exporter.py`): OTLP/JSON trace exporter with fallback file.
- **Parallel agents** (`runtime/worktree_pool.py`): git worktree-based parallel agent execution pool.
- **Spec-driven development** (`runtime/spec_engine.py`): 4-phase workflow (Specify → Plan → Tasks → Implement) with validation gates.
- **Dynamic evolving personas** (`runtime/dynamic_persona.py`): 3-layer evolution (Core/Accumulation/Deep) with experience tracking.
- **Issue tracker integration** (`runtime/issue_tracker.py`): Linear/Jira/Notion unified client.
- **Agent Command Center** (`runtime/command_center.py`): fleet management dashboard with Kanban board.
- **AI slop detection** (`runtime/ai_slop_detector.py`): detects AI-generated code quality issues (stubs, redundant conversions, verbose comments).
- **Voice interface** (`runtime/voice_interface.py`): cross-platform STT/TTS (Windows SAPI, macOS say, Linux espeak/festival).
- **ACP protocol** (`runtime/acp_protocol.py`): Agent Communication Protocol message broker for inter-agent communication.
- **Spec-driven workflow** (`workflows/21-spec-driven.md`): workflow for spec-driven development.

### Changed
- Version bumped to 5.0.0 across `pyproject.toml`, `manifest.json`, `config.py`, `.aizee-version`, `README.md`, `README-AR.md`.
- `pyproject.toml`: added `eval*` to setuptools packages.find.
- `aizee_mcp/config.json`: standardized aizee and graphify to use wrapper scripts (consistent with .devin/.claude configs).
- `global-roles.md`: added FREELANCE persona (#20) to match `personas.yaml`.
- 551 new tests added (total: 1121 passing).
- 1222 additional tests added from 45 repo-research enhancements (total: 2343 passing).
- ruff clean across entire codebase.

## [Unreleased]

### Added — 45 new enhancements (repo research driven)

Deep analysis of 22 GitHub repositories yielded 45 enhancements across 3 phases.

#### Phase 1 — High-Impact, Low-Complexity (12 features)
- **Parameterized policy conditions** (`runtime/authorization.py`): YAML-based prefix/suffix/allowlist/denylist/max/min/regex/equals conditions. No code changes for new constraints.
- **Lease generation (fencing token)** (`runtime/authorization.py`): Monotonic fencing token to prevent stale session recovery attacks.
- **3 enforcement modes** (`runtime/authorization.py`): DISABLED (dev), OBSERVE (log but proceed), ENFORCE (full).
- **5-gate evidence-based evaluation** (`eval/harness.py`): Scope → Quality → Evidence → Risk → Communication gates.
- **Single-writer atomic file locking** (`runtime/file_lock.py`): Atomic lock files with fsync + post-write verification. TTL-based expiry.
- **SimHash deduplication** (`memory/simhash.py`): 64-bit SimHash with Hamming distance for near-duplicate detection.
- **Heat-based memory prioritization** (`memory/heat.py`): Multi-factor heat scoring: visits + interaction_length + recency with exponential decay.
- **Stall detection** (`runtime/worktree_pool.py`): Detect stalled agents by hashing output. Auto-respawn with max retries.
- **Tether files** (`runtime/worktree_pool.py`): Persistent assignment files with atomic writes for crash recovery.
- **5-gate file filter** (`runtime/review_engine.py`): Binary → User Include → User Exclude → Default Paths → Extension. Deterministic pre-filtering.
- **Hash-tracked spec manifests** (`runtime/spec_engine.py`): SHA-256 hash tracking of generated spec files. Detects manual edits.
- **Delta-based specs** (`runtime/spec_engine.py`): ADDED/MODIFIED/REMOVED sections. Deltas merge cleanly into main specs.

#### Phase 2 — Medium-Impact, Medium-Complexity (18 features)
- **Execution rings** (`runtime/execution_rings.py`): 4 privilege levels (RING_0_ROOT → RING_3_SANDBOX) with trust-score-based assignment + sudo elevation with TTL.
- **3-stage evaluation gate** (`eval/stages.py`): Mechanical → Semantic → Consensus progressive verification.
- **Saga compensation** (`runtime/saga_compensation.py`): Automatic rollback for multi-step transactions. Best-effort compensation in reverse order.
- **Memory consolidation primitives** (`memory/consolidation.py`): Dry-runnable hygiene jobs: dedupe_entities, summarize_long_traces, detect_superseded_facts.
- **5 cognitive sector classification** (`memory/sectors.py`): Episodic, Semantic, Procedural, Emotional, Reflective. Pattern-based detection + sector-specific decay rates.
- **Temporal knowledge graph** (`memory/temporal.py`): Facts with validity windows (valid_from / valid_to). Point-in-time queries.
- **3-mode delegation** (`runtime/authorization.py`): inherit/narrow/none with hop limits to prevent infinite chains.
- **Runtime state machine** (`runtime/authorization.py`): IDLE → INTENT_SET → PLAN_APPROVED → EXECUTING → TERMINATED. Illegal transitions rejected.
- **Provenance tracking** (`runtime/authorization.py`): USER_TRUSTED, EXTERNAL_UNTRUSTED, SYSTEM_GENERATED. External data cannot grant authority.
- **Three-zone memory compression** (`runtime/memory_compression.py`): Frozen + Compress + Active zones. 60% async, 80% sync compression.
- **CodeGraph builder** (`runtime/codegraph.py`): AST-based code graph with functions and call edges. Mergeable across files.
- **CodeGraph reachability** (`runtime/codegraph.py`): DFS-based path finding from source to sink. Configurable max path length.
- **Budget rate limiting** (`runtime/rate_limiter.py`): Per-agent leaky bucket rate limiting. Configurable burst and sustained rates.
- **Self-healing runtime** (`runtime/self_healing.py`): Heartbeat tracking + crash detection + respawn with max retries.
- **Spec constitution validation** (`runtime/spec_validation.py`): Project governing principles that specs must comply with. Pattern-based validation.
- **Spec test scenarios** (`runtime/spec_validation.py`): Gherkin-style acceptance criteria linked to requirements. Feature file export.
- **Spec linkage graph** (`runtime/spec_validation.py`): Track dependencies between specs, requirements, and code. Impact analysis.
- **Fuzz testing harness** (`runtime/fuzz_testing.py`): Random input generation for PDP robustness testing.

#### Phase 3 — High-Impact, High-Complexity (15 features)
- **Tree-sitter symbol provider** (`runtime/tree_sitter_provider.py`): Language-neutral symbol extraction. Pluggable extractors per language.
- **Diff-based code review** (`runtime/diff_review.py`): Reviews only changed lines (diff-based) instead of full file. Parses unified diff.
- **Budget anomaly detection** (`runtime/budget_anomaly.py`): Z-score statistical anomaly detection. Sliding window baseline.
- **Policy decision caching** (`runtime/policy_cache.py`): TTL-based PDP decision caching. SHA-256 key generation. LRU eviction.
- **Memory decay scheduler** (`memory/decay_scheduler.py`): Periodic decay of memory salience based on sector-specific rates.
- **Semantic code search** (`runtime/semantic_search.py`): TF-IDF-like scoring on code tokens. Finds semantically similar functions.

### Added — Previous unreleased items
- **Global Bootloader documentation** (`docs/BOOTLOADER.md`): full boot sequence diagram and agent integration guide.
- **MCP wrapper script** (`scripts/aizee_mcp_wrapper.py`): replaces inline Python code in MCP config files (security).
- Externalized persona definitions in `runtime/personas.yaml` loaded by `runtime/persona.py`.
- New Dashboard and MCP security tests.
- **At-rest encryption** (`runtime/crypto.py`): Fernet-based encryption for `state/budget.json` when `AIOS_ENCRYPTION_KEY` is set.
- **Schema migration framework** (`runtime/migrations.py`): versioned SQLite schema migrations with backup + retention.
- **Observability module** (`runtime/observability.py`): optional Sentry integration + Prometheus export wrapper.
- **E2E test suite** (`tests/e2e/`): kernel lifecycle, policy evaluation, chat, memory, workflows, metrics.
- **MCP API reference** (`aizee_mcp/API.md`): full documentation of all MCP tools and resources.
- **Feature documentation** (`docs/FEATURES.md`): documents approval_cache, hybrid memory, rule_frontmatter, fresh_context, encryption, migrations, observability, MCP modules, kernel facade.
- **Legal docs**: `NOTICE`, `docs/legal/PRIVACY_POLICY.md`, `docs/legal/TERMS_OF_USE.md`, `docs/legal/AI_DISCLAIMER.md`.
- **Supply-chain CI** (`.github/workflows/supply-chain.yml`): OIDC keyless, SBOM (syft), Cosign, TruffleHog secret scanning, dependency-review.
- **Release workflow** (`.github/workflows/release.yml`): PyPI (OIDC), Docker (GHCR), SBOM, Cosign, GitHub Release.
- **CODEOWNERS** (`.github/CODEOWNERS`) and **branch protection** config (`.github/branch-protection.json`).
- **Docs-guard CI check** in `validate.yml`: verifies `aizee_mcp/API.md`, `LICENSE`, `CODEOWNERS` exist.
- **Async MCP client** (`runtime/mcp_client.py`): `async_call_tool` method using `asyncio.subprocess`.
- **Lazy loading**: `PluginManager` is now a lazy property; `parse_frontmatter` uses `@lru_cache`; `detect_tech_stack` is cached per kernel instance.
- **Migration 4.22.0 → 4.22.1** in `scripts/migrate.py`: runs schema migrations, verifies encryption compatibility, creates new directories.

### Changed
- **Kernel refactored** into facade + managers: `PolicyManager`, `WorkflowManager`, `AgentManager`, `ChatManager` in `runtime/managers/`.
- **MCP server split** into tool modules: `memory_tools.py`, `workflow_tools.py`, `policy_tools.py`, `context_tools.py`, `common.py` in `aizee_mcp/tools/`.
- **Repository layer** extracted from `workflow.py`, `saga.py`, `memory/store.py` into `runtime/repository.py`.
- **Magic strings replaced** with enums: `Decision`, `StepType`, `CommandType`, `StepStatus`, `RouteName` in `runtime/enums.py`.
- **Dockerfile rewritten**: multi-stage build, digest pinning, `.dockerignore`.
- **Memory leak fixes**: rate_state TTL, metrics eviction, proc_pool cleanup.
- **pytest config**: `--cov-fail-under=80`, markers, plugins (asyncio, xdist, timeout).
- **bandit config** (`.bandit`): excludes tests, skips B101/B608 false positives.
- **Version pinning**: `npx`/`uvx` versions pinned in `install.sh`, `install.ps1`, `.devin/mcp_config.json`, `.claude/settings.json`.
- `install.sh` and `install.ps1` now verify `cryptography` package during install.
- `pyproject.toml` adds `cryptography>=42.0,<46.0` dependency.
- Version bumped to `4.22.1`.

### Security
- **NOTICE license fixed**: Apache 2.0 → MIT to match `LICENSE` and `pyproject.toml`.
- **Dockerfile**: removed fake SHA digests, switched to version tags; removed `--fix` from validate step; production image no longer installs dev dependencies.
- **GitHub Actions**: replaced all fake/placeholder SHAs with version tags (`@v4`, `@v5`, etc.) in `release.yml`, `supply-chain.yml`, `security.yml`.
- **Plugin sandbox hardened**: added `importlib`, `types`, `builtins`, `runpy`, `multiprocessing` to denylist; blocked `__builtins__` subscript bypass.
- **Guardian read-only whitelist**: `_READ_ONLY_ACTIONS` in `PolicyManager` skips guardian gate for read/chat/query actions.
- **run_workflow validation**: added `is_safe_name()` check to prevent path traversal.
- **RemoteA2AAdapter SSL**: added SSL context with `verify_ssl` config + HTTPS endpoint validation.
- **Agent tool whitelist**: `_SAFE_COMMANDS` for server registration + `allowed_tools` whitelist in `call_tool`.
- **MCP config externalized**: inline Python one-liners replaced with `scripts/aizee_mcp_wrapper.py`.
- **settings.json deny list expanded**: added `chmod`, `chown`, `sudo`, `dd`, `mkfs`, `nc`, `netcat`, `iptables`, `ufw`, `curl|bash`.
- **install.sh macOS fix**: BSD `sed -i` compatibility with `.bak` suffix.
- Dashboard CORS, token auth, CSRF, request-size, and origin-trust fixes.
- MCP path-traversal and input-validation fixes.
- SQL injection fixed in `memory/store.py`, `hybrid.py`, `graph.py` (whitelisted column/table names).
- Hardcoded `D:/.ai` paths removed from `.devin/mcp_config.json` and `.claude/settings.json`.
- Stub adapters in `aizee_mcp/adapters.py` completed/removed with tracking ticket.
- MIT LICENSE added (2024-2025, Moataz Ahmed).

## [4.22.0]

### Added
- New test discipline rule `[TEST-07]`: full `php artisan test` is extreme-necessity-only; when unavoidable, use the fastest targeted form (`--filter`, `--testsuite`, direct Pest/PHPUnit, `--parallel --stop-on-failure`) or skip tests.
- `[graphify]` optional dependency (`graphifyy>=0.8.20,<0.8.21`) and updated `Dockerfile`, `install.sh`, `install.ps1` to build `integrity.manifest` and `graphify-out/` after all source files are present.
- Budget `period` enforcement: `session`/`hourly`/`daily`/`weekly`/`monthly` with per-process session isolation and atomic `BudgetManager`/`AuditLogger` locks.
- Policy engine validates rule schema, loads all `runtime/policies/*.yaml` files, and skips malformed rules instead of crashing.
- Hybrid context retrieval: `VectorMemory.search` allowlist filtering, `MemoryStore.search_vector(kind/source)`, `aizee query`, MCP `query_context`, `ingest_memory`, and `search_memory_vector(kind)`.
- Memory ingestion now covers `skills/` (recursive) and `AGENTS.md`, validates AI file structure, and batches source deletions with relation cleanup.
- CLI `aizee query` for combined FTS + vector search.
- AGENTS.md canonical cross-tool instruction.
- Tool-specific adapters: `.cursor/rules/`, `.claude/`, `.clinerules/`, `.windsurfrules`, `.aider.conf.yml`, `.github/copilot-instructions.md`.
- Runtime kernel: policy, budget, workflow runner.
- Memory service: temporal SQLite-backed memory store with FTS5 and optional vector index.
- Audit logging (`state/audit.log`) for policy, budget, and workflow events.
- MCP server built on FastMCP exposing rules, workflows, memory, policy, and vector search.
- CLI `aizee` with `--root`, `AIZEE_ROOT`, `check --args`, `memory vector`, and `run --context`.
- Dashboard with auto-refresh, CORS, optional bearer auth, and audit endpoint.
- `pyproject.toml`, `ruff`, `mypy`, `pytest` suite, `Dockerfile`, `docker-compose.yml`, and CI workflow.
- Root discovery via `config.py` using `AIZEE_ROOT` or install directory.
- Safe AST-based policy evaluator (no `eval`).

### Changed
- Removed all hardcoded `D:/server/.ai` paths.
- `WorkflowRunner` now uses durable SQLite state and `list_workflows` naming.
- `MemoryStore` uses `row_factory`, FTS5, and `rowid`-based relations.

### Changed
- `pyproject.toml` dependency pins now include upper major-version bounds.
- `mypy` exclude regexes now correctly ignore `tests/`, `skills/`, and `scripts/`.

### Removed
- Dead `scripts/ai_memory_engine.py` and `scripts/requirements-memory.txt` (superseded by `memory/vector.py`).

### Security
- Policy `condition` no longer uses `eval`.
- `LIKE` wildcards escaped in memory search.
- Dashboard supports `AGENT_OS_DASHBOARD_TOKEN` bearer auth.
- `aizee` CLI `check` accepts JSON args only, no shell execution.
