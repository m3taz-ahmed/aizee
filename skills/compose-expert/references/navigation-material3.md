# Compose Navigation, Lists & Material 3

## Lazy layouts

`LazyColumn`, `LazyRow`, grids, and pagers compose visible content on demand. Do not use `Column`/`Row` plus vertical scroll for large dynamic collections.

Provide keys and content types:

```kotlin
LazyColumn {
    items(
        items = users,
        key = { it.id },
        contentType = { "user" },
    ) { user ->
        UserRow(user)
    }
}
```

For heterogeneous content, use stable type names. Without content types, different row shapes compete for reuse and lose state/performance benefits.

Use `rememberLazyListState` for scroll position, programmatic scroll, and visibility-derived UI. Do not read fast-changing scroll offsets in composition when only a boolean/threshold matters; derive it.

## Nested scrolling

Avoid unconstrained vertically scrollable content inside vertical scrolling parents. If nesting is essential, constrain heights and define nested-scroll behavior explicitly. Horizontal `LazyRow` inside a vertical list is common and acceptable.

## Navigation 2 vs Navigation 3

Navigation 2 is not deprecated. Do not migrate merely because Navigation 3 exists.

Choose Navigation 3 when:

- Compose Multiplatform/shared navigation is a goal and the project's supported targets/dependencies make it viable.
- You want to own the back stack as ordinary Compose state.
- You are greenfield or prepared to redesign graph scoping/deep links/tab behavior.

Stay on Navigation 2 when:

- Android-only app has a complex working graph.
- Graph-scoped ViewModels and declarative per-destination deep links are load-bearing.
- Migration cost exceeds demonstrated benefit.

Hybrid coexistence is possible at Activity/feature boundaries, but do not interleave two ownership systems inside one screen graph casually.

## Navigation 3 conceptual shifts

| Navigation 2 | Navigation 3 |
|---|---|
| `NavController` owns back stack | You own a `SnapshotStateList<NavKey>` |
| `NavHost` | `NavDisplay` |
| `navigate(key)` | `backStack.add(key)` |
| `popBackStack()` | `backStack.removeLastOrNull()` |
| graph-scoped ViewModels | entry-scoped stores/decorators or lifted state |
| declarative destination deep links | centralized matchers feeding initial/current back stack |

Because the back stack is state, auth-gated navigation becomes derivation rather than blocking: when logged out, replace the root with login; when a gated deep link arrives, construct the correct stack.

For results, prefer hoisted state/shared state over captured callbacks when process-death survival matters.

## Predictive back

Predictive back previews the destination being returned to. Back behavior must therefore be coherent before release of the gesture. Test nested stacks, modals, panes, auth redirects, and root swaps.

## Adaptive layouts

Use adaptive/list-detail scaffolds rather than hand-rolled pane logic where the library supports the need. A phone may pop pane-by-pane while a tablet keeps panes visible. Do not lock orientation or force phone layout at large widths without explicit product justification.

## Material 3 motion and hierarchy

- Use one motion scheme consistently.
- Use Material target sizes, ripples, elevation, and state layers.
- Use top app bars and scroll behaviors rather than fake headers.
- Use `NavigationBar`/`NavigationRail`/adaptive navigation according to width class.
- Use sheets/dialogs/snackbars semantically; do not use dialogs for all mobile flows.

## Verification checklist

- [ ] Dynamic lists use stable keys.
- [ ] Heterogeneous rows use content types.
- [ ] Deep links land on coherent synthetic back stacks.
- [ ] Process death/restoration behavior is tested.
- [ ] Predictive back is tested on supported Android versions.
- [ ] Wide-width and foldable behavior is intentional.
- [ ] Navigation state survives/reset behavior is explicit during auth changes.
