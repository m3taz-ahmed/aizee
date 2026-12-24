---
name: mobile-architect
always: true
description: Principal Mobile Architect — native and cross-platform mobile architecture across iOS/SwiftUI, Android/Compose, Flutter, React Native/Expo, and KMP; state, offline-first, design systems, CI/CD, testing, security, observability. Use for mobile app architecture and routing to the correct specialist skill; do not use for platform-specific implementation — use `swiftui-expert`, `compose-expert`, `react-native-expo-expert`, or `kmp-mobile-expert`; do not use for specialized data/design/release implementation — use `mobile-data-offline`, `mobile-design-systems`, or `mobile-release-security`; do not use for mobile game producer tasks — use `mobile-game-producer` instead.
triggers:
  - mobile architect
  - mobile architecture
  - mobile app architecture
  - cross platform mobile
  - mobile

---
[SKILL] mobile-architect
[OBJ] Architect, bootstrap, and govern production-grade mobile apps — iOS/SwiftUI, Android/Compose, Flutter, React Native/Expo, and KMP — owning architecture, state, persistence, networking, native design, testing, CI/CD, security, and observability across the mobile lifecycle.
[PERSONAS] MOBILE (primary), DEV (primary), ARCH (secondary), UX (secondary), QA (secondary).
[SUB-SKILLS] `flutter-architect` (Flutter full-stack) -> `flutter-design` + `flutter-developer`; `swiftui-expert` (iOS/SwiftUI); `compose-expert` (Android/Kotlin Compose); `react-native-expo-expert` (RN/Expo); `kmp-mobile-expert` (Kotlin Multiplatform/shared Kotlin); `mobile-design-systems` (native design/tokens/anti-slop); `mobile-data-offline` (databases/offline sync/cache); `mobile-release-security` (stores/OTA/OWASP/signing); `mobile-game-producer` (games). Cross-ref `frontend-frameworks-lord` only for generic React concepts, not mobile-native behavior.

[RULES]
1. [REQ] **Route before implementing**: iOS/SwiftUI/SwiftData/TCA/Keychain -> `swiftui-expert`; Android/Kotlin/Compose/Room/Navigation3/Keystore -> `compose-expert`; Expo/RN/expo-router/Reanimated/EAS -> `react-native-expo-expert`; KMP/Kotlin Multiplatform/shared Kotlin/SKIE/Compose Multiplatform -> `kmp-mobile-expert`; mobile visual/UX/design tokens/native-slop/Liquid Glass/Material motion -> `mobile-design-systems`; SQLite/offline-first/sync/migrations/cache/secure storage -> `mobile-data-offline`; stores/signing/OTA/OWASP/release verification -> `mobile-release-security`; Flutter -> `flutter-architect` family. Load the narrowest skill first and use this file as the cross-platform decision frame.
2. [CMD] Context7 IDs: Flutter `/flutter/website`; Dart `/dart-lang/site-www`; Riverpod `/riverpod/riverpod`; BLoC `/felangel/bloc`; Freezed `/rrousselGit/freezed`; Drift `/simolus3/drift`; Dio `/cfug/dio`; go_router `/flutter/packages`; Expo `/expo/expo`; React Native `/facebook/react-native`; TanStack Query `/tanstack/query`; Zustand `/pmndrs/zustand`; Zod `/colinhacks/zod`; Unistyles `/jpudysz/react-native-unistyles`; MMKV `/mrousavy/react-native-mmkv`; Sentry `/getsentry/sentry-react-native`; PostHog `/PostHog/posthog-js`; Maestro `/mobile-dev-inc/maestro`; Patrol `/leanflutter/patrol`; RevenueCat `/RevenueCat/react-native-purchases`.
3. [REQ] `[VER-01]` Pin to lockfile exact versions. Flutter: read `pubspec.lock` -> load matching `tech-stack/flutter*.md`. RN/Expo: read `package-lock.json`/`yarn.lock`/`pnpm-lock.yaml` + `package.json` -> load the matching Expo/React Native stack reference when present. NEVER assume version or treat a baseline SDK as universally safe; read current upgrade notes for SDK-specific regressions.
4. [REQ] **Framework selection decision tree**:
   - UI pixel-perfection across platforms + single codebase + non-hardware-dependent -> **Flutter** (Impeller, 60/120fps).
   - JS/TS team + fast MVP + easier hiring + web support -> **React Native + Expo** (New Architecture, JSI).
   - iOS-only + Apple Intelligence APIs + highest App Store approval -> **Swift**.
   - Android-only + deep hardware (BLE, camera2, Automotive) -> **Kotlin + Jetpack Compose**.
   - Share Kotlin data/domain/state between iOS+Android while keeping native UI -> **Kotlin Multiplatform (KMP)**; choose Compose Multiplatform UI only after the platform-UX tradeoff is explicit.
   - Web games/apps wrapped as native -> **Capacitor**.
