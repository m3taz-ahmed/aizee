---
description: Agent runtime discipline — slop detection, output bounds, step budgets, model fallback, operator steering, HITL approvals, plan DAGs, guard rules (ported from bittersecurity/decepticon, MIT)
triggers: [slop, output bounds, step budget, fallback, steering, hitl, approval, plan dag, guard rules, agent runtime]
---

# Agent Runtime Discipline

Eight machines ported from the bittersecurity/decepticon study (2026-12) —
the engineering discipline of a production autonomous agent, separated
from its security domain. One doctrine: **an agent that runs for hours
unsupervised earns trust mechanically or not at all**. Each machine is
deterministic, model-free, and inspectable.

## 1. AI-slop detection (`aizee slop`)

The catalogue from decepticon's quality bar, mechanized for code and
prose — aiZee already had `design_slop_verifier` for HTML/CSS; this covers
everything else.

```
aizee slop scan [path]     # exit 1 when floor violations are found
```

- **Floor tier** (never acceptable): `except: pass`, swallowed exceptions,
  vague test names (`test_works`), tautological mock tests, trivially-
  true assertions, redundant conditionals (`if x: return True else:
  return False`), mutable default arguments.
- **Craft tier** (advisory): flag words (leverage/robust/comprehensive/
  seamless), comment-prose drift (the comment narrates the code instead
  of saying why), speculative `**kwargs`, vague variables (`data`,
  `result`, `item`), docstrings that restate the signature.
- Waivers are on the record: `# slop-waive:<rule-id> <reason>` near the
  line. Floor-tier rules are never waivable — matching
  `design_slop_verifier`.

## 2. Output bounds (`aizee outbounds`)

One oversized tool result can blow the context window.

```
aizee outbounds cap --file big.txt --max-lines 500 --max-bytes 30000
cat big-output | aizee outbounds cap
```

- Output past the caps is spilled to `.task/tool-output/` and replaced
  with a reference path plus head/tail preview.
- Hardens the original: the spill id hashes the FULL content (two outputs
  sharing a prefix cannot overwrite each other), and the byte cap bounds
  tail as well as head.

## 3. Step budget (`aizee stepbudget`)

A recursion limit that kills the run outright throws away hours of
momentum. The budget is visible to the model itself.

```
aizee stepbudget status --used 47 --cap 60 [--runway 5]
```

- Phases: `ok` → `warn` (default at 70%) → `hard-stop`; exit 1 at hard
  stop.
- Hard stop means: no more tool calls, return the final answer NOW with
  findings and uncertainty collected so far — the run ends with a answer,
  not a crash.
- `runway` is the distance to the runtime's own cap (graph supersteps);
  nearly-gone runway hard-stops even below the step budget because the
  runtime would otherwise discard the run.

## 4. Model fallback (`aizee fallback`)

Ordered model chain with one critical rule: **a fatal error never walks
the chain** — retrying a config/policy/budget error against another model
wastes money and hides the real problem.

```
aizee fallback parse "gpt-5,claude-4,gemini-3"     # validate a chain
```

- Chain declaration: comma-separated ids or json array; `auto` restores
  the configured default, `none` disables.
- Fatal errors (config, auth, policy, budget) re-raise immediately with
  the full attempt history attached as `fallback_events`.
- Max 8 unique models per chain.

## 5. Operator steering (`aizee steer`)

Mid-run guidance without killing the run — the operator writes, the
agent drains between turns.

```
aizee steer post "skip the frontend for now" --kind reprioritize --priority high
aizee steer pending
aizee steer drain      # consume all pending — archived first, nothing lost
```

- Kinds: guidance, reprioritize, exclude, credential, hint,
  abort-objective.
- Drain archives before clearing: a failed clear can only re-deliver
  already-archived messages — never lose operator input.
- Distinct from handoff: steering guides a live run; handoff resets the
  session.

## 6. HITL approvals (`aizee hitl`)

Per-tool-pattern approval gates — finer than kernel action batches.

```
aizee hitl pending
aizee hitl decide <request-id> --action allow --note "checked, safe"
aizee hitl decide <request-id> --action redirect --redirect-json '{"path": "/tmp/safer"}'
```

- Rules match on tool name and serialized args; first match wins.
- Timeout is fail-closed by default (`default_on_timeout: deny`).
- `audit_only` rules record without blocking — shadow-mode a policy
  before enforcing it.
- Secret-shaped args (password/token/secret/key) are redacted in the
  request record.
- Operator approval never overrides deeper gates — kernel policy still
  applies underneath.

## 7. Plan DAG (`aizee plandag`)

Versioned objective graph with typed outcomes and honest invalidation.

```
aizee plandag commit plan.json
aizee plandag ready
aizee plandag update recon --status completed --outcome finding --evidence /w/evidence.txt
aizee plandag fact open-port --producer recon --claim "port 22 open" --verified --evidence /w/e.md
aizee plandag revoke open-port --reason "the scan was disproven"
```

- **Typed outcomes**: finding, no-finding, objective-met, inconclusive,
  infrastructure-error, scope-refused, invalidated. A `no-finding` is a
  legitimate completed outcome — a tested surface with nothing found is
  information, not failure.
- Completion requires a typed outcome AND evidence refs.
- Prerequisite forms: `blocked_by` (all must complete), `any_of` (one
  member of each group), `required_fact_ids` (verified facts with
  evidence).
- Revision-checked commits: stale expected-revisions are rejected;
  in-progress objectives cannot be dropped by a replan; completed
  objective outcomes cannot be rewritten.
- **Fact revocation reopens dependent work transitively** — through both
  fact edges and objective edges — while the audit history is preserved.
  The invalidated objective is marked `invalidated` with the reason,
  never silently deleted.
- **Scoped negative facts**: `plandag fact --polarity negative` records an
  absence claim ("no injection found") and refuses without `--scope
  surface=... method=...` — a negative claim holds only inside its
  observation envelope (surface examined, method used, optionally
  principal/mode/inputs). "Nothing found" is a fact about one bounded
  observation, never about the world; consumers must match the envelope
  before relying on it. Scope renders in `plandag status` so the bound
  stays visible.

## 8. Guard rules (`aizee guard`)

Banned patterns enforced mechanically — the doctrine as a scanner.

```
aizee guard scan [path]      # exit 1 on active violations
```

- `shell=True` / `os.system` outside allowlisted paths — command-
  injection vector.
- Blanket `# type: ignore` / `# pyright: ignore` without a rule code —
  hides future errors.
- md5/sha1 without `usedforsecurity=False` — the flag documents intent.
- `verify=False` — TLS validation off (CWE-295).
- `assert` in production paths — `python -O` strips them; use explicit
  raise.
- Waivers: `# guard-waive:<rule-id> <reason>` near the line — every
  waiver is on the record and auditable.

## Composition

The machines compose with the finish gate (workflow-75): a proof receipt
can cite `slop scan` and `guard scan` passes as evidence; the wired
standard demands the real runtime surface, which is exactly what output
bounds and step budgets protect in production loops; steering and HITL
are the operator surfaces for runs long enough to need them.
