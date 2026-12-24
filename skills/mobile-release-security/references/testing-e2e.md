# Mobile E2E & Release Verification

Unit tests are necessary but insufficient for mobile release. Release verification must include real app lifecycle, platform UI, permissions, network failure, upgrades, and physical-device behavior.

## Test pyramid

- Unit tests: business logic, reducers, repositories, validators, sync conflict logic.
- Component/widget tests: rendering, interaction, accessibility states.
- Integration tests: navigation flows, persistence, API mocking, auth/session behavior.
- E2E tests: install/upgrade, login, critical revenue/data flows, permissions, push/deep links, offline recovery.
- Manual exploratory: accessibility, motion, interruptions, low-end device, OS-specific edge cases.

## Tool selection

- **Maestro:** YAML-driven black-box mobile E2E across iOS/Android; useful for stable critical flows.
- **Patrol:** Flutter/native integration testing when native permission dialogs/system UI matter.
- **XCUITest/Espresso:** platform-native control where deep OS integration is needed.
- **Detox/Appium:** only when project already uses them or their tradeoffs fit.

Do not add a second E2E framework without removing/consolidating an existing one.

## Flake control

- Prefer accessibility IDs/roles/stable test IDs over text when localization changes.
- Avoid sleep-based synchronization; use condition-based waiting.
- Control network/backend state through fixtures or test environments.
- Isolate accounts/data per run.
- Retry policy belongs in CI diagnostics, not as a way to hide deterministic defects.
- Keep critical-path suite small enough to run often.

## Release verification matrix

At minimum, classify what applies:

| Scenario | Why |
|---|---|
| fresh install | first-run/hydration/bootstrap |
| upgrade install | migrations, persisted state, signing compatibility |
| offline cold start | cached/local truth behavior |
| account logout/switch | cache/keychain/database cleanup |
| permission denied/limited | graceful degradation |
| low connectivity | retries, queueing, conflict state |
| interrupted sync/upload | partial-failure recovery |
| OS dark mode/text scaling | visual/accessibility |
| keyboard/system bars/gesture nav | insets and reachability |
| background/foreground interruption | state restoration |
| push/deep link cold/warm start | routing correctness |
| release minified/obfuscated artifact | R8/tree-shaking/reflection/native behavior |

## Evidence

Capture what changed and what was verified:

- device/OS/build flavor
- artifact type/commit/version
- exact commands or lanes
- screenshots/video for visual flows
- crash-free/session metrics after rollout where available

Do not claim device verification that did not happen.
