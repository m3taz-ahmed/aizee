---
description: Laravel Rust adoption spike — version-locked evaluation, small vertical slice, honest benchmark, agent-code review, and adopt/trial/hold/avoid decision
trigger: laravel rust adoption, laravel rust spike, laravel rust benchmark, evaluate laravel rust, لارافيل راست تقييم
---

# Laravel Rust Adoption Workflow

Use this before recommending Laravel Rust for a real project. The goal is evidence, not excitement. Default posture for 0.1.x beta is **Trial** for isolated experiments and **Hold** for existing production systems.

## Steps

1. Confirm the task is Laravel Rust, load `laravel-rust-lord`, and record CLI/Rust/Node/framework versions.
2. Resolve installer PATH/shadowing and verify CLI release integrity where required.
3. Scaffold a small lab outside the aiZee repository or in an ignored scratch area.
4. Build one thin vertical slice covering typed input, authz, read/write, eager loading, queue/workflow idempotency, UI/API, and tests.
5. Run targeted Cargo tests first, then workspace tests, fmt, Clippy, and relevant frontend checks.
6. Measure cold/incremental build time, release cost, binary size, target-dir size, memory, and developer friction.
7. Benchmark a representative endpoint against the real Laravel PHP/Octane comparator, recording latency distribution and resource use.
8. Review agent-generated code for version discipline, framework correctness, security, workflow replay, and benchmark honesty.
9. Check every production gate and classify missing items as stability, ecosystem, realtime, build-cost, or team-readiness risks.
10. Write the adopt/trial/hold/avoid decision record with exact evidence, owner, rollback plan, and next review trigger.

## Phase 0 — Scope and sources

1. Confirm the request is Laravel Rust, not Laravel PHP or generic Rust. Load `skills/laravel-rust-lord/SKILL.md` when present.
2. Query Context7 as required. If it resolves to Laravel PHP rather than Laravel Rust, state that limitation and use official Laravel Rust docs, crate metadata, GitHub source, and the generated app's `.agents/skills/`.
3. Record exact versions before writing anything:
   - Laravel CLI binary version and path,
   - `rustc`/`cargo` versions,
   - Node/npm versions,
   - generated app `laravel-rust` crate version from `Cargo.lock`.
4. Choose a lab directory outside the aiZee repo or in an ignored scratch area. Never commit `target/`, build caches, `.env`, or large binaries.

## Phase 1 — Controlled installation

1. On Windows inspect `Get-Command laravel -All` before installing. Resolve Herd/old Composer installer shadowing explicitly.
2. Prefer manual CLI download + SHA-256 comparison for controlled environments. Record asset name, version, expected hash, and observed hash.
3. Verify prerequisites: Rust 1.99+, Git, Node matching the generated app's engines.
4. Scaffold with `laravel new <name> --rust`; if PATH is unresolved, use the explicit verified binary path.
5. Record scaffold duration and failures. Do not hide environment friction — it is part of developer-experience evidence.

## Phase 2 — Small vertical slice

Build one thin slice only. Do not recreate a production app.

Required slice:

- one authenticated or session-aware endpoint,
- one typed input/validation boundary,
- one write path,
- one read path with at least one relationship eager-loaded explicitly,
- one queued job or durable workflow with an idempotency key,
- one Inertia page or API response,
- at least three focused tests using `#[laravel::test]`,
- one negative/security test (validation, authorization, or missing model).

Keep it small. If a feature needs a missing Composer-package equivalent, stop and record ecosystem cost instead of building a large workaround.

## Phase 3 — Verification matrix

Run and record:

```powershell
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo test <targeted-filter>
cargo test --workspace
```

When frontend assets exist, run the generated app's own targeted frontend tests/build commands. Do not impose aiZee's Python suite on the Rust app.

Measure:

- cold debug build time,
- incremental build time after one small source edit,
- cold release build time when feasible,
- binary size,
- `target/` size,
- CPU/RAM during build and runtime where practical.

## Phase 4 — Honest benchmark

Benchmark only a representative endpoint. Never benchmark a hello-world endpoint and then claim application-level throughput.

Minimum measurements:

- throughput at a sustainable concurrency level,
- p50/p95/p99 latency,
- error rate,
- CPU and RAM,
- database CPU/connections if visible,
- wake-from-idle behavior if relevant.

Preferred comparators, in order:

1. the real existing Laravel PHP endpoint,
2. Laravel PHP + Octane equivalent,
3. query-builder-optimized PHP control,
4. Laravel Rust implementation.

Use k6 when available. If k6 is absent, use a reproducible local load tool or a clearly documented smaller harness; do not pretend the result is production-grade. Store raw command, duration, concurrency, versions, and machine specs with the result.

## Phase 5 — Agent-generated-code evaluation

Review code the agent produced as a first-class output. Check whether it:

- read `Cargo.lock` and used version-matched docs,
- avoided Laravel PHP assumptions,
- used explicit eager loading,
- kept input typed and authorization-aware,
- used bound SQL parameters,
- placed workflow I/O inside steps,
- added idempotency keys for external side effects,
- used fakes/in-process tests,
- respected Trusted Hosts/production config,
- avoided unsupported production-realtime claims.

Classify failures as framework-syntax gaps, aiZee-routing gaps, security gates, or measurement gaps. Feed routing failures back into `eval/trigger_cases.json` and static scenarios.

## Phase 6 — Decision record

Write a concise decision record with exactly one verdict:

- **Adopt** — all production gates pass and scope is isolated/new.
- **Trial** — use for prototype/internal/non-critical service with rollback.
- **Hold** — promising but blocked by stability, ecosystem, realtime, build cost, or team readiness.
- **Avoid** — benchmark-driven rewrite or hard dependency gaps make it unsuitable.

The decision record must include:

1. exact versions and commit/date,
2. workload benchmark summary,
3. build/developer-experience cost,
4. unresolved risks,
5. next review trigger,
6. owner and rollback plan.

## Anti-patterns

- No production migration recommendation from vendor benchmark alone.
- No copying Laravel Rust docs wholesale into aiZee; use versioned delta knowledge.
- No treating compile-time typed models as proof the live database schema is correct.
- No claiming horizontal self-hosted Reverb readiness without proof.
- No large spike committed into the aiZee repository.
- No deleting `Cargo.lock` or using bare shared-cache `cargo clean` casually.

## References

- `skills/laravel-rust-lord/SKILL.md`
- `skills/laravel-rust-lord/references/benchmarks.md`
- `skills/laravel-rust-lord/references/windows.md`
- `skills/laravel-rust-lord/references/production-gates.md`
- `tech-stack/rust-1-99.md`
- `tech-stack/laravel-rust-0-1.md`
