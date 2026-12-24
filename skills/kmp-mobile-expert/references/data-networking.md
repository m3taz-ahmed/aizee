# KMP Data & Networking

## Networking

Ktor client is a common KMP choice, but engines are platform-specific:

- Android commonly uses OkHttp engine.
- iOS commonly uses Darwin engine.
- Common configuration covers serialization, timeouts, logging, auth interceptors/plugins where appropriate.

Rules:

- keep engine dependencies in platform source sets
- map errors to typed shared failures
- cancellation must propagate through coroutines
- do not leak Ktor response types into domain/UI
- certificate pinning/security configuration is platform-sensitive and must be deliberate

## Serialization

`kotlinx.serialization` is the normal common-layer default. Define explicit serializers and stable DTO/model mapping. Do not serialize arbitrary platform types.

XML or platform-specific formats may require platform parsers behind common interfaces. This is a good use of `expect/actual`.

## Room KMP

Room can be used in KMP where supported, but construction differs by platform:

- Android needs a real database path/context.
- iOS needs a platform-correct file location.
- SQLite driver/query dispatcher are explicit.
- generated constructors/expect objects depend on compiler support; do not hand-edit generated assumptions.

Schema export and migration rules still apply. Export schema files and test migrations on both platforms where behavior can differ.

## DataStore KMP

DataStore can store typed small state using serializers and platform-produced file paths. It is not a replacement for relational data or secrets.

The platform factory should produce the file path; common code owns serialization/update logic. Ensure atomicity/update semantics and account-switch wipe behavior.

## SQLDelight

SQLDelight is often a strong fit when SQL schema/queries should be shared explicitly. Use:

- `.sq` latest schema
- versioned `.sqm` migrations
- migration verification/schema snapshot tasks
- platform driver factories behind expect/actual or injection

Do not expose generated database/driver details across UI boundaries.

## Offline-first sync

A shared repository is a good place for sync logic, but platform differences remain:

- background execution: WorkManager on Android vs iOS background tasks
- secure storage: Keystore vs Keychain
- file protection/backup behavior
- network reachability signals
- app lifecycle/process death

Define the sync protocol in shared terms, then inject platform capabilities. See `mobile-data-offline` before implementation.

## Testing

- common tests for repository/business logic with fake sources
- platform tests for file locations, drivers, engine configuration
- migration tests for both platforms where schema behavior differs
- integration tests proving Android and iOS read compatible persisted data if data can migrate across platforms/backup channels
