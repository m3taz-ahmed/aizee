# KMP Project Setup

## Start from current tooling

Do not copy archived templates. Some older Compose Multiplatform mobile templates are explicitly archived and point users to the current Kotlin Multiplatform wizard/docs. Treat blog posts and old samples as historical unless their plugin versions match the current project.

Inspect before changing anything:

- `gradle/libs.versions.toml`
- Kotlin Multiplatform plugin version
- Android library/application plugin type
- iOS targets and framework configuration
- Xcode integration method
- exported dependencies
- source-set layout and custom hierarchy
- existing Swift interop helpers (SKIE, KMP-NativeCoroutines, custom wrappers)

## Typical layout

```text
shared/
  build.gradle.kts
  src/
    commonMain/kotlin
    commonTest/kotlin
    androidMain/kotlin
    iosMain/kotlin
androidApp/
iosApp/
```

Target declarations determine which source sets exist. iOS often includes simulator and device targets such as `iosX64`, `iosArm64`, and `iosSimulatorArm64`; exact needs depend on host architecture and distribution.

## Framework export

For iOS, the shared module compiles into a framework consumed by Xcode. If Swift callers touch types from dependencies (for example lifecycle ViewModel types), those dependencies may need explicit export in the framework declaration.

Conceptual pattern:

```kotlin
listOf(iosX64(), iosArm64(), iosSimulatorArm64()).forEach {
    it.binaries.framework {
        export(libs.androidx.lifecycle.viewmodel)
        baseName = "shared"
    }
}
```

Missing export symptoms often appear as Swift/Xcode type-resolution or linkage failures even though Gradle Kotlin compilation succeeds.

## Source-set discipline

- `commonMain`: platform-neutral API, business logic, shared models, repositories, interfaces.
- `androidMain`: Android implementations, Android Context/files/OkHttp/platform APIs.
- `iosMain`: Darwin/Apple platform implementations, file locations, platform parsers, Darwin engine.
- intermediate source sets: only when hierarchy sharing is real and intentional.

The Kotlin Gradle Plugin creates default hierarchical source sets. Do not fight the hierarchy with manual duplication unless you understand the dependency graph.

## Compiler flags and experimental features

Some samples enable `-Xexpect-actual-classes` or ObjC-name experimental annotations because their library versions require them. Do not copy compiler flags without checking whether the current Kotlin version still needs them.

## Build verification

Minimum verification:

- clean Gradle build for shared + Android
- iOS framework build
- Xcode build from clean checkout
- common tests
- platform tests for actual implementations
- migration/schema validation where Room/SQLDelight is used

A green Android build is only half the release surface.
