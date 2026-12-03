# Laravel Rust lord eval

Use this before returning a Laravel Rust answer or implementation. If any item fails, fix the response first.

## Version and evidence

1. Did you inspect or request the exact `laravel-rust` version instead of guessing?
2. Did you distinguish Laravel CLI version from framework crate version?
3. Did you use official Laravel Rust docs/source when Context7 results were actually Laravel PHP?
4. Did you label beta behavior and avoid implying pre-1.0 stability?

## Correct domain

5. Did you avoid applying Laravel PHP package, Eloquent, Filament, Nova, Livewire, or Composer assumptions?
6. Did you avoid loading this skill for generic Rust or Laravel PHP tasks?
7. Did you respect project-local `.agents/skills`/`AGENTS.md` for framework syntax while preserving aiZee security/testing gates?

## Engineering correctness

8. Did you use explicit eager loading rather than lazy-loading assumptions?
9. Did you keep compile-time schema claims precise rather than claiming the live database is compile-checked?
10. Did validation/input remain typed and authorization-aware?
11. Did SQL examples use bound parameters rather than string interpolation?
12. Did workflow side effects include idempotency and deterministic replay constraints?
13. Did queue/work blocking guidance respect the async runtime?

## Production honesty

14. Did performance claims include workload, methodology, and caveats instead of repeating “18x” alone?
15. Did you account for build time, target-cache behavior, deployment assets, and SSR where relevant?
16. Did you mention Trusted Hosts when host/400/deployment behavior is relevant?
17. Did you avoid calling local Reverb production-scalable?
18. Did you end with the correct adopt/trial/hold/avoid posture when asked for a recommendation?
