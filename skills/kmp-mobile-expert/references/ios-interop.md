# KMP iOS/Swift Interop

Kotlin-to-Swift interop is the most common KMP failure surface. Treat it as an API design problem, not a generated-binding afterthought.

## Flow observation

Kotlin `StateFlow`/`Flow` is not natively a SwiftUI observable object. Options include:

- SKIE flow/SwiftUI observing support
- KMP-NativeCoroutines-style wrappers
- custom callback/flow wrappers
- an `ObservableObject` wrapper that bridges state into `@Published` or modern SwiftUI observation

Rules:

- exactly one active collection per intended owner unless multicasting is deliberate
- cancellation tied to view/model lifetime
- no duplicate emissions caused by recomposition or repeated wrapper creation
- initial/loading state semantics explicit

A simple wrapper may expose a mutable value to SwiftUI; production implementations must also solve collection/cancellation, not only type wrapping.

## Shared ViewModels on iOS

Android `ViewModel` can be shared only when the iOS side supplies a compatible store/owner concept. Samples often use an `IOSViewModelStoreOwner` that:

- owns a `ViewModelStore`
- is itself observable/wrapped correctly for SwiftUI
- clears the store when the owner lifecycle ends

Do not assume Android lifecycle scopes exist magically. Define when the store is created, retained, and cleared in navigation/auth/account-switch flows.

## Exported API design

Swift sees Kotlin through Objective-C-style interop. Design APIs accordingly:

- prefer simple suspend/flow/types with clear names
- avoid exposing deeply nested generic Kotlin types when simpler facades work
- consider ObjC-name annotations where supported/needed
- export dependencies whose types appear in public signatures
- hide internal coroutines/flow machinery behind façade APIs if direct interop is awkward

## Memory and threading

- Kotlin/Native memory management and object graphs must avoid accidental retain cycles through callbacks.
- Do not capture view/controller objects in long-lived common singletons.
- Freeze/concurrency assumptions depend on modern Kotlin/Native memory model and library versions; verify against the project's Kotlin version rather than copying old KMM warnings.
- Coroutine dispatchers on iOS differ from Android; use the correct IO/default dispatcher support and do not block main threads.

## Platform APIs in iosMain

`iosMain` may use Apple platform APIs through Kotlin/Native interop, for example file manager/document-directory lookup. Keep those APIs inside factories/adapters. Common code should receive paths/ abstractions, not Foundation types.

## Verification matrix

- cold start observation renders initial state correctly
- state updates arrive once, in order
- navigating away cancels collection
- returning does not duplicate emissions
- process death/background behavior acceptable
- account switch clears/replaces ViewModel/store state
- Xcode release archive builds, not only debug run
- Swift-facing names are understandable and stable
