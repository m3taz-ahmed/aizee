# Android Platform Security

Use MASVS/MASTG controls as the audit vocabulary and Android platform APIs as enforcement.

## Keystore and secrets

- Use Android Keystore-backed keys for local cryptographic protection.
- Do not store tokens in plain SharedPreferences, SQLite, or files.
- Do not hardcode API keys/secrets in source or resources. Client-visible keys are public by definition.
- Use key attestation where device/key provenance genuinely matters.
- Plan key invalidation, backup/restore, and device migration behavior.

## Biometrics and user authentication

For strong user-presence binding:

- Use `BiometricPrompt` with a `CryptoObject` for sensitive operations.
- Generate keys with user-authentication requirements where appropriate.
- Understand validity-duration/timeout semantics; do not treat biometric unlock of the device as indefinite authorization.
- Decide whether biometric enrollment changes invalidate keys.
- Provide fallback behavior intentionally; do not silently downgrade to no protection.

## Backup and files

- Configure backup rules/exclusions. Sensitive tokens, keys, caches, and private databases should not silently enter backups.
- Internal storage is not automatically safe on rooted/debugged devices.
- Use correct file locations and permissions. Do not place private app data in shared/external storage.
- Exclude re-creatable large files and sensitive caches from backup where appropriate.

## Network security

- Prefer the platform default secure network behavior.
- Do not globally enable cleartext traffic.
- Use Network Security Config narrowly for debug or exceptional trust requirements.
- If certificate pinning is required, understand rotation/failure risk and implement it declaratively or with platform/network-library support. Never trust all certificates.
- Fail closed on TLS errors. Never add debug trust managers to production.

## Permissions and interprocess communication

- Request permissions in context, only when needed.
- Exported activities/services/receivers/providers are attack surface. Require permissions/signatures or make them non-exported where possible.
- Treat deep links, intents, shared files, clipboard, and WebView input as untrusted.
- Validate URI grants and file access carefully.

## WebViews

- Disable JavaScript unless necessary.
- Never expose bridges to untrusted content.
- Validate navigation/URL handling and isolate credentials/cookies when possible.
- Do not use WebViews as a shortcut around platform security review.

## Release resilience

- Test release artifact with minification/resource shrinking.
- Use Play Integrity where server-side abuse prevention justifies it; do not treat client verdicts alone as proof.
- Root/tamper detection is risk reduction, not absolute protection. Fail according to product risk, and never trust client-side checks for authorization decisions.

## Review checks

- [ ] Secrets use Keystore-backed protection.
- [ ] Biometric operations use crypto-bound keys where needed.
- [ ] Backup rules/exclusions reviewed.
- [ ] Cleartext and trust overrides absent in production.
- [ ] Exported IPC surface minimized.
- [ ] Deep links/intents/WebViews treated as untrusted input.
- [ ] Release artifact tested with final obfuscation/minification.
