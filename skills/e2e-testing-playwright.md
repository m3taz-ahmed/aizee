---
name: e2e-testing-playwright
always: true
description: Playwright end-to-end test authoring and flake-hunting — locators, waits, auth state, network control, and CI stability. Adopted from affaan-m/ECC's e2e-runner methodology. Do not use for unit/component tests — use `qa-testing` instead.
triggers:
  - e2e test
  - playwright
  - browser test
  - end to end testing
  - flaky e2e
  - e2e-runner
---
[SKILL] e2e-testing-playwright
[OBJ] Ship end-to-end tests that prove real user flows work — deterministic in CI, honest about what they verified.
[RULES]
1. [REQ] Locate by user-visible contract, not implementation: `getByRole`/`getByLabel`/`getByText`/`getByTestId` (in that preference order) — never CSS selectors from generated classes or positional `:nth-child`.
2. [REQ] Trust auto-wait; never `page.waitForTimeout` or sleep-based polling. For async state, assert the end condition (`expect(locator).toBeVisible()`, `waitForResponse`) — waiting on a selector that already returned is not a wait.
3. [REQ] Isolate auth: run login once via `storageState` fixture/setup project — never per-test UI login unless the flow under test IS login.
4. [REQ] Control the network deliberately: `page.route` for third-party calls (payments, analytics, maps) and `waitForResponse` to anchor on the app's own XHRs — don't assert on timers.
5. [REQ] One behavior per test; the test name states the user outcome ("checkout applies coupon"), not the mechanism ("click button"). Keep flows under ~10 actions — a long script is several tests missing boundaries.
6. [REQ] For flakes, classify before fixing: locator ambiguity (strict-mode violation), timing (missing wait), test interdependence (shared state), or environment (timezone, viewport, seeded data). `test.describe.serial` is a diagnosis, not a fix.
7. [REQ] On failure capture, use the trace — `trace: 'retain-on-failure'` + `trace.viewer` — before re-running; screenshots/video supplement, not replace.
8. [REQ] Assert outcomes in the UI: a submit that 200s but shows an error toast is a failed flow. Verify visible state, not just network status.
9. [CMD] Keep test data deterministic: seed via API/fixture in `beforeEach`, clean up in `afterEach`; never depend on data left by a prior test or a shared dev environment.
10. [CMD] Scope viewport, timezone, and locale per suite; randomness there is a flake factory.
11. [PROHIBIT] Asserting on URL paths alone as success, clicking disabled elements to skip waits, or `test.fixme`/`skip` without a linked issue.
12. [PROHIBIT] E2E for logic a unit test covers — the pyramid still applies; e2e exists for integration seams and real user paths.
