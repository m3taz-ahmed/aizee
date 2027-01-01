# Blood guides

Offline reference cards in `share/guide/` (`share/blood/guide/` on Windows); work outside a project.

`blood guide` prints a one-screen start, `blood guide std` everyday `std` signatures, `blood pkg search [query]` the offline package catalog (check before hand-rolling), and `blood guide <topic>` a card:

| Topic | Covers |
| --- | --- |
| [`language`](language.md) | Syntax, types, structs/enums, pattern matching, traits, generics, loops, closures, visibility |
| [`ownership`](ownership.md) | Borrows, mut/move at call sites, linear types, 24-byte buffers, views, clone ladder |
| [`effects`](effects.md) | needs/fails/provide, callbacks/traits, try/catch, ?/??, defer/errdefer, diagnostic codes |
| [`bytes`](bytes.md) | Bytes, [u8], str vs `Vec<u8>`, what copies vs borrows, UTF-8, Reader, bind.Pack |
| [`packages`](packages.md) | package.blood, workspace.blood, blood pkg, blood toolchain, and finding Blood's own packages |
| [`concurrency`](concurrency.md) | Tasks, Tasks.Live, scoped parallelism, channels, Mutex, atomics, cancellation |
| [`resilience`](resilience.md) | pkg/schedule retries and budgets, pkg/ratelimit, pkg/pool, Semaphore, SingleFlight, timeouts |
| [`http`](http.md) | pkg/http Client, layers, App, Router, @derive(http.Api), SSE, WebSocket, H2/H3, TestServer |
| [`telemetry`](telemetry.md) | std.Log, spans, pkg/log layers, pkg/metrics, pkg/otel, otel.http, otel.grpc |
| [`testing`](testing.md) | test blocks, assert, dbg(), TempDir, MemFs, blood test flags, --seeds, pkg/verify |
| [`ui`](ui.md) | pkg/ui GUI, ui.app, ui.kit widgets, iOS/Android/web hosts, layout lints, tokens |
| [`tui`](tui.md) | pkg/tui cell UI, tui.kit widgets, TestApp, VList, pkg/terminal |
| [`perf`](perf.md) | blood profile, blood bench, @budget, @overflow, SIMD, hidden clones, files and sockets |
| [`ffi`](ffi.md) | Declaring C code, extern service, @export, abi.C, library builds, WebAssembly |
| [`style`](style.md) | Everyday Prefer/Avoid idioms, package/file layout, visibility, fluent config, build DSLs |
| [`naming`](naming.md) | Canonical vocabulary, lookup/ownership suffixes, predicates, avoiding stutter |
| [`traps`](traps.md) | Common compiler/runtime traps, CLI refusals, and what Blood does not have yet |
| [`upgrading`](upgrading.md) | blood update, toolchain use, UPGRADE.md, api-diff.txt, pkg update, rewrite, lint --fix |

## Changing a card

1. Edit the card here. [`topics.tsv`](topics.tsv) holds each card's title, summary and size limit; copy a changed summary into the table above.
2. Put its `blood` code in [`examples_tests.blood`](examples_tests.blood) too, so CI compiles it. Code that needs `pkg/ui` goes in [`guide_tests.blood`](../../pkg/ui/app/guide_tests.blood).
3. Run `blood-dev gen-guide --check` (releases stage expanded cards to `share/guide/`).

`<!-- include: path -->` on its own line pulls in a whole file.
