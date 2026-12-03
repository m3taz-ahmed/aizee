[TECH] Rust 1.99 (minimum toolchain baseline for `laravel-rust` 0.1.x; rustc 1.99.1 verified in the aiZee lab environment)
[OBJ] Rust language/toolchain discipline for edition-2024 applications, with reproducible toolchains, strict lints, safe dependency hygiene, and two-tier testing.
[RULES]
1. [REQ] Pin the toolchain in `rust-toolchain.toml` for every application or lab. Use the minimum supported Rust version for framework compatibility, or an exact patch when reproducibility matters.
2. [REQ] Read `rust-toolchain.toml`, `Cargo.toml`, and `Cargo.lock` before loading a more specific Rust or framework reference. Never infer the toolchain from the host `rustc --version` alone.
3. [REQ] Use edition 2024 for new applications unless the framework template requires otherwise.
4. [REQ] Check in `Cargo.lock` for binaries/applications. Do not delete it to resolve dependency conflicts; update deliberately and review the diff.
5. [REQ] Treat warnings as errors in CI: `RUSTFLAGS="-D warnings"` or equivalent Cargo config.
6. [REQ] Run `cargo fmt --check` and `cargo clippy --all-targets -- -D warnings` before done.
7. [REQ] Run `cargo test <filter>` for FAST tier and `cargo test --workspace` for FULL tier. Add `cargo llvm-cov` when coverage reporting is configured.
8. [REQ] Use `Result<T, E>` for fallible production paths. Propagate with `?` or handle explicitly.
9. [PROHIBIT] No `unwrap()` / `expect()` in production paths. Tests may use them when failure is the assertion.
10. [PROHIBIT] No `unsafe` without a written invariant, review, and a reason safe Rust cannot express the operation.
11. [REQ] Prefer borrowed data (`&str`, slices, references) over unnecessary clones in hot paths; measure before micro-optimizing.
12. [REQ] Use Tokio-aware async discipline: never run blocking CPU/IO work directly on the async runtime; use framework/task spawn-blocking facilities.
13. [REQ] Bound concurrency, connection pools, timeouts, and retries. Unbounded fan-out is an outage mode.
14. [REQ] Use feature flags to compile only required database/cloud integrations. Fewer dependencies means smaller build cost and attack surface.
15. [REQ] Run dependency audit before production adoption: `cargo audit`; use `cargo deny check` where a `deny.toml` policy exists.
16. [REQ] Keep release builds in CI or a warm builder. Do not measure application performance in debug mode.
17. [REQ] Use `cargo build --release` for deployment artifacts and strip/debug configuration deliberately according to observability needs.
18. [REQ] Be careful with shared `CARGO_TARGET_DIR` caches: they speed repeated builds, but bare `cargo clean` can delete artifacts used by multiple applications.
19. [REQ] On Windows, verify executable resolution with full paths when multiple toolchains/installers exist. Do not assume the first `cargo`/`laravel` on `PATH` is the intended one.
20. [PROHIBIT] Never silence compiler or Clippy warnings crate-wide to make CI pass. Allow a lint only at the smallest scope with a comment explaining why.
[COMPAT]
- `laravel-rust` 0.1.x declares MSRV Rust 1.99.
- Rust 1.99.1 was present in the aiZee lab environment during the December 2026 Laravel Rust adoption spike.
- Edition 2024 is the expected application edition for the current Laravel Rust skeleton.
[REFS]
- https://doc.rust-lang.org/std/
- https://doc.rust-lang.org/cargo/
- https://rust-lang.github.io/rust-clippy/
- https://github.com/rustsec/rustsec/tree/main/cargo-audit
