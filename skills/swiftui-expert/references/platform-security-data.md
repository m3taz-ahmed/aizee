# iOS Platform Security, Storage & Sync

Mobile security decisions belong in implementation. Use MASVS/MASTG as the audit vocabulary and platform APIs as the enforcement mechanism.

## Secrets and credentials

- Store tokens and keys in Keychain, never UserDefaults, plain files, SQLite, or source code.
- Choose an appropriate Keychain accessibility class. Do not use always-available classes without need.
- Do not log tokens, session identifiers, refresh tokens, recovery codes, or full request headers.
- Use biometric-gated or device-passcode-gated keys where the threat model requires user presence.
- Prefer cryptographic keys generated in Secure Enclave/Keychain when local non-exportability matters.

## Biometrics and user presence

- Do not treat LocalAuthentication success alone as proof that a secret remains protected after device compromise or biometric change.
- For strong protection, bind the operation to a Keychain/Secure Enclave key requiring user authentication.
- Invalidate or re-evaluate keys when biometric enrollment changes if the product threat model requires it.
- Provide passcode fallback policy deliberately; do not silently weaken security for convenience.

## Files and backups

- `Documents/` is user-visible and may be exposed when file sharing is enabled. Do not treat it as private.
- Use Application Support/Library for app-internal data where appropriate.
- Exclude sensitive or re-creatable large files from backup with resource values/backup exclusion APIs.
- Use file protection classes consistent with when the app genuinely needs access.
- Never assume sandbox means safe on jailbroken/debugged devices.

## Network security

- Prefer default ATS evaluation. Do not globally disable ATS.
- Use pinned domains declaratively when pinning is truly required; understand rotation/operational risk before pinning.
- Never implement trust evaluation that accepts all certificates or silently overrides failures.
- If custom trust validation is unavoidable, evaluate with platform trust APIs and fail closed.
- Certificate transparency, revocation, hostname validation, and TLS defaults exist for a reason; do not bypass them to debug production.

## CloudKit sync lessons

When using CloudKit or CKSyncEngine-style synchronization:

- Persist sync engine state serialization so restarts resume rather than resync blindly.
- Track pending record-zone changes and retry them deliberately.
- Handle account transitions explicitly:
  - sign-in may require uploading local data or merging
  - account switch usually requires deleting/replacing local sync state
  - sign-out requires a documented local-data retention policy
- Use an actor or explicit serialization boundary around sync state.
- Treat server change tokens and pending operations as durable local truth.
- Test first sync, offline edits, record deletion, zone deletion, account switch, and upgrade migration.

## Privacy and analytics

- Collect the minimum data needed; document identifiers and retention.
- Reset analytics identity on logout/account switch.
- Do not include message bodies, free text, access tokens, precise location, contacts, or health/financial data in analytics unless explicitly consented and necessary.
- Privacy manifests/labels must match actual SDK and app behavior.

## Review checks

- [ ] Secrets in Keychain with correct accessibility.
- [ ] Sensitive files excluded/protected appropriately.
- [ ] ATS not globally disabled; pinning failure mode understood.
- [ ] Account sign-in/sign-out/switch sync contract tested.
- [ ] Backup behavior matches data sensitivity.
- [ ] No sensitive data in logs, crash reports, screenshots, analytics, or test fixtures.
