# SQL & Migration Discipline

Mobile databases live on user devices. You cannot assume a clean schema reset. Migrations are release-critical production code.

## General rules

- The schema in code is the latest schema; migrations describe how older installed versions reach it.
- Every schema change gets a version bump and migration path.
- Migration tests use real old schema/data, not only a fresh database.
- Define behavior on migration failure: preserve data, surface recovery, or controlled reset. Silent data loss is not acceptable.
- Do not mutate shipped migration files after users may have run them. Add corrective migrations instead.

## SQLDelight

Common conventions:

- `.sq` files describe the current/latest schema and queries.
- numbered `.sqm` files represent migrations.
- schema snapshot/verification tasks compare generated schema against expected output.
- code-based post-migration steps may be needed for data transformations.

Practices:

- Keep migrations deterministic and idempotent where possible.
- Verify migration SQL in CI.
- Test upgrade chains across multiple versions, not just previous-to-latest.
- In KMP, isolate driver `expect/actual` construction from schema/migration logic.
- Do not expose SQLDelight-generated implementation types throughout UI/domain unless the project intentionally treats them as shared models.

## Room

- Export schemas or otherwise version them in source control where project tooling supports it.
- Use explicit migrations; avoid destructive fallback in production unless data is truly disposable cache.
- Test migrations with SQLite fixture copies.
- Use entities/DAO types inside data layer; map to domain models at boundaries.

## Drift (Flutter)

- Define schema version explicitly.
- Implement `onUpgrade` migrations with exact version transitions.
- Test migrations with real old database files or generated fixtures.
- Use streams/reactive queries deliberately; local truth can drive UI without manual cache duplication.

## SwiftData/CoreData

- Model versions and lightweight/heavyweight migration behavior must be explicit.
- Do not assume lightweight inference handles semantic transformations.
- Test migration on-device with old store copies.
- CloudKit-backed stores have additional constraints; not every CoreData feature is compatible with sync.

## Server/local schema mismatch

If server schema changes:

- additive changes are usually safer than destructive renames
- sync payloads need versioning or compatibility windows
- older app versions may still be installed
- forced-upgrade policy should be explicit, not accidental

## Data quality and indexing

- Index columns used in hot queries, but measure write amplification.
- Avoid unbounded rows in hot tables; archive/partition where needed.
- Use transactions for multi-row consistency.
- Enforce invariants close to the database where possible, not only in UI.

## Migration review checklist

- [ ] Version bump and migration file exist.
- [ ] Migration is tested with real old data.
- [ ] Failure/recovery behavior is defined.
- [ ] Sync watermarks/pending operations are handled.
- [ ] Release upgrade path tested on device.
- [ ] No destructive reset hidden as a convenience fallback.