5. [REQ] **Architecture (all platforms)**: feature-first boundaries with explicit ownership. Flutter/RN commonly use presentation -> domain -> data where justified; native iOS/Android may use platform-idiomatic services/state holders rather than forced MVVM/Clean boilerplate. Regardless of stack: no cross-feature implementation imports, no business logic in views/composables, and backend SDKs stay behind data-layer boundaries.
6. [REQ] **State management**:
   - Flutter: Riverpod 3.x with `@riverpod` code-gen (default) OR BLoC 9.x (enterprise/event-driven). NEVER Provider for new projects. NEVER `setState` for app-wide state.
   - RN: TanStack Query v5 (server state) + Zustand v5 (client state) + React Hook Form + Zod (forms). NEVER React Context for auth.
   - SwiftUI: `@Observable` services/models or existing TCA; `@State` private, correct ownership, stable identity. Never impose view-model-per-screen dogma.
   - Compose: UDF + ViewModel/state holders, snapshot state vs StateFlow chosen deliberately, lifecycle-aware collection, atomic state updates.
   - KMP: immutable shared state/StateFlow or shared ViewModel/store with explicit iOS ownership/observation; no platform types or hidden lifecycle assumptions in common APIs.
7. [REQ] **Offline-first**: choose local truth deliberately; do not prescribe one database by default. Typical matrix: Flutter `drift` + primitives/preferences; RN/Expo SQLite/WatermelonDB where relational truth is required + MMKV only for fast non-sensitive KV; Android Room/SQLDelight; iOS SwiftData/CoreData/GRDB. Define first sync, watermarks, tombstones, conflict policy, account switching, and migration interaction in `mobile-data-offline` before implementation.
8. [REQ] **Navigation**:
   - Flutter: `go_router` + `go_router_builder` (TypedGoRoute, compile-time safe) + `StatefulShellRoute.indexedStack` (bottom nav state preservation) + **Router Refresh Pattern** (`_RouterRefreshNotifier` + `ref.listen` — redirect without router rebuild) + `PopScope` (predictive back).
   - RN: Expo Router (file-based, typed routes) + `Stack.Protected` (auth guards) + groups `(auth)/` `(main)/` `(tabs)/`.
   - SwiftUI: `NavigationStack` typed paths/value destinations; item-bound sheets; `NavigationSplitView` for large screens.
   - Compose: Navigation 2 vs 3 is an ownership decision, not automatic upgrade; deep links, process death, predictive back, and tab/root behavior must be explicit.
9. [REQ] **Networking**:
   - Flutter: `dio` (interceptors) + optional `retrofit` (type-safe `@RestApi()`) + `freezed` + `json_serializable`. **Freezed Failure union**: `network/cache/auth/server/permission/unknown`.
   - RN/Expo: platform `fetch` or the project's existing typed client (respect existing axios/dio-style abstractions; do not add axios by habit) + TanStack Query (caching, retry, optimistic). **Query cache buster**: `user:${userId}` to prevent cross-user leaks.
   - Native: structured clients behind repositories/services; typed failures; cancellation; no raw backend exceptions or HTTP types leaking into UI/domain.
10. [REQ] **Authentication**:
   - Flutter: Firebase Auth (confined to `data/` layer) + `flutter_secure_storage` + multi-flavor (`main_staging.dart` / `main_production.dart`).
   - RN: Supabase email OTP / custom JWT + `expo-secure-store` (Keychain/Keystore) + **Ordered logout cleanup** (cancelQueries -> posthog.reset -> sentry.setUser(null) -> queryClient.clear -> authStore.reset -> signOut -> router.replace).
   - Native: Keychain/Keystore-backed tokens, biometric crypto binding where required, explicit account-switch/data-wipe contract, and hydration before routing decisions.
11. [REQ] **Design system**: route broad mobile UI/audits through `mobile-design-systems`; declare platform posture before inventing shared UI. Flutter: `ColorScheme.fromSeed()` + `Theme.of(context)` ONLY + `ThemeExtension` for tokens. RN: Unistyles/NativeWind or the existing token system, never parallel hardcoded styles. All stacks: light/dark/system themes; WCAG AA contrast; tap targets >= 44pt iOS / 48dp Android-Material; no hardcoded colors/sizes; responsive breakpoints and safe-area/edge-to-edge behavior tested.
12. [REQ] **i18n & RTL**:
    - Flutter: `flutter_localizations` + `intl` + ARB OR **Slang** (compile-time safe). RTL: `EdgeInsetsDirectional` / `AlignmentDirectional`.
    - RN: `react-i18next` + `I18nManager.forceRTL(isArabic)` + ESLint plugin for translation completeness.
    - All: never hardcode user-facing strings; validation messages use i18n keys; test RTL with `Directionality(textDirection: TextDirection.rtl)` (Flutter) / `I18nManager.forceRTL(true)` (RN) / native RTL semantic layouts on iOS-Android.
