# Laravel Rust production gates

Use this gate list before recommending Adopt, Trial, Hold, or Avoid. The default posture for 0.1.x beta is **Trial**, not production Adopt.

## Hard gates

| Gate | Pass condition |
|---|---|
| Version stability | 1.0 released, or the team explicitly accepts pre-1.0 breaking-change risk with pinned versions and upgrade ownership. |
| Exact-version docs | `Cargo.lock` version is known and docs/skills match that version. |
| Representative benchmark | Own read/write/auth/session workload measured; no reliance on vendor benchmark alone. |
| Build economics | Cold/incremental build time and CI cache cost measured and accepted. |
| Test confidence | Feature, workflow, queue, auth, authorization, validation, and failure-path tests exist and pass. |
| Security review | TrustHosts, session/cookie/CSRF, secret serialization, SQL boundaries, validation, authorization, rate limiting, logging/redaction reviewed. |
| Deployment design | Binary + assets + SSR decision + migrations + rollback + health checks documented. |
| Operations | Graceful shutdown, log/trace export, queue worker supervision, backup/restore, incident ownership documented. |
| Realtime decision | Managed Reverb accepted, or self-hosted scaling design proven. Local Reverb alone is not production evidence. |
| Ecosystem fit | Required capabilities do not depend on missing Composer/Filament/Nova/Cashier/Livewire packages. |
| Team readiness | At least one owner can debug Rust compile errors, async runtime behavior, and release/deploy artifacts. |

## Decision rules

- **Adopt**: all hard gates pass and the service is new or cleanly isolated.
- **Trial**: most gates pass; use internal tools, prototypes, or one non-critical service with rollback.
- **Hold**: benefits look real but stability, realtime, ecosystem, build-cost, or team readiness is unresolved.
- **Avoid**: migration is driven only by headline benchmarks, or the system depends on missing packages/DB support/operational skills.

## Current 0.1.x default verdict

For most existing production Laravel PHP systems: **Hold**.

For new experimental services, internal tools, agent-generated prototypes, and benchmark-driven isolated endpoints: **Trial**.

For mission-critical systems requiring mature ecosystem, SQL Server, self-hosted horizontally scaled realtime, or low build overhead: **Avoid for now**.
