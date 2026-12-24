# EAS Build, Submit & Update

## Credential and secrets discipline

- Never automate personal Apple/Google passwords.
- Use EAS credentials, store API keys, service accounts, or official credential-management flows.
- Never commit store keys, service-account JSON, provisioning secrets, keystore passwords, or `.env` files.
- Audit `.easignore` as well as `.gitignore`; cloud build archives can include files developers assume are excluded.
- `EXPO_PUBLIC_*` is public client configuration. EAS Secrets/private envs are for build-time secrets, but anything shipped in the app bundle is ultimately client-visible.
- Capture job/status output privately when it may contain project/account metadata. Do not paste credentials into chat/logs.

## EAS Build/Submit mental model

- Build profiles define how binaries are produced.
- Channels connect builds to update deployment targets.
- App version/version code/build number must be correct before store submission.
- Remote version sources can reduce drift but must be understood before changing.
- Validate workflow YAML against the current schema; do not invent workflow fields.

## EAS Update model

Keep these objects separate:

- **Build:** installed native binary, with embedded update/config, platform, runtime version, usually channel.
- **Update:** published JS/assets/metadata for one platform/runtime.
- **Branch:** ordered stream of updates.
- **Channel:** stable deployment target embedded in builds; server-side points to a branch.
- **Runtime version:** compatibility boundary between native runtime and update.

A build receives an update only when platform and runtime version match and its channel maps to a branch containing the update.

## Compatibility decision

Use OTA for compatible JavaScript, styling, and bundled assets.

Create a new native build when changing:

- native code
- native dependencies
- SDK/runtime version
- permissions/native configuration
- most config-plugin output
- assets or metadata that the installed runtime cannot consume

Do not work around a runtime mismatch by forcing configuration changes. Changing runtime-version policy is a separate product/engineering decision because it changes which installed builds receive future updates.

## Publishing discipline

Before publishing, establish:

- project/account
- channel/branch/environment
- platforms
- runtime version impact
- message
- expected affected builds

Production publication requires explicit approval. Prefer preview/staging validation first and promote tested artifacts through the documented deployment flow.

SDK versions may require selecting an EAS environment at publish time. Choose intentionally; exported code receives those variables.

## Update lifecycle and QA

Release builds often prioritize startup speed:

1. First cold launch may discover/download an update in background.
2. A later cold launch may apply it.

Manual QA may need up to two cold launches. Do not describe this as a mystical TestFlight ritual; it is the normal download-then-apply lifecycle. Do not automatically change cache fallback timeouts just to avoid waiting; that trades launch latency/reliability for faster activation.

## Debug order when a build does not update

1. Confirm update exists in the intended project/channel/branch/platform/environment.
2. Compare platform and runtime version with installed build.
3. Confirm installed binary contains expected update URL/channel; app-config changes require a newly compiled binary.
4. Inspect channel-to-branch mapping and active branch update.
5. Fully terminate/reopen for normal update lifecycle.
6. Use native logs/current debugging guide before changing safeguards.

Never bypass compatibility or anti-bricking safeguards merely to make an update appear.

## Store releases

When native changes require store release, treat build/submit/review/privacy forms as one release operation. Coordinate with `mobile-release-security` for signing, rollout, monitoring, and rollback.
