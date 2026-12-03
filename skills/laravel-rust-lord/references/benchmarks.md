# Laravel Rust benchmark evidence

Use this file before making any performance claim. The correct answer is never just "18x faster".

## Official Laravel benchmark

Methodology disclosed by Laravel:

- Same small chirps API across frameworks.
- PostgreSQL/MySQL-backed simple dataset; read-heavy behavior.
- 80/20 feed/single-chirp traffic mix.
- k6 ramp toward high concurrency/RPS.
- Best failure-free 10-second window reported.
- Laravel PHP ran on Octane + FrankenPHP, not naive PHP-FPM.

Headline results:

| Framework | Approx. peak throughput |
|---|---:|
| Laravel Rust | 1,774 req/s |
| Rocket | 1,623 req/s |
| Beego | 1,596 req/s |
| Rails | 253 req/s |
| Django | 183 req/s |
| Laravel PHP/Octane | 97 req/s |

Steady 50 req/s resource comparison:

| Metric | Laravel Rust | Laravel PHP |
|---|---:|---:|
| CPU | 4.2% | 52.4% |
| RAM | 16 MB | 134 MB |
| Median wake-from-sleep | 154 ms | 712 ms |

Interpretation: throughput and efficiency gains are real in this workload, but Rocket/Beego were close to Laravel Rust. The unique proposition is Laravel-style productivity near top-tier Rust performance, not magic unavailable elsewhere.

## Independent rerun — Meet Modi

On one pinned core:

- Laravel Rust: about 1,243 req/s.
- Laravel PHP: about 86 req/s.
- PHP using query builder instead of Eloquent: about 543 req/s.

Important insight: much of the gap in the simple endpoint was ORM hydration/serialization cost. Rust remained about twice the stripped PHP result in that test, not 14x.

Build-cost observations from the same rerun:

- cold release build around 8 minutes on the constrained machine,
- incremental release rebuild around 2m20s,
- hundreds of crates,
- large `target/` directory,
- binary around tens of MB.

## Independent Hetzner replication

A separate replication reported approximately:

- Laravel Rust: 1,991 req/s,
- Laravel Octane: 167 req/s,
- PHP-FPM: 93 req/s,

on one dedicated vCPU under its own methodology. Do not compare these numbers directly with the official k6 run; compare within each study only.

## Required caveats

1. Benchmarks were small, simple, and mostly read-heavy.
2. Write-heavy workloads, lock contention, complex transactions, auth/session overhead, external API latency, and large payloads were not established.
3. Some independent figures are single-run or best-window results rather than robust statistical distributions.
4. Database, network, serialization, cache hit ratio, and queue behavior can dominate real systems.
5. Build time and CI cache cost are part of performance economics; runtime wins can be offset by developer iteration cost.
6. A service-level benchmark must measure p50/p95/p99, throughput, error rate, CPU, RAM, build time, deploy time, and database utilization together.

## Required wording

Use wording like:

> "In the official small read-heavy benchmark, Laravel Rust reached about 18x Laravel PHP/Octane throughput, and independent reruns also showed large gains. The exact multiplier is workload-dependent; query-builder-optimized PHP narrowed part of the gap. We need a representative benchmark before projecting capacity or cost."

Do not use wording like:

> "Laravel Rust is 18x faster, so rewrite the app."
