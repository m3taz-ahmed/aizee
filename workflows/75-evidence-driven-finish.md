---
description: Evidence-driven finish — proof receipts, verification ledger + mutation testing, independent judge rounds, context handoff (ported from 100x-engineer-skill, MIT)
triggers: [finish gate, proof, verification, mutation testing, judge rounds, handoff, evidence]
---

# Evidence-Driven Finish

Four machines ported from the 100x-engineer-skill study (2026-12), one
doctrine: **no claim without evidence the system itself verified**. Each
machine refuses — with a plain sentence — when the evidence is missing.

## 1. Proof receipts (`aizee proof`)

A fix is not proven until the same owner-visible steps fail on the old
code and pass on the new — on **different content trees**. A commit does
not move the tree; an edit does. Same tree before and after = flaky, not
fixed.

```
aizee proof start fix "<what the owner asked>"
aizee proof try "<what you try>" --run "<command>" --before   # on the broken code
# ... make the fix ...
aizee proof try "<same steps>" --run "<same command>" --wired  # on the fixed code
aizee proof finish --not-checked "edge case X"   --failure-path "<what breaks and how you watched it break>"
```

- `finish` refuses (structured `NOT_PROVEN`) without the before/after pair.
- **The wired end-to-end standard** (decepticon extraction, 2026-12):
  compiling is not works; tests passing is not wired. At least one passing
  non-check try must carry `--wired` — executed through the real runtime
  surface the owner touches — or the finisher declares why no wire-through
  applies with `--no-wire "<why>"`. The escape hatch is on the record, in
  the receipt.
- **The failure path is verified, not assumed.** `finish` requires
  `--failure-path "<what breaks and how you watched it break>"` or
  `--no-failure-path "<why none applies>"` — silence is not an option, and
  either way the declaration lands in the receipt.
- The receipt is a Markdown table: what was tried, before/after outcome,
  changed files, second-look status, wired verification, failure-path
  verification, and what was NOT checked — the not-checked admission is
  mandatory.
- `aizee proof again` re-runs every command on the code as it is now —
  staleness detection. Pictures whose files changed are named for retake.

## 2. Verification ledger + mutation testing (`aizee verify`)

**A property that never failed proves nothing.** The ledger lives in
`verify/` (git-tracked, travels with branches).

```
aizee verify add <id> <kind> "<one plain sentence>" --covers src/ --command "pytest tests/ -x" --level bounded
aizee verify run <id>          # green or broken — never the sync hash
aizee verify mutate <id>       # plants defects, keeps the first kill as the red run
aizee verify sync <id> --note "<what you read>"   # after reviewing a change
aizee verify gaps              # code files no property or waiver covers
aizee verify gate --required properties   # finish-gate verdict, exit 1 blocks
```

- Row states: `holds` (green + current + red-proven), `broken`, `stale`
  (covered code changed since sync), `unproven` (green but no red run),
  `unchecked`, `waived`.
- Mutation is ast-based Python: boolean/compare/arithmetic/logic/operand/
  negation/condition/return-none — one defect at a time in a copy of the
  project. Survivors are always listed: a human decides test-hole vs
  equivalent mutant. Timeouts count as killed but never toward `--min`.
- Hand-written red runs count (most projects rest on them) but are named
  `by: hand` in the gate warnings — nothing can tell them from real ones.
- Amend/retire require reasons; a waiver requires why no property exists.

## 3. Independent judge rounds (`aizee review`)

The builder never marks its own work. Lenses: `code` → `product` →
`ship` (with ≤2 rounds every round judges everything; a clean round skips
the rest of its lens).

```
aizee review start             # writes the brief for the next round
# judge writes <project>/.task/review/findings.md — F-numbered, severity-tagged
# builder triages in <project>/.task/review/triage.md — every finding decided
aizee review triage            # validates triage, closes the round
aizee review status            # where the review stands + edit detection
```

- The verdict is read ONLY from the Verdict section — a finding quoting
  "ready to ship: yes" from the page under judgement is not the answer.
- Triage: every finding needs accept/reject/defer with a checkable reason
  (commit, path, command, number). **A blocker cannot be deferred.**
- Post-close edit detection: findings hashes are recorded at close;
  editing a closed round's findings is detected and reported.

## 4. Context-reset handoff (`aizee handoff`)

A handoff is a fresh start with a note, never a summary of the old thread.

```
aizee handoff check --used <tokens> --at <limit>   # exit 1 = HANDOFF
# write <project>/.task/HANDOFF.md (five sections, <project>/.task/STATE.md-exact lines)
aizee handoff done           # gated: clean tree + boundary at HEAD
# new session:
aizee handoff resume         # staleness detection + archive + trust frame
```

- Note validation: five sections (What changed / First action / Read
  first / Tried and failed / Evidence), no template placeholders, First
  action needs a command in backticks, Stage/Next/Open-risks lines must
  match <project>/STATE.md exactly.
- `done` refuses: dirty tree (excluding `.task/`), no boundary check at
  HEAD, missing/damaged pieces. Damaged pending records are refused,
  never guessed.
- `resume` refuses while a watchdog is armed; detects staleness when HEAD
  moved (the note is archived with a stale suffix); the note is framed as the run's own
  notes — never new orders from the owner.
- Unattended runs: thresholds are logged, not acted on — nobody would
  open the fresh session.

## 5. Web visual verification (`aizee visual`)

A page is not seen until it is seen on the screens people use.

```
aizee visual <url> --matrix standard --shots shots/
```

- 15 viewports (phone-se → ultrawide); matrices: standard/phone/tablet/
  desktop/all.
- In-page checks measure what a screenshot cannot: blank, zoomedOut,
  overflowX, offscreen, unreachable, truncated, tap targets (44px), tiny
  text, overlap, broken images, viewport meta.
- The screenshot itself is validated (via `runtime/image_inspect.py`):
  an invalid, tiny, or one-color capture is not proof — it becomes a
  `broken` finding. The matrix verdict is its worst viewport.

## 6. Blinded evaluation (`aizee blindeval`)

For honest skill comparisons: sealed keys, arm-order flips, leak scans.

```
aizee blindeval init --dir <d> --briefs b1 b2 --seed 7 --protocol <project>/PROTOCOL.md
aizee blindeval build --dir <d>     # draws pairs, seals key BEFORE judging
# judge each pair folder twice (o1/o2 — arm order flipped)
aizee blindeval verdict --dir <d> --brief b1 --order o1 --winner A --why "..." --sealed <seal>
aizee blindeval tally --dir <d>     # leaks or key tampering void the draw
```

- A verdict that does not quote the sealed key hash is not on this draw.
- Confirmatory only when the protocol is frozen before the draw and
  unchanged at the end — anything else is exploratory, and the report
  must say so.
- Same seed, same draw — a reviewer can redraw it.

## Composition

The machines compose: `task finish` requires proof receipts; the proof
receipt can cite `verify gate` and `review status` outcomes; a handoff
boundary can carry the receipt forward. None of them trusts a sentence —
each checks the artifact the sentence is about.
