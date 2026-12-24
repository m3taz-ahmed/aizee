# Mobile Storage Security

Classify before storing. The correct store depends on sensitivity, size, durability, backup behavior, and threat model.

## Classification

| Data type | Correct posture |
|---|---|
| tokens/keys/credentials | platform secure storage only |
| user-private relational truth | local database with deliberate protection/backup policy |
| server cache | cache store with user namespace and retention/eviction |
| app preferences | small non-sensitive preference store |
| large binary/media | controlled file storage + metadata references |
| telemetry | minimized, consented, no secrets/PII by default |

## iOS

- Keychain for secrets; choose correct accessibility class.
- `Documents/` is not automatically private; file sharing can expose it.
- Application Support/Library are often better for app-internal data.
- Configure backup exclusion and file protection deliberately.
- UserDefaults is not secure storage.

## Android

- Keystore-backed keys for cryptographic protection.
- Encrypted storage mechanisms where maintained/appropriate; verify dependency health rather than copying deprecated examples.
- Configure backup rules/exclusions.
- Never store secrets in plain SharedPreferences or SQLite.
- Internal storage still must be treated as exposed on rooted/debugged devices.

## React Native/Expo

- `expo-secure-store` for tokens.
- MMKV for fast non-sensitive KV. It is synchronous and memory-mapped; keep it small and avoid large blobs.
- AsyncStorage is not secure and should not hold auth tokens.
- Expo SQLite/op-sqlite/WatermelonDB are data stores, not secret stores.

## Flutter

- `flutter_secure_storage` for tokens.
- `shared_preferences` only for simple non-sensitive primitives.
- Drift/Hive/Isar need deliberate encryption/protection if sensitive.
- `.env`/dart-define values bundled into the app are not private secrets.

## Backup and restore

Ask these questions for every persisted item:

- Should it survive reinstall?
- Should it migrate to a new device?
- Should it enter cloud backup?
- What happens when the user logs out or switches account?
- What happens if the OS restores data but not the Keychain/Keystore secret needed to decrypt it?

A mismatch between restored encrypted data and missing keys is a common production failure.

## Logging and analytics

Never log or send:

- access/refresh tokens
- full authorization headers
- passwords/recovery codes
- private message content
- precise location unless required and consented
- raw database rows containing sensitive fields

Redact by default. Debug logging must not ship broadly in production.

## Review checklist

- [ ] Data classification documented.
- [ ] Secrets in platform secure storage.
- [ ] Backup rules match sensitivity.
- [ ] Account logout/switch cleanup tested.
- [ ] Large blobs outside hot database rows.
- [ ] No sensitive data in logs/analytics/crash reports.
- [ ] Restore-without-key behavior tested.
