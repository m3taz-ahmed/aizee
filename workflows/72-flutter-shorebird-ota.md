[WORKFLOW] 72-flutter-shorebird-ota
[OBJ] Governed Flutter OTA release/patch protocol using Shorebird — patchability gate, signing, controlled rollout, rollback, evidence.
[TRIGGER] shorebird, code push, flutter hotfix, flutter ota, patch production app, hotfix production flutter, شوربيرد, تحديث فلاتر فوري
[RULES]
1. [REQ] Load `tech-stack/shorebird.md` and the active Flutter version reference before any Shorebird action.
2. [REQ] Classify the request: initial Shorebird setup, new store release, Dart-only patch, rollback, rollforward, CI setup, or incident response.
3. [PROHIBIT] Never treat Shorebird as a replacement for store review, release management, QA, or policy compliance.
4. [REQ] Baseline: record app id, package/bundle id, release version/build number, Flutter version, commit SHA, signing approach, target platforms, and store track.
5. [REQ] Patchability gate: inspect the diff for native code, platform config, assets, pubspec asset entries, Flutter version, engine/plugin changes, and build-system changes. Any hit → new store release required. Dart-only clean diff → patch candidate.
6. [REQ] If unsure, choose the safer path: new store release, not OTA patch.
7. [CMD] Setup (only when requested): `shorebird login`; `shorebird init`; verify `shorebird.yaml`; verify no credentials are committed.
8. [CMD] Release path: `shorebird release android` / `shorebird release ios`; archive artifact metadata and exact commit SHA; hand artifact to the normal store deployment workflow.
9. [CMD] Patch path: `shorebird patch android` / `shorebird patch ios` targeting the exact release version where needed. Do not infer the target silently.
10. [REQ] Signing: prefer organization-controlled keys for regulated/high-trust products; otherwise document managed KMS signing. Keys live in OS keyring/KMS/HSM/CI secrets — never git, chat, logs, or plaintext env files.
11. [REQ] Approval gate: production patch requires named owner, reason, target release, patch number, test evidence, rollout percentage, observation window, and rollback owner.
12. [REQ] Rollout: internal/protected track first where available, then production at 5–10%, then increase only after monitoring. Example: `shorebird patch android --release-version=<version> --track=stable --rollout=10`.
13. [CMD] Adjust rollout: `shorebird patches rollout --release-version <version> --patch-number <n> --percentage <pct>`.
14. [CMD] Incident containment: `shorebird patches rollback --release-version <version> --patch-number <n>` first; investigate after exposure stops. Use rollforward only with explicit approval and evidence.
15. [REQ] Telemetry: monitor crash-free sessions/users, ANR, startup time, fatal/nonfatal errors, network/API failures, business KPIs, support tickets, and patch adoption. Publish success is not adoption proof.
16. [REQ] Store compliance: do not use OTA deceptively, materially alter app purpose after review, hide functionality, or bypass policy. Record compliance-sensitive behavior changes and route them through normal review.
17. [REQ] CI: use pinned Shorebird setup/patch actions, least-privilege credentials, OIDC/secrets, platform pinning for iOS, artifact retention, and separation of build/publish/rollback permissions.
18. [REQ] Tests: FAST targeted tests during implementation; FULL suite before production rollout. Include golden/widget/integration coverage for the patched behavior.
19. [REQ] Output evidence: release/patch commands, target version, patch number, commit SHA, rollout percentage, telemetry checkpoints, rollback plan, and residual risks.
20. [PROHIBIT] Never commit Shorebird CI tokens, private signing keys, keystore passwords, Play/App Store credentials, or user data.
21. [REQ] Failure handling: if Shorebird reports native/asset incompatibility, stop the patch path and produce a store-release plan; do not force or work around the gate.
22. [REQ] Final report must distinguish: completed locally, published to Shorebird, visible in console, adopted by devices, and verified by telemetry. These are separate states.
