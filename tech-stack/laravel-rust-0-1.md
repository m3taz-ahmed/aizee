[TECH] laravel-rust-0-1
[OBJ] Laravel for Rust 0.1.x beta — full-stack Rust framework on Axum/Tokio/SQLx. Use for controlled evaluation, new experimental services, and AI-agent-friendly application spikes; do not treat as stable production infrastructure before 1.0.
[RULES]
1. [REQ] Beta discipline: releases before 1.0 may break APIs/configuration. Read `Cargo.lock` for the exact `laravel-rust` version and the official upgrade guide before changing dependencies.
2. [REQ] Version baseline verified during adoption research: `laravel-rust` 0.1.5, published 2026-12-03, MSRV Rust 1.99, MIT, repository `laravel/rust-framework`.
3. [REQ] Treat `laravel-rust` 0.1.x and the Laravel CLI as separate artifacts. The CLI creates/runs applications; the framework dependency lives in the application's `Cargo.toml`.
4. [REQ] New applications require Rust 1.99+, Git, and a current Node LTS. The generated skeleton's engines were `^22.18 || ^24.11 || >=26` during research.
5. [REQ] Windows install: use the documented PowerShell installer only after considering supply-chain risk, or manually download the CLI release asset and compare its published SHA-256. The PowerShell installer itself did not enforce checksum verification during research.
6. [REQ] Resolve `laravel` PATH conflicts explicitly. Herd/old Composer installer may win. On Windows inspect `Get-Command laravel -All`; expected new path is `%USERPROFILE%\.laravel\bin\laravel.exe`.
7. [REQ] Create applications with `laravel new <app> --rust`; run `laravel migrate` after configuring the database; run `laravel dev` for server + queue worker + Vite Plus.
8. [REQ] PostgreSQL is the default and preferred parity database. SQLite/MySQL require replacing the `database-postgres` Cargo feature with `database-sqlite` or `database-mysql`; changing `.env` alone is insufficient.
9. [REQ] Architecture: Axum HTTP, Tokio async runtime, SQLx database access. Do not write blocking work directly into async handlers or queue jobs; use the framework's blocking-task facilities.
10. [REQ] Models are typed structs. Column names/types/relationships are compile-checked against the Rust definitions. This does not prove the live production schema matches; migrations and schema drift remain operational concerns.
11. [REQ] There is no lazy loading. Load relationships explicitly with `with`. Treat N+1 prevention as a design constraint, not an optional optimization.
12. [REQ] Migrations compile into the application binary, but deployment still needs runtime assets/directories such as `public/`, `resources/views/`, and `storage/`; do not oversimplify deployment as "one file only".
13. [REQ] Use `db::query!` parameter binding for raw queries. Captured values become bound parameters; never concatenate user input into SQL strings manually.
14. [REQ] Validation/input uses typed structs and explicit fillability/authorization semantics. Do not pass loosely typed maps through domain boundaries.
15. [REQ] Use secret-aware types (`Password`, `PasswordHash`, `RememberToken`) correctly. Do not serialize password hashes, remember tokens, plaintext passwords, session data, or `.env` values into responses/logs.
16. [REQ] Queues support database/Redis/SQS/Laravel Cloud with retries, chains, batches, middleware, failed jobs, and worker concurrency. Use queues for slow or failure-prone work; bound concurrency and use blocking offload for CPU-heavy jobs.
17. [REQ] Durable workflows checkpoint step results and can sleep/wait across deploys. `handle` must remain deterministic; perform I/O inside steps.
18. [REQ] Workflow steps with external side effects must be idempotent. A worker can crash after external work but before recording the step; use the deterministic step key as an idempotency key.
19. [REQ] Inertia React/Vue/Svelte is built in, with SSR and live/deferred props. The default skeleton used React, TypeScript, Tailwind, and Vite Plus during research.
20. [REQ] Tests use `#[laravel::test]`, isolated app instances, parallel execution, time control, and fakes. Prefer in-process HTTP tests over binding real ports.
21. [REQ] Local Reverb is a development server and is not a horizontally scalable production topology. Production realtime requires an explicit decision, commonly managed Reverb/Laravel Cloud until self-hosted scaling matures.
22. [REQ] Production host checking is strict: unexpected hosts can receive `400 Bad Request`. Configure `APP_URL`/trusted hosts deliberately for health checks, alternate domains, and IP access.
23. [REQ] Before deployment set `APP_ENV=production` and `APP_DEBUG=false`. Debug errors can disclose internals. Use `/up` for health checks.
24. [REQ] Use release builds for performance measurements and production. Cold release builds are expensive; measure CI/build cost as part of adoption.
25. [REQ] Official benchmark context: Laravel Rust reached about 1,774 req/s vs 97 for Laravel PHP/Octane in a small read-heavy chirps benchmark, with much lower CPU/RAM at steady load. Treat this as evidence of potential, not a guaranteed application-level multiplier.
26. [REQ] Independent reruns also showed large gains (roughly 12-14x in several comparisons), but query-builder-optimized PHP narrowed the gap. Always benchmark your own endpoints, data shape, writes, sessions, and contention.
27. [REQ] Keep build-cost metrics in the adoption decision: cold release builds measured minutes, and dependency graphs can produce large `target/` directories. Shared Cargo caches help but make bare `cargo clean` cross-application destructive.
28. [REQ] Do not assume Laravel PHP packages, Filament, Nova, Cashier, Livewire, or Composer packages are available. Laravel Rust requires a Rust-native rewrite or integration.
29. [PROHIBIT] Do not present Laravel PHP as deprecated. Laravel PHP continues in parallel; Laravel Rust is an additional track, not a forced migration.
30. [PROHIBIT] Do not adopt for mission-critical production merely because of headline benchmark numbers. Require the workflow in `workflows/71-laravel-rust-adoption.md` and its production gates.
[COMPAT]
- Current line: 0.1.x beta. Patch releases may move quickly; minor pre-1.0 releases may break APIs.
- Supported databases documented during research: PostgreSQL, MySQL/MariaDB, SQLite.
- Laravel CLI release inspected during research: 0.4.0; installer assets included SHA-256 files.
- Generated skeleton defaults observed: edition 2024, Rust 1.99, PostgreSQL+Redis+SQS features, React 19, Inertia, Tailwind 4, TypeScript, Vite Plus.
[REFS]
- https://laravel.com/rust/docs/installation
- https://laravel.com/rust/docs/0.x/upgrade
- https://laravel.com/blog/introducing-laravel-for-rust
- https://laravel.com/blog/laravel-rust-benchmark
- https://crates.io/crates/laravel-rust
- https://github.com/laravel/rust-framework
- https://github.com/laravel/rust
- https://github.com/laravel/cli-releases/releases
