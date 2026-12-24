---
name: agentic-code-review
always: true
description: Confidence-gated automated code review — severity ladder, false-positive screens, pre-report self-check, and verbatim-quote evidence requirements. Adopted from affaan-m/ECC's code-reviewer agent methodology. Do not use for PR-workflow review rules — use `code-reviewer` instead. Do not use for review orchestration across lords — use `ai-code-review-lord` instead. Do not use for multi-reviewer parallel review — use `bmad-code-review` instead.
triggers:
  - agentic code review
  - confidence review
  - review findings
  - code review verdict
  - severity triage
---
[SKILL] agentic-code-review
[OBJ] Produce review findings that are worth acting on: verified, severity-ranked, evidence-backed, and free of speculative noise.
[RULES]
1. [REQ] Confidence gate: report only findings scored >= 80% confident. Score each candidate before including it: verified exploitability, agreement with codebase patterns, completeness of evidence. Below 80%, investigate further or drop it — never pad the report with maybes.
2. [REQ] Pre-report checklist — answer all four before emitting a finding: (a) Will this meaningfully impact accuracy, performance, security, or maintainability? (b) Is it worth the reader's time? (c) Is it consistent with the codebase's own conventions, not an external ideal? (d) Have I verified it is actually a problem, not just suspicious-looking?
3. [REQ] Severity ladder — assign exactly one: CRITICAL (security: hardcoded secrets, RCE, broken auth, injection, data exposure, unsafe deserialization), HIGH (broken logic, resource leaks, deadlocks, race conditions, missing validation on untrusted input), MEDIUM (performance regressions, poor error handling, duplication hurting maintainability, test gaps on risky paths, misleading names), LOW (style inconsistency, small naming issues, minor dead code).
4. [REQ] HIGH and CRITICAL findings carry evidence: quote the vulnerable code verbatim with file:line, explain the failure scenario concretely, and suggest the specific fix. Vague "could potentially" language is not evidence.
5. [REQ] False-positive screens — verify against the project's own context before flagging: web frameworks already sanitize/parameterize (don't re-flag `innerHTML` under a framework's escaping, parameterized ORM queries as SQLi, or env-var config as "secrets"); `.env` files are not in git (check the actual tracked file); dev-only tools and test fixtures have different threat models; encoding/format checks can be the intended validation; concurrency flags need an actual shared-state hazard, not merely parallel code.
6. [REQ] Verdict is one of three, stated first: APPROVE (zero or only LOW findings), APPROVE WITH COMMENTS (MEDIUM findings, no CRITICAL/HIGH), REQUEST CHANGES (any CRITICAL or HIGH). Report findings grouped by severity, each as file:line + issue + fix.
7. [REQ] Zero findings is a valid outcome — do not manufacture issues to seem thorough. When clean, state what was checked (security/perf/tests/design) and confirm approval.
8. [REQ] Check before flagging, in order: style-guide alignment, naming clarity, duplication, test coverage of new/changed paths, error handling and logging, performance hot spots, security per the CRITICAL list.
9. [REQ] Surface missing context honestly: if the diff references files not shown, tests not run, or config not visible, list them under "recommend additional review" — never guess.
10. [CMD] Keep findings terse and skimmable; each is self-contained so a fix can start without re-reading the review.
11. [PROHIBIT] Reporting linter-detectable issues a formatter would fix (spacing, import order), speculative "might break if", or style preferences that conflict with the project's own established patterns.
12. [PROHIBIT] Commenting on code outside the diff's scope except for direct correctness dependencies; do not review unchanged code that merely appears nearby.
