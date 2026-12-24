# SwiftUI State & Architecture

SwiftUI does not require one mandatory architecture. Choose the model already used by the project; if greenfield, choose the simplest model that makes ownership and testing explicit.

## Modern SwiftUI service architecture

A modern app can use `@Observable` services injected through the environment rather than a view-model-per-screen.

Typical shape:

```swift
@Observable
final class AppModel {
    var session: Session?
    let syncService: SyncService

    init(syncService: SyncService) {
        self.syncService = syncService
    }
}

struct RootView: View {
    @Environment(AppModel.self) private var appModel
}
```

Rules:

- Views read only the state they need; large observable objects can invalidate broad subtrees.
- Inject services at clear composition roots, not ad hoc deep in the tree.
- Do not nest independently owned `@Observable` objects inside each other in ways that make lifetime/invalidation hard to reason about.
- Separate business logic into testable services or reducers; keep views as projection + events.
- App registry/bootstrap patterns can centralize dependencies, router, and environment injection. Keep them explicit and small.

## TCA / The Composable Architecture

Use when the project already uses TCA or when exhaustive effect testing and strict unidirectional flow are product requirements.

Key practices:

- Prefer modern reducer macros/observable state where the project's TCA version supports them.
- Keep state mutations in reducers. Views send actions and observe state.
- Effects must be controlled in tests: use controlled clocks/schedulers and assert completion/cancellation. Uncontrolled effects are incomplete tests.
- Scope child stores only from stored properties, not computed values that recreate identity.
- Share logic through reducer methods/composition rather than abusing actions as remote procedure calls.
- CPU-heavy work belongs in effects with cooperative cancellation/yielding, not reducer body blocking.
- Throttle high-frequency actions where they cause excessive reducer work.
- Shared persistence (`@Shared` or equivalent) must choose a deliberate strategy: app storage, file storage, or custom backend. Do not scatter ad-hoc persistence.
- Dependency closures should respect sendability/concurrency constraints.

## State selection guide

| Need | Tool |
|---|---|
| View-local ephemeral UI | `@State` |
| Child edits parent state | `@Binding` |
| Observable model in modern SwiftUI | `@Observable` + `@State`/`@Bindable`/environment |
| Legacy observable object | `ObservableObject` + `@StateObject`/`@ObservedObject` |
| App/service singleton behavior | Explicit dependency injected at composition root |
| Strict unidirectional testable feature | TCA reducer/store |
| Persistent user preference | `@AppStorage` only for small non-sensitive values |
| Shared cross-feature truth | Explicit service/store, not hidden singletons |

## Common architecture mistakes

- A global observable object containing unrelated mutable state, causing whole-app invalidation.
- View models recreated inside view bodies.
- Singleton services secretly read from views, making previews/tests impossible.
- Router objects both owning navigation state and performing networking/business logic.
- Massive environment surface where every view can mutate everything.
- Migrating architecture mid-feature without user approval.