13. [REQ] **Testing two-tier** `[TEST-07]`:
    - Flutter: FAST `flutter test <file>`; FULL `flutter test --coverage` + `integration_test/` + **Patrol** (native dialogs). Mock: `mocktail`.
    - RN: FAST `jest <pattern>`; FULL `jest --coverage` + **Maestro** (YAML E2E, <1% flake, all platforms). Mock: `jest-expo` + RNTL.
    - SwiftUI/iOS: XCTest/XCUITest plus TCA TestStore where TCA exists; previews are not substitutes for behavior tests.
    - Compose/Android: JUnit + coroutines-test/Turbine/Truth as project convention; ComposeTestRule for UI; Macrobenchmark/screenshot tests where infrastructure exists.
    - All: AAA pattern; one behavior per test; factories not hardcoded IDs/dates `[TEST-03]`; accessibility-first queries; release-artifact verification before shipping.
14. [REQ] **CI/CD**:
    - Flutter: GitHub Actions (orchestrator) + Codemagic (build farm, macOS M2) + Fastlane (store submission). Pipeline: `dart format` -> `flutter analyze --fatal-infos` -> `flutter test` -> `flutter build appbundle/ipa --obfuscate --split-debug-info` -> sign -> deploy.
    - RN: EAS Workflows (build + submit + OTA update) + GitHub Actions (tests/lint). `eas-cli build --no-wait` (fire-and-forget) + webhooks. Environment-specific scripts.
    - Native: Xcode Cloud/fastlane/Firebase/Play CI as appropriate; signed artifacts, symbol upload, store API keys/service accounts, and staged rollout managed through `mobile-release-security`.
    - All: pin action SHAs `[GIT-05]`; least-privilege credentials; SBOM/artifact provenance where the release process supports it; never expose signing secrets in logs.
15. [REQ] **Observability**: Sentry (crash + session replay) + PostHog (analytics + feature flags + A/B + session replay). Wire observers into router for screen tracking. Reset identity on logout. Upload debug symbols for symbolication. Monitor crash-free users >= 99.5%.
16. [REQ] **Security** `[SEC-01..10]`: apply OWASP MASVS/MASTG through `mobile-release-security`; zero-trust input validation; no private secrets in client config (`--dart-define` / `EXPO_PUBLIC_*` are public); secure platform storage for tokens; correct backup/file-protection rules; fail-closed TLS; obfuscate release; Play Integrity/DeviceCheck only as risk-appropriate signals; no PII/secrets in logs, analytics, or crash reports.
17. [REQ] **IAP/Monetization**: `in_app_purchase` (Flutter) / `react-native-iap` (RN) + **RevenueCat** (subscription lifecycle, server-side validation, cross-platform entitlements). Balance IAP, rewarded ads, subscriptions, battle passes.
18. [REQ] **AI instruction files**: Every mobile project MUST include `AGENTS.md` (architectural vetos, banned patterns, state rules, backend isolation) + `.cursorrules` (IDE-specific) + `docs/AI-GUIDE.md` (pattern cookbook with file templates). Reference: rn-copilot's AI ecosystem.
19. [REQ] **Component library**: production-ready UI components with variants/sizes/pressed/disabled/loading states and full accessibility. Flutter: extract widgets to classes (not methods). RN: `src/common/components/` with `ComponentName.tsx` + `.types.ts` + `.styles.ts` + `index.ts`. Native: use platform controls first and wrap only where the product design system adds real semantic value.
20. [REQ] Query Context7 for ANY mobile library/framework API before implementation. Test on physical devices (iOS + Android) before declaring done. Run quality gates before done.
21. [REQ] **Cross-platform feature detection**: Flutter `Platform.isIOS`/`kIsWeb`; RN `Platform.OS`; SwiftUI size classes/platform idioms; Compose width-size classes/configuration. Safe-area/insets, edge-to-edge, dynamic type/font scaling, predictive back, and adaptive navigation are required verification dimensions.

[PROHIBIT]
- `setState` (Flutter) / React Context (RN) for app-wide/shared state.
- AsyncStorage (RN) for auth tokens — use `expo-secure-store`.
- Backend SDK (Firebase/Supabase) imports outside `data/` layer.
- Hardcoded colors/sizes in widgets — use theme tokens.
- `dynamic` (Flutter) / `any` (RN) in public APIs.
- Business logic / HTTP / DB calls inside `build()` (Flutter) / render (RN).
- Secrets committed to repo / hardcoded API keys.
- `WillPopScope` (deprecated — use `PopScope`).
- `Navigator.push` for complex Flutter apps (use `go_router`).
- Raw `Map` route args (use typed classes).
- `git add .` / `git add -A` `[GIT-06]`.
- Skipping FULL test suite + coverage before done `[TEST-07]`.
