# EAS Release Operations

For deep Expo-specific implementation use `react-native-expo-expert`; this file is the release-control view.

## Before touching EAS

Inspect:

- `package.json` / lockfile
- `app.json` / `app.config.*`
- `eas.json`
- `.easignore` and `.gitignore`
- tracked `ios/`/`android/` directories
- existing channels/profiles/environments/secrets
- current Git branch only as context, never as proof of production intent

Preserve existing dynamic config, profile channel assignments, native tracked-project behavior, and environment separation.

## Build profiles and credentials

- Use distinct development/preview/production profiles.
- Confirm signing credential ownership before building.
- Prefer store API keys/service accounts over personal passwords.
- Do not paste job JSON or credential payloads into public places; capture privately and summarize.
- Audit build archive contents; `.easignore` can be as important as `.gitignore`.

## Update compatibility

OTA is safe only when the installed native runtime supports the published artifact. Runtime version is the compatibility boundary. Native code/dependency/config changes normally require a new binary.

Never use channel/branch manipulation as a workaround for incompatibility.

## Production publication gate

Before production update/submit, confirm explicitly:

- target project/account
- platform(s)
- environment
- channel/branch or store track
- runtime version/update compatibility
- version/build numbers
- exact artifact/commit/message
- approval owner
- rollback plan

Do not infer production approval because the user is on a `main` branch.

## Workflow files

- Validate EAS workflow YAML against the current schema.
- Keep workflow files small and declarative.
- Do not invent fields from memory; fetch schema/help or use `eas-cli workflow:validate` where available.
- Pin CLI/tooling versions appropriately for reproducibility.

## Monitoring after release

For OTA/store rollout monitor:

- adoption/update health
- crashes and crash-free users/sessions
- launch failures
- ANR/application-not-responding signals
- rollback or kill-switch readiness
- store review status/rejection messages

A publish command finishing is not a successful release.
