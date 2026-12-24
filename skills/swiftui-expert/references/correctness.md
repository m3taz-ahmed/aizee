# SwiftUI Correctness Checklist

Violations here are usually real bugs even when the UI appears to work in a quick preview.

## State and ownership

- `@State` properties are `private`.
- `@Binding` exists only when a child mutates parent-owned state.
- Do not copy changing parent inputs into `@State` unless intentionally seeding local editable state. If it is a seed, document one-time semantics.
- `@StateObject` means this view owns the object's lifetime. `@ObservedObject` means ownership is elsewhere.
- iOS 17+: use `@Observable` for observable reference models. Use `@State` for view-owned objects and `@Bindable` when an injected object must expose bindings.
- `@FocusState` is private.
- Custom `@Environment`/`@FocusedValue` keys must not store arbitrary closures.
- Custom `@Entry` defaults must be stable. Do not use expressions like `Model()`, `Date()`, or `UUID()` as shared defaults.

## Identity and diffing

- `ForEach` identity must outlive the row and be independent of mutable display content.
- Never use `.indices` or offset identity for dynamic collections.
- A constant number of views per `ForEach` element keeps diffing predictable.
- `List` rows should be unary row content; use one row type per item.
- Stable identity is also required for `Hero`-like transitions, matched geometry, chart series, and selection models.

## Animation and interaction

- `.animation(_:value:)` includes the `value` parameter. Unscoped `.animation` can animate unrelated changes.
- Use `Button` for tappable elements. Bare gestures skip button behavior, accessibility, highlight semantics, and hit-testing conventions.
- Avoid redundant `@FocusState` writes inside tap handlers on `.focusable()` views.
- Do not trigger state mutations during view body evaluation.

## Layout and environment

- Do not double-apply safe-area insets from `GeometryProxy.safeAreaInsets` when SwiftUI already lays out in the safe area.
- Read display scale from `@Environment(\.displayScale)` when rasterizing or sizing images.
- Read layout inputs nearest the SwiftUI view that consumes them; do not substitute process-global screen state.
- Give navigation screens meaningful titles even if visually hidden. Use modern toolbar/title-hiding APIs rather than clearing the title.
- Use `#available` gates with real fallbacks. A fallback that drops core functionality is not acceptable unless explicitly designed.

## Effects and lifetime

- Use `.task` for view-scoped async work when cancellation should track view lifetime.
- Do not spawn unstructured `Task` objects in view bodies.
- Effects must not capture mutable state in a way that silently uses stale values.
- Cancel polling/location/media/work when the owning screen or object disappears unless intentionally app-scoped.

## Preview and test hygiene

- Previews use self-contained mock data and never production credentials/network services.
- `import Charts` is present in files using chart types.
- Test behavior users can observe; do not assert implementation details or mock the exact function being tested.
