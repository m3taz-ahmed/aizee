# Compose Performance

Every frame has composition, layout, and drawing phases. The phase in which state is read determines what gets invalidated.

## Phase model

- **Composition:** executes composable functions. State reads here can invalidate composition.
- **Layout:** measures and positions. State reads in layout lambdas invalidate layout without necessarily recomposing.
- **Drawing:** emits draw operations. State reads in draw lambdas invalidate only drawing.

Use this to defer fast-changing reads:

```kotlin
// Recomposes on every offset change
val x = offsetX.value
Box(Modifier.offset(x.dp, 0.dp))

// Reads in layout phase
Box(
    Modifier.offset {
        IntOffset(offsetX.value.toInt(), 0)
    }
)
```

## Compiler reports and stability

Enable Compose compiler reports/metrics in the module/build configuration where supported. Inspect generated reports for:

- restartable/skippable composables
- stable/unstable classes
- unstable parameters that prevent skipping

A composable missing `skippable` is evidence, not an automatic mandate to annotate everything. Fix unstable ownership or parameter types first.

`@Immutable` means the object does not change after construction. `@Stable` is weaker and requires correct equality/observable mutation semantics. Do not annotate types that violate the contract.

## Strong skipping

Modern Kotlin/Compose setups enable strong skipping by default. Practical consequences:

- restartable composables with unstable parameters can sometimes skip by instance equality
- lambdas created in composition are remembered automatically
- new unstable instances still cannot skip by equality if recreated every time
- skipping has comparison/bookkeeping cost; avoiding invalidation is better than forcing skip behavior

Cache non-trivial instances when identity matters:

```kotlin
val config = remember { Config(...) }
Child(config = config)
```

Do not configure obsolete compiler extension properties in modern projects; match the Compose compiler Gradle plugin to the Kotlin version.

## Lazy lists

- Always provide stable keys for mutable/reorderable data.
- Provide `contentType` for heterogeneous rows.
- Avoid allocations and expensive calculations in item content.
- Prefer `items(users, key = { it.id }, contentType = { ... })`.

Index keys are incorrect when insertion/removal/reordering changes positions. State can migrate to the wrong row.

## Allocations and remembered work

Use `remember(keys)` for non-trivial calculations:

```kotlin
val metadata = remember(id) { computeMetadata(id) }
```

Do not wrap cheap work reflexively. Overuse adds memory and complexity.

## Rendering and jank

- Avoid heavy synchronous work in composition.
- Move CPU-heavy parsing/transforms to background coroutines/dispatchers.
- Use immutable snapshots/inputs for lists rather than mutating shared collections.
- Batch high-frequency state updates.
- Use Baseline Profiles and Macrobenchmark for startup/jank-critical apps.
- Profile release/R8 builds, not only debug builds.

## Baseline Profiles and R8

Baseline Profiles can precompile hot paths and reduce startup/jank. Generate them with realistic user journeys using Macrobenchmark. Keep symbols/profile generation part of release maintenance.

Ensure release builds use minification/resource shrinking as intended and test the exact artifact shipped. Compose/library keep rules usually exist, but app-specific serialization/reflection still needs verification.

## Performance review checklist

- [ ] Fast-changing reads occur in layout/draw where appropriate.
- [ ] No avoidable broad invalidation from top-level state reads.
- [ ] Stable keys/content types in lazy lists.
- [ ] Compiler evidence used before stability changes.
- [ ] Expensive calculations keyed or moved off UI path.
- [ ] Release artifact profiled; debug numbers not treated as production.
