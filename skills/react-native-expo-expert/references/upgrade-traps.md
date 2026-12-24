# Expo Upgrade & Platform Traps

Upgrade guidance changes quickly. This file captures durable traps plus examples seen in the 2026 corpus. Always inspect the installed SDK and current Expo upgrade docs before acting.

## Upgrade workflow

1. Read `package.json`, lockfile, Expo SDK, RN/React versions, New Architecture status, plugins, custom native code, and whether native projects are tracked.
2. Prefer SDK-aware tooling such as `@expo/agent-cli`/official upgrade commands over manually editing versions.
3. Upgrade one compatibility unit at a time. Expo SDK, React Native, React, Reanimated, gesture-handler, screens/safe-area, and navigation often move together.
4. Run typecheck, tests, export/bundle, and release builds on both platforms.
5. Review deprecated package replacements before deleting code.

## Known version-sensitive caution

- Some SDK/toolchain combinations can carry runtime regressions. Do not assume the newest SDK is always the correct target. Read current release notes and known issues before upgrading.
- New Architecture is default in modern Expo lines, but custom native modules and third-party libraries may still need verification.
- Do not pin or downgrade blindly to silence type errors.

## Deprecated/replacement examples from the corpus

Verify current docs before applying; these are examples of the kind of replacement audit to perform:

| Older/deprecated pattern | Modern direction to evaluate |
|---|---|
| `expo-av` split usage | `expo-audio` / `expo-video` according to use case |
| AsyncStorage for simple local state | SDK-local storage or platform-appropriate KV; secure-store for secrets |
| linear gradient package usage | newer background/gradient capabilities where supported |
| vector-icons-only iconography | `expo-symbols`/platform symbols where appropriate |
| direct React Navigation imports | `expo-router/react-navigation` re-exports where Expo covers them |

Do not perform a replacement merely because it appears in a table; inspect actual usage and SDK support.

## Hermes and JS-engine traps

- Some modern JavaScript APIs are incomplete or behave differently under Hermes. Verify `Intl` APIs, regex behavior, Unicode handling, and number formatting before relying on them.
- Polyfills can change performance/bundle size and may still not match native behavior.
- Debug JS and release Hermes bytecode behavior are not interchangeable.

## Library-specific traps

- Reanimated major versions change spring configuration and bridge APIs. Copy only examples matching the installed version.
- Gesture handler major versions change setup/hook APIs.
- MMKV is synchronous and memory-mapped; use it for small/fast non-sensitive KV, not large binary data or secrets. In current versions API shape may be `createMMKV()` and removal may be `.remove()` rather than older `.delete()` examples.
- Expo haptics/vibration can be simulated or limited differently across platforms; test real devices.
- NativeWind/Unistyles/Tamagui have very different compile/runtime models. Do not mix them without a deliberate design-system decision.

## New Architecture verification

For each native dependency:

- Does it support the New Architecture version in use?
- Does it require a dev client rather than Expo Go?
- Does it require prebuild/config-plugin regeneration?
- Are there platform-specific manual steps?
- Are autolinking and codegen clean in a fresh clone/CI build?

## Post-upgrade verification matrix

- clean install from lockfile
- TypeScript
- lint/tests
- bundling/export
- dev client boot
- release build boot
- navigation/deep links
- gestures/animation
- keyboard/forms
- push notifications/background tasks if used
- OTA runtime compatibility classification
