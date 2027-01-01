[TECH] Blood 0.0.30
[OBJ] Self-hosting systems language (native LLVM + WASM) with ownership-without-GC, compile-time service injection, refinement types, structured concurrency, and property/model-based testing. Pre-alpha: zero back-compat — every rule here is valid for the 0.0.30 snapshot only; check `workspace.blood` `toolchain:` pin first and migrate with `blood rewrite --to X.Y.Z`.
[DETECT]
- Blood projects pin via `workspace.blood`/`package.blood` `toolchain: "X.Y.Z"` — no lockfile in the npm/cargo sense; read the pin, then load this file only if it matches 0.0.30.x, else fetch matching upstream `skills/blood` from the pinned repo tag.
- Full language reference: `skills/blood-lang/` in aiZee (mirrored upstream references + ecosystem map). Grep references on demand — never bulk-read.
[RULES]
1. [REQ] Before writing ANY helper, run `blood pkg search <kw>` and `blood map --sig 'std.*<kw>*'` — ~100 first-party packages exist (http/sql/ui/tui/mcp/grpc/tls/csv/regex/verify/...). Hand-rolling existing functionality is the #1 violation.
2. [REQ] Inner loop is `blood test` (incremental, reaching tests only). Finish gate: `blood check` + `blood lint`; `blood build` for binaries. `check`/`test`/`build` NEVER edit files.
3. [REQ] Ownership: `let` (never `let mut`); params borrow unless `mut`/`move` and call sites must say so (`f(mut x)`); `.clone()` explicit; `linear struct` consumed exactly once; `<T: ?Discard>` for linear generics.
4. [REQ] Effects: anything outside the program is a service in `needs`; wire with `provide { Layer }`. Tests use in-memory layers (`std.sys.MemFs`, `std.sys.Clock.Fixed`, `std.tasks.Tasks.Deterministic`). Narrowest service wins — never widen to `std.sys.Host` in libraries.
5. [REQ] Failures: declare in `fails { E }`; propagate `?`, default `??`, `try f()` for Result; struct errors `fail E {}`, enum errors `fail .V`. No `.unwrap()` — it does not exist.
6. [REQ] Variants: `.Some(x)`/`.Ok(x)`/`.Err(e)` leading-dot; bare `Some(x)` refused in expressions. `match` exhaustive; prefer `if x is .Some(v)` and `let .Some(v) = x else { return }`.
7. [REQ] Strings: interpolation `"hi $name (${expr})"` — `"$u.age"` is WRONG (`${u.age}`); no `+` on str, use `s.push(t)`; `x.to_u64()` not `as`; char literals `'a'` type by slot.
8. [REQ] Clone discipline: `v.get_view(i)`/`m.get_view(k)` borrow, `v.get_cloned(i)` clones when needed — `v.get(i)?` silently clones (ratcheted trap). `Vec.append_move` over `append_cloned`. `std.mem.take/replace` for slot swaps. `to_str()` already owns — never `.clone()` it.
9. [REQ] Crypto/TLS: real apps MUST `provide { crypto.awslc.Sys, crypto.awslc.Live, tls.awslc.Sys, tls.awslc.Live }`; tests may use `*.Unaudited`; `tls.Disabled` for no TLS. http/grpc/pg/redis/jwt fail without a backend.
10. [REQ] Testing: `test "name" { assert x }` beside code; property tests via `(seed: u64, mut random: std.Tape)` auto-shrink; `pkg/verify` for model checking; `std.sim` for deterministic simulation with fault injection; `@budget(max_heap_allocs: 0)` proves alloc-free paths.
11. [REQ] `@derive` codegen: `std.Json`, `cli.Command`, `http.Api`, `sql.Row`, `Copy/Eq/Ord/Hash/Show/Default`. Never hand-roll what a derive emits. NEVER `@derive(Clone)` or `impl std.Clone` — refused; Clone is structural.
12. [REQ] Arithmetic is overflow-CHECKED in dev AND release. Use `checked_add`/`wrapping_add`/`@overflow(wrap)` deliberately. Division/remainder stay checked even under wrap.
13. [PROHIBIT] No `unsafe` in `.blood` — it doesn't exist for users; FFI is the only trust boundary (`allow_ffi`, `extern service`, `@export`).
14. [PROHIBIT] `std.Map`/`Set`/`OrderedMap` unseeded — HashDoS on untrusted keys. Use `std.SecureMap`. Never `dbg()` in external deps. No `/* */` comments. No trailing `;` style. No recursion for unbounded iteration (no TCE — use stateful `loop` + `continue`).
15. [PROHIBIT] Bare items parse as public but are lint-meat — write explicit `pub`/`priv` on every item and field.
16. [REQ] Security: secrets in `std.Redacted<T>`/`std.crypto.Secret`; validate input via refinement types (`type Percent = u64 where self <= 100`); `requires`/`ensures` runtime contracts on free fns.
17. [REQ] Arabic/RTL/i18n status (verified 2027-01-01): (a) web apps — USE `blood-web`: browser does all shaping/bidi; `web.head` supports `lang` + `.Rtl` direction; `web.intl` bridges browser Intl (Arabic locales, Arabic-Indic digits, relative time) at zero cost when unused. (b) native `pkg/ui` — shaping via platform (CoreText/DirectWrite/HarfBuzz FFI) correct on mac/win/linux; UAX #9 bidi implemented in pure Blood (`ui.tokens.bidi`); BUT editor caret/hit-testing is LTR-optimized with degraded RTL fallback — avoid complex Arabic text editing for now. (c) terminals — `pkg/vt` reorders RTL lines correctly but terminals can't join letters (platform limit). (d) GAPS: no GSUB/GPOS shaping in pure-Blood `text.font` (pure-Blood rasterization outputs UNJOINED Arabic), bidi explicit isolates/embeddings unimplemented, no UCA collation. Plan around these or contribute upstream.
18. [REQ] Windows host: experimental — Clang 16+, lld-link, MSVC Build Tools, Win SDK required; `install.ps1` to `$env:LOCALAPPDATA\Programs\Blood`; `$env:BLOOD_CC` if clang resolution fails; cache in `%LOCALAPPDATA%\blood\cache`.
[COMPAT]
- v0.0.15: `--release` defaults to LLVM -O3 (`--lto=thin` adds ThinLTO)
- v0.0.17+: brace closures `{ x => }` canonical (legacy `|x|` still parses)
- v0.0.23+: cache outside projects (`~/.cache/blood`, `%LOCALAPPDATA%\blood\cache`)
- v0.0.30: snapshot of aiZee `skills/blood-lang` references (Dec 2026)
- WASM: `--target wasm32-unknown-unknown` freestanding / `wasm32-wasip1` with Stdio; SIMD128 default on; single-threaded
[REFS]
- https://github.com/anomalyco/blood (compiler, docs/guide, skills/blood)
- https://blood-lang.org
- aiZee `skills/blood-lang/references/{language,traps,errors,packages,ecosystem}.md`
