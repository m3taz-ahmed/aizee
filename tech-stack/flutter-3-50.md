[TECH] Flutter 3.50 / Dart 3.14 (latest stable 3.50.0, Nov 2026)
[OBJ] Flutter 3.50.x + Dart 3.14. Standalone `material_ui` + `cupertino_ui` migration is now a first-class breaking-change path, web content hashing is available, modern JS interop can be enforced, and OTA delivery uses Shorebird as a governed operational layer.
[RULES]
1. [REQ] `[VER-01]` Read `pubspec.lock` / `pubspec.yaml` before acting. Flutter 3.50.0 is the current stable baseline as of 2026-12-05; do not assume older/newer hotfix numbers without checking the lockfile and official releases.
2. [REQ] Use Dart 3.14 language/SDK constraints for new Flutter 3.50 projects, but keep the existing project constraint when compatibility requires it. Do not bump production constraints without analysis + tests.
3. [REQ] Material/Cupertino migration: `package:flutter/material.dart` and `package:flutter/cupertino.dart` are formally deprecated in favor of standalone `package:material_ui/material_ui.dart` and `package:cupertino_ui/cupertino_ui.dart`.
4. [CMD] Automated migration: `flutter pub add material_ui cupertino_ui` when needed, then `dart fix --apply --code=migrate_design_widgets`. Review the diff; use the compatibility bridge only as a deliberate staged migration, not a permanent architecture.
5. [REQ] For greenfield apps, import standalone design packages directly and keep design-system tokens in project-owned `ThemeExtension`/tokens rather than scattering framework defaults.
6. [CMD] Web cache correctness: build with `flutter build web --wasm --web-content-hash` where WASM/content hashing fit the product. Serve `index.html` and `flutter_bootstrap.js` with revalidation so browsers pick up new deployments.
7. [CMD] Web modern interop: consider `flutter build web --no-deprecated-js-interop` in CI to fail deprecated `dart:*` web library usage; treat conditional imports as part of the migration surface.
8. [REQ] Review Flutter 3.50 breaking changes before upgrading: standalone design-package migration, Android engine-flag restrictions, stricter Android Intent verification, `SafeArea` viewport-fit behavior, soft hyphen rendering, RTL `WidgetSpan` ordering, and design-package API changes.
9. [REQ] Animation/graphics: use Rive for state-machine-driven vector animation where appropriate. Rive Flutter stable is `0.14.x`; `0.15.x` is a dev-line migration target, not production-stable unless the project explicitly accepts prerelease risk. Verify pub.dev before pinning.
10. [REQ] Shorebird OTA: load `tech-stack/shorebird.md` and follow `workflows/72-flutter-shorebird-ota.md` for any code-push request. Dart-only patches may be patchable; native, asset, pubspec-asset, and Flutter-version changes require a new store release.
11. [PROHIBIT] Never use Shorebird/OTA deceptively, to bypass store review, or as a substitute for QA/release governance.
12. [REQ] Impeller remains the default renderer path on supported platforms; validate actual rendering/performance on target devices instead of assuming every backend/platform behaves identically.
13. [REQ] CI: format, analyze with fatal infos, run tests, build release artifacts, verify symbols, scan secrets, pin action SHAs, and separate store-release permissions from OTA patch/rollback permissions.
14. [PROHIBIT] Do not import `package:flutter/material.dart` in new Flutter 3.50 code unless maintaining a documented legacy migration boundary.
[UPDATED]
- Flutter 3.50.0 stable — 11 Nov 2026.
- Dart 3.14 — announced with Flutter 3.50.
[SOURCES]
- https://flutter.dev/blog/whats-new-in-flutter-3-50
- https://docs.flutter.dev/release/release-notes
- https://docs.flutter.dev/release/breaking-changes/material-ui-and-cupertino-ui
- https://docs.flutter.dev/deployment/web
- https://dart.dev/blog/announcing-dart-3-14
- https://shorebird.dev/
