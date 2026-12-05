# Shorebird — Flutter Code Push / OTA Operations

Verified against Shorebird documentation on 2026-12-05. Shorebird is an over-the-air update system for Flutter apps. It ships Dart-code patches to devices after the underlying store release is installed; it is not a replacement for store review or native release management.

## Mental model

1. **Release** — build the store artifact with Shorebird's patched Flutter engine: `shorebird release android` or `shorebird release ios`.
2. **Distribute** — upload that artifact to Google Play / App Store / TestFlight through the normal release process.
3. **Patch** — when only Dart code changed, build and publish a patch: `shorebird patch android` or `shorebird patch ios`.
4. **Roll out** — use percentage rollouts, protected tracks, monitoring, rollback, and rollforward as production controls.

Shorebird uses its own cached copy of a modified Flutter engine. Developers keep using the normal Flutter SDK for local development; Shorebird commands use the release Flutter version recorded by `shorebird init` unless overridden.

## Install and project setup

```powershell
irm https://shorebird.dev/install.ps1 | iex
shorebird login
shorebird init
```

CI/non-interactive authentication uses Shorebird CI credentials/tokens from the Shorebird console; do not commit them. Keep `shorebird.yaml` in source control because it records the app id and release Flutter version.

## Patchability gate [REQ]

A patch is valid only when the same store release remains compatible:

- **New store release required:** native Java/Kotlin/Swift/Objective-C changes; asset or `pubspec.yaml` asset changes; Flutter version changes; platform/build-system changes.
- **Patchable:** Dart-only changes that do not alter native code, assets, or the Flutter engine version.
- Shorebird checks native/asset changes before patching, but the owning engineer must still classify the diff before starting.
- If uncertain, treat the change as a store release, not a patch.

Use `--flutter-version=system|fvm|<version>` only deliberately. A patch must target the exact release it was built from.

## Core commands

```powershell
shorebird release android
shorebird release ios
shorebird preview            # inspect/verify release artifacts where supported
shorebird patch android
shorebird patch ios
```

Target an existing release explicitly when needed:

```powershell
shorebird patch android --release-version=1.2.3+45 --track=stable --rollout=10
```

## Controlled rollout operations

```powershell
shorebird patches rollout --release-version 1.2.3+45 --patch-number 3 --percentage 50
shorebird patches rollback --release-version 1.2.3+45 --patch-number 3
shorebird patches rollforward --release-version 1.2.3+45 --patch-number 4
```

Rules:

- Rollout percentages only move forward; use a new patch/rollback operation rather than assuming you can lower a rollout.
- Protected tracks require explicit promotion/approval; do not hot-patch production directly by default.
- Start production patches at a small percentage (commonly 5–10%), monitor crashes/analytics/support signals, then increase.
- Record release version, patch number, commit SHA, reason, rollout percentage, approval, and rollback decision in the release log.

## Signing and trust model

Shorebird patch signing protects patch content in addition to TLS transport. Managed signing uses Shorebird/Google Cloud KMS by default; organizations with strict regulatory or key-custody requirements should use organization-controlled private keys. Treat private keys as production secrets: OS keyring/KMS/HSM, least privilege, rotation, and audit.

## Store compliance

Google Play permits updating code executed inside an interpreter or virtual machine when it is not used deceptively and does not violate policy; Shorebird patches run in the Dart VM. This is not blanket legal approval. Do not use OTA to bypass review, hide material functionality, change the app's purpose, or introduce policy-violating behavior. App Store rules and enterprise/regulatory constraints must be reviewed per product.

## CI/CD pattern

Use official actions where applicable:

```yaml
- uses: shorebirdtech/setup-shorebird@v1
- uses: shorebirdtech/shorebird-patch@v1
```

Requirements:

- pin action versions/commit SHAs according to repository supply-chain policy;
- provide signing credentials through CI secrets/OIDC, never files in git;
- run tests, static analysis, and the patchability gate before upload;
- separate build, approval, publish, rollout, and rollback permissions;
- pin macOS/Xcode for iOS builds;
- archive the exact store-release artifact and commit SHA used as the patch base.

## Operational checklist

Before every patch:

1. Confirm target release version/build number and commit SHA.
2. Run the patchability gate.
3. Run FAST tests, then the full suite before production rollout.
4. Confirm rollback plan and owner.
5. Publish to internal/protected track first where available.
6. Start at 5–10% rollout.
7. Monitor crash-free sessions/users, ANRs, startup, business KPIs, support volume, and patch adoption.
8. Increase rollout only after a defined observation window.
9. On regression: rollback first, then investigate; do not debug production while exposure grows.

## Common failure modes

- Patching a Dart change plus an unnoticed asset/native change.
- Building a patch against the wrong Flutter version or wrong release SHA.
- Treating `shorebird release` as already distributed; users only receive patches after installing the underlying release.
- Treating HTTP 200/publish success as proof of adoption; verify device-side patch adoption and telemetry.
- No rollback owner or no observation window.
- Uncontrolled keys in developer laptops or repository files.
