# Compose State Correctness

State in Compose is observable data that triggers recomposition when read in composition and later changed. Most Compose bugs are ownership, lifetime, or snapshot-read bugs.

## State holders

Use type-specific primitive state holders where available:

```kotlin
val count = mutableIntStateOf(0)
val progress = mutableFloatStateOf(0.5f)
val name = mutableStateOf("Alice")
```

`mutableStateOf<Int>()` boxes on reads/writes; prefer primitive specializations for hot paths.

## remember vs rememberSaveable

- `remember` survives recomposition only while the composition identity remains.
- It is lost on process death, many configuration changes, and back navigation depending on composition scope.
- `rememberSaveable` survives configuration changes/process death for Bundle-compatible values or custom savers.

Use `rememberSaveable` for user input/navigation-critical UI state. Provide a `Saver` or parcelable representation for custom types.

## Hoisting and stateless composables

Prefer stateless reusable composables:

```kotlin
@Composable
fun Counter(count: Int, onCountChange: (Int) -> Unit) {
    Button(onClick = { onCountChange(count + 1) }) { Text(count.toString()) }
}

@Composable
fun StatefulCounter() {
    var count by remember { mutableIntStateOf(0) }
    Counter(count = count, onCountChange = { count = it })
}
```

Hoist state only as high as sharing requires. Do not hoist everything into the screen ViewModel.

## derivedStateOf, computedStateOf, remember

- Use `remember(keys)` to cache expensive calculations keyed by inputs.
- Use `derivedStateOf` when reading fast-changing State and consumers only need to recompose when the derived result changes.
- Do not wrap cheap string concatenation/simple predicates in `derivedStateOf`.
- In newer runtime versions, `computedStateOf` can be cheaper for tiny predicates dominated by read-after-write invalidation; gate on actual dependency version.

Example:

```kotlin
val showScrollToTop by remember {
    derivedStateOf { listState.firstVisibleItemIndex > 0 }
}
```

## snapshotFlow and effects

Use `snapshotFlow` to observe Compose state from coroutines:

```kotlin
LaunchedEffect(Unit) {
    snapshotFlow { query }
        .debounce(500)
        .distinctUntilChanged()
        .collect { viewModel.search(it) }
}
```

A direct read inside `LaunchedEffect(Unit)` is captured once and does not retrigger:

```kotlin
// wrong when query changes must restart work
LaunchedEffect(Unit) { viewModel.search(query) }

// correct when query is the key
LaunchedEffect(query) { viewModel.search(query) }
```

State reads are tracked by the phase/lambda that runs them. Event callbacks do not create persistent snapshot dependencies.

## Snapshot collections

`mutableStateListOf`/`mutableStateMapOf` notify on structural changes only.

```kotlin
items[0] = items[0].copy(name = "Updated") // structural replacement
```

In-place mutation of a mutable object property is invisible unless that object itself uses observable state.

## ViewModel state

Use `StateFlow` as the default cross-lifecycle screen-state primitive:

```kotlin
private val _uiState = MutableStateFlow<UiState>(UiState.Loading)
val uiState: StateFlow<UiState> = _uiState.asStateFlow()

_state.update { current -> current.copy(loading = false) }
```

Never perform unsynchronized `_state.value++` or read-modify-write on shared state.

Collect in UI with `collectAsStateWithLifecycle()` so collection follows lifecycle start/stop.

## Common anti-patterns

- Local `var count = 0` in a composable and expecting it to survive recomposition.
- Reading scroll offset directly in composition and recomposing every frame.
- Holding business/server state in `remember` and losing it on process death.
- Using index keys in dynamic lazy lists.
- Assuming `rememberSaveable` handles arbitrary classes automatically.
- Adding stability annotations before measuring.
