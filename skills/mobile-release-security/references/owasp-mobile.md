# OWASP Mobile: MASVS/MASTG Condensed Gate

Use OWASP MASVS as the control vocabulary and MASTG as platform testing guidance. This is a release-oriented condensation, not a replacement for the full standard.

## MASVS control categories

- **MASVS-STORAGE:** protected storage, no sensitive data in insecure locations/logs/backups.
- **MASVS-CRYPTO:** correct platform cryptography, key generation/storage, no custom weak crypto.
- **MASVS-AUTH:** authentication/session handling, biometric binding, secure account lifecycle.
- **MASVS-NETWORK:** secure transport, correct TLS validation, controlled pinning/cleartext exceptions.
- **MASVS-PLATFORM:** secure use of WebViews, IPC, deep links, permissions, keyboards, clipboard, files.
- **MASVS-CODE:** code quality, memory/type safety relevant to platform, third-party dependency hygiene.
- **MASVS-RESILIENCE:** tamper/root/jailbreak resistance, anti-debugging, integrity signals where justified.
- **MASVS-PRIVACY:** data minimization, consent, transparency, correct privacy labels/manifests.

## High-value MASTG practices

Apply the ones relevant to the feature and platform:

1. Do not store sensitive data in plain preferences/user defaults.
2. Use Keychain/Keystore-backed protection for credentials and keys.
3. Choose correct backup inclusion/exclusion rules.
4. Treat `Documents`/shared/external storage as potentially exposed.
5. Use platform file-protection classes according to actual access timing.
6. Bind biometric operations to cryptographic keys where user presence must protect the secret.
7. Re-evaluate key validity after biometric enrollment or device-credential changes where required.
8. Do not implement custom cryptography or homegrown obfuscation as security.
9. Prefer default platform TLS validation.
10. Never trust all certificates or swallow TLS errors.
11. Use declarative pinning only when rotation/operations are understood.
12. Avoid global cleartext allowances; scope debug exceptions tightly.
13. Treat deep links, intents, URL schemes, QR content, pasteboard, and WebView input as untrusted.
14. Minimize exported Android IPC surfaces; require permissions/signatures where export is necessary.
15. Lock down WebView JavaScript bridges and navigation.
16. Do not leak sensitive data in screenshots, recent-task snapshots, notifications, autofill, or keyboard caches.
17. Do not log secrets/PII or send them to crash/analytics systems.
18. Validate third-party SDK privacy behavior, not only app code.
19. Use Play Integrity/DeviceCheck/App Attest as server-assisted signals, not standalone client authorization truth.
20. Fail closed on security errors. Never `catch` and continue into an insecure state.

## Release questions

- What sensitive data exists at rest, in transit, in memory, in logs, in backups, and in third-party SDKs?
- What happens on rooted/jailbroken/debugged devices?
- What is protected by user presence versus merely obscured?
- Which network exceptions exist and why?
- Which app components are externally reachable?
- Can a tester or attacker use the app without network or with a hostile proxy?
- Does privacy labeling match actual behavior?

## Scope discipline

Do not enable every anti-tamper control by default. Resilience controls have false-positive, support, and maintenance costs. Match controls to threat model and server-side risk.
