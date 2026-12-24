# Signing, Secrets & CI Permissions

## Secret classes

- **Client-public configuration:** API base URLs, public project IDs, feature flags safe to expose. These may be bundled.
- **User/session secrets:** tokens stored at runtime on device in secure storage.
- **Build/signing secrets:** keystores, provisioning profiles, store API keys, service-account JSON, match encryption keys, EAS secrets.
- **Backend privileged secrets:** service-role keys/admin tokens. These must never ship in mobile apps.

A key being “environment variable” does not make it secret once bundled into the client.

## Rules

- Never commit secrets, private keys, keystores, provisioning files, service-account JSON, or `.env` files.
- Never print secrets in CI logs, lane output, crash reports, analytics, or chat.
- Prefer narrowly scoped API keys/service accounts over personal credentials.
- Rotate credentials on exposure suspicion and document ownership/expiry.
- CI permissions should be least-privilege and separated by environment.
- Do not bypass secret-scanning or branch-protection controls to make a pipeline pass.

## Signing hygiene

### Android

- Understand Play App Signing vs upload key.
- Protect upload keystore and passwords separately.
- Key loss/rotation process must be documented.
- Test exact signed release artifact because minification/signing can alter behavior.

### iOS

- Use managed signing or controlled match/cert profiles where project convention supports it.
- Protect App Store Connect API keys.
- Do not share private keys broadly across unrelated CI jobs.
- Provisioning/profile drift is a release blocker, not something to patch ad hoc.

## Build-context hygiene

Audit all ignore/include mechanisms:

- `.gitignore`
- `.easignore`
- `.npmignore`
- Docker/build-context ignores if used
- generated local credential files
- downloaded service-account JSON
- screenshots/logs with sensitive data

Cloud builds can archive files that are present locally even if not committed. Confirm what the tool actually uploads.

## Incident response

If a secret is exposed:

1. Treat it as compromised.
2. Revoke/rotate first; investigate second.
3. Remove from history only as a secondary hygiene step; removal does not undo exposure.
4. Audit usage/logs/artifacts.
5. Document affected systems and rotation completion.

Do not quietly delete the file and continue.
