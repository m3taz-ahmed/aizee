# KMP Sharing Architecture

KMP is flexible precisely because there is no single correct sharing boundary. Decide deliberately.

## Boundary options

### 1. Shared data/domain only

Share:

- models/entities
- API clients
- repositories
- persistence
- serialization
- business rules

Keep native:

- SwiftUI/Compose UI
- navigation
- platform permissions/device integration
- lifecycle-specific presentation logic

This is the lowest-risk adoption path.

### 2. Shared application state

Share state machines, reducers, or ViewModels. Examples include a Redux-style `Store` exposing `StateFlow`, or shared lifecycle ViewModels.

Native UI subscribes and renders. This can reduce duplicated presentation logic but increases interop complexity:

- Swift must observe Kotlin flows correctly.
- Android lifecycle semantics do not automatically exist on iOS.
- effects/one-shot events need explicit consumption semantics.

### 3. Shared UI with Compose Multiplatform

Choose when consistent UI, team skill, and platform coverage justify it. Do not assume it is automatically cheaper. Platform-specific accessibility, navigation, text input, and native integration still require careful work.

## expect/actual design

Use `expect/actual` for narrow platform capabilities:

```kotlin
expect class Factory {
    fun createRoomDatabase(): AppDatabase
    fun createCartDataStore(): CartDataStore
}
```

Good uses:

- file/database path creation
- platform parsers or cryptographic providers
- network engine configuration
- secure storage adapters
- device capability probes

Poor uses:

- huge parallel implementations with duplicated business logic
- leaking platform types into common signatures
- expectations for behavior that can be implemented in common code

If implementations diverge heavily, consider whether the abstraction belongs behind an injected interface instead.

## Dependency direction

Common code depends on abstractions. Platform code supplies implementations. UI consumes shared state/data but does not own sync/network/database details.

## Shared state cautions

A shared store can expose:

- immutable state as `StateFlow`
- actions/events as explicit methods or sealed events
- one-shot effects as a separate consumable stream/channel

Do not expose mutable state directly. Do not let SwiftUI views dispatch arbitrary unstructured mutations.

For Redux-like systems, effects must not be re-delivered blindly after recomposition/re-subscription. Define consumption identity.

## Platform feature parity matrix

Before sharing a feature, write down:

| Capability | Android implementation | iOS implementation | Shared? |
|---|---|---|---|
| network engine | | | |
| database path | | | |
| secure storage | | | |
| permissions | | | |
| file access | | | |
| notifications/background | | | |

This prevents discovering platform divergence after common APIs are already shaped incorrectly.
