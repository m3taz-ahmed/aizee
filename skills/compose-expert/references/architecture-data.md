# Android Architecture & Data

Use official Android architecture guidance as the baseline: reactive single-activity where appropriate, unidirectional data flow, lifecycle-aware state collection, repository-owned data, and modular boundaries.

## Layering

Typical layers:

- **UI:** composables, ViewModels/state holders, UI state models, navigation events.
- **Domain:** use cases/entities/business rules where the added indirection is justified.
- **Data:** repositories, network/database/datastore sources, sync coordinators.

Dependency direction: UI depends on domain/abstractions; data implements domain abstractions; domain depends on nothing framework-specific. Do not create domain boilerplate for a trivial CRUD screen unless project convention requires it.

## Modules

A scalable app often separates:

- `core:data`
- `core:database`
- `core:model`
- `core:network`
- `core:ui` / designsystem
- `core:datastore`
- `core:testing`
- feature modules, optionally split API/implementation

Feature API modules can expose navigation keys/contracts without exposing implementation. Avoid circular feature dependencies.

## State flow

- Events flow upward from UI.
- State flows downward as immutable UI state.
- UI state can be a sealed hierarchy: loading, success/content, error, empty.
- Convert cold flows to hot state with `stateIn` where sharing/caching is appropriate.
- Use `collectAsStateWithLifecycle` in Compose UI.

## Persistence

- Room for relational local truth.
- DataStore for preferences/typed small state, not large relational data.
- SQLDelight when sharing schema/queries across KMP targets or when its typed SQL workflow fits.
- Files for large media/binary data; database stores metadata/references.

Migrations are mandatory production artifacts. Test upgrade paths with real exported databases or schema fixtures.

## Network and sync

- Retrofit/OkHttp/Ktorfit/Ktor client depending on project stack.
- Map network/database exceptions to typed failures before they reach UI/domain.
- WorkManager for deferrable sync/upload/download, not unstructured app-scope coroutines.
- Sync protocol must define first sync, incremental watermarks, tombstones, conflict policy, retry, and account switching.

## Testing

Local tests:

- coroutines test utilities for dispatchers/time
- Turbine for complex Flow assertions
- Truth/JUnit assertions as project convention

UI tests:

- `ComposeTestRule` with `ComponentActivity` for feature UI
- larger app-level tests can start `MainActivity`
- screenshot tests where project infrastructure exists

Test observable behavior, not implementation details.

## Build and quality commands

Adapt to project flavors. Typical examples:

```bash
./gradlew assembleDemoDebug
./gradlew spotlessApply
./gradlew demoDebugTest
./gradlew verifyRoborazziDemoDebug
```

Do not assume flavor names. Read Gradle modules/tasks first.

## Common mistakes

- Feature modules importing each other's implementation details.
- UI directly invoking Retrofit/Room.
- ViewModels exposing mutable state publicly.
- Flows collected without lifecycle awareness.
- Sync triggered manually in screens rather than a repository/worker-owned policy.
- Navigation keys private to feature implementation when other features need deep links.
