# Store Release, Rollout & fastlane

## Store release sequence

1. Verify change type and release scope.
2. Freeze version/build numbers and release notes.
3. Run quality/security/privacy gates.
4. Build signed artifacts.
5. Test exact signed artifacts on physical devices.
6. Submit to internal/beta track first where possible.
7. Monitor and promote deliberately.
8. Stage production rollout with rollback/kill-switch criteria.

## Apple notes

- Use App Store Connect API keys or managed credentials rather than personal password automation.
- TestFlight is not a substitute for release verification on production-signed artifacts where behavior differs.
- Privacy nutrition labels, account deletion, ATT/tracking declarations, encryption/export compliance, and permissions copy must match reality.
- App review can reject thin/clone/template-like apps, misleading metadata, hidden functionality, or payment/account-policy violations.
- Review rejection evidence is operational data; preserve screenshots/messages and remediate precisely.

## Google Play notes

- Use Play App Signing where appropriate and protect upload keys.
- Use service accounts with least privilege for CI.
- Data safety forms must match actual SDK/app collection.
- Target API level, permissions declarations, foreground-service/background behavior, and app content declarations are release requirements.
- Internal/closed/open tracks allow staged validation before production.

## fastlane discipline

- One lane one responsibility.
- Store credentials outside repo; use match/store API/service-account mechanisms where appropriate.
- Keep lanes reproducible locally and in CI.
- A fix or action change needs tests/verification, not only successful local execution once.
- Do not print credential material in lane output.
- Do not mutate signing/provisioning state casually as a side effect of unrelated lanes.

## Rollout and rollback

Define before release:

- initial rollout percentage
- monitoring window
- crash-free target
- update adoption target where relevant
- halt criteria
- rollback/hotfix owner
- communication/support owner

Rollback means different things:

- store rollback/halt rollout
- OTA repoint/rollback update
- backend feature flag off
- forced upgrade or hotfix release

Write down which mechanism applies.

## Store-quality precheck

- App demonstrates useful native functionality before sign-in/paywall where possible.
- Metadata/screenshots match the actual product.
- No placeholder/demo content remains.
- Privacy and permissions copy match behavior.
- Account deletion path exists where required.
- Purchase/subscription restore/cancel semantics are clear.
- No copyrighted/asset violations or cloned branding.
