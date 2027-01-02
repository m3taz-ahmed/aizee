# Data retention inventory

aiZee is a control plane for LLM traffic, memory, and audit — what it stores
matters. This document inventories every persistent store: what lands in it,
whether content or metadata, the default posture, and how to delete it. All
paths are relative to the aiZee root unless noted.

## LLM traffic

| Store | Default | What is stored |
| --- | --- | --- |
| `state/context_telemetry.db` | On (silent-degrade if unwritable) | Per served LLM call: timestamp, provider, model, tier, path, outcome, token usage incl. cache splits, **byte sizes** of context segments, and metered cost. **No prompt, message, or tool content — sizes only.** See `docs/context-telemetry.md`. |
| LLM prompt/response bodies | **Never stored by the gateway** | `runtime/gateway_proxy.py` forwards payloads and measures them; it does not persist content anywhere. |

## Operational ledgers

| Store | Default | What is stored |
| --- | --- | --- |
| `state/audit.log` | On | Hash-chained, optionally Ed25519-signed audit entries: event type, actor, policy/budget decisions, action metadata. Values pass through key- and pattern-based secret redaction and length clipping — audit is an evidence trail, not a payload store. |
| `state/telemetry.jsonl` | On; `telemetry.enabled=false` in settings stops collection | Operational events: type, action, status, tokens, cost, project path. Metadata is redacted with the same shared secret redaction as the audit log. Rotates by size. |
| `state/events.jsonl` | On | Event-bus publications: typed channel payloads (orchestration signals, watchdog events). Payloads are small dataclass instances, not prompt content. |
| `state/budget.json` | On | Token/cost/call counters per scope and period, plus spend-quote state. Numbers only. |
| `state/spend_ledger.jsonl` | On | Hash-chained MONEY-01 spend records: quote → approve → charge amounts and action references. Financial metadata, no content. Deleting rows breaks the chain detectably. |
| `state/spans.jsonl` | On when tracing enabled | OpenTelemetry console-exported spans: operation names, timing, status. Tracing metadata. |
| `state/hitl` records (`decisions.jsonl`, `requests.jsonl`) | On | Human-in-the-loop approval requests and decisions with **redacted** action arguments. |
| `state/steering` records (`inbox.jsonl`, `archive.jsonl`) | On | Mid-run operator steering guidance — **operator-authored text**, archived in full before the inbox is cleared. |
| `state/handoff-ledger.jsonl` | On | Context-reset handoff notes: gated handoff/resume records with validation metadata. |

## Chat, memory, and lessons — **content-bearing**

| Store | Default | What is stored |
| --- | --- | --- |
| `state/chat_sessions.jsonl` | On when `aizee chat` is used | **Full chat content**: user and assistant message text, append-only, no automatic expiry or rotation. Treat as sensitive. |
| `Memory.md` / memory stores | On | Curated memory text written by memory-sync workflows — milestones, decisions, preferences. Content is what agents choose to record. |
| `state/experience-ledger.jsonl` | On when lessons are recorded | Harness-improvement lessons with cues, evidence references, and `NO_ENTRY` tombstones. Text authored by agents/operators. |
| `state/durable/` | On | Durable queue entries for deferred actions — action payloads as enqueued. |

## Proof and evidence artifacts — **content-bearing**

| Store | Default | What is stored |
| --- | --- | --- |
| `.task/proofs/<id>/` | Per project, on use | Proof receipts: commands run, **full captured command output** (`try-N.txt`), screenshots, before/after trees, RECEIPT.md. Output can contain anything the command printed. |
| Evidence packs (operator-chosen directory) | Explicit builds only | Copies of operator-selected files, hash-manifested and signed. Leak patterns reject common secret shapes, but the operator chooses the inputs. |
| `.task/reviews/`, `.task/plan.json`, `.task/classifications.jsonl` | Per project, on use | Review findings, plan graphs, classifications — authored analysis text. |

## Orchestration state

| Store | Default | What is stored |
| --- | --- | --- |
| `state/saga.db`, `state/workflow.db` | On | Saga/workflow orchestration state: step records, status, compensation metadata. Parameters of orchestrated actions can appear here. |
| `memory/store.db` (per project) | On when memory is used | Project memory store — curated memory entries. Content is what agents choose to record. |
| `brain/memory.db` (per project) | On when the brain layer is used | Brain-architecture memory; `aizee doctor` checks its schema drift. |
| `state/mcp_locks/` | On | MCP freeze manifests: server tool schemas and hashes. |
| `state/skill_lifecycle.json`, `state/harness-installs.json` | On | Skill install/lifecycle metadata. |
| `state/settings.json` | On | Operator settings. Never store secrets here — use the keyring-backed stores. |

## Security-testing credential stores — **the most sensitive store**

| Store | Default | What is stored |
| --- | --- | --- |
| `state/authmatrix-runs.jsonl` | Written only when an authorization-matrix run executes (the capability is off by default) | Blind run audit: timestamp, target host, endpoint/role counts, requests made, early-stop reason, per-class cell counts. **No credential values, no response bodies, no URLs beyond the host** — the matrix never serializes secret material by design. Delete the file to erase run history. See `docs/authmatrix.md`. |
| `state/session_vault.enc` | Exists only after the operator enables the vault in Dashboard → Settings → Security Testing **and** stores a session | Browser session cookies and authorization headers for authorized testing, encrypted with the shared key hierarchy. **This is the only store whose entire content is live credential values.** Blind-access by design: no API returns values — callers get labels, hostnames, entry names, and counts only. Atomic writes, owner-only permissions. Deletion: `aizee vault delete <label>` per session/host, or delete the file to destroy everything. Loss of `.encryption_key` makes it unrecoverable ciphertext. See `docs/session-vault.md`. |

## Secrets at rest

`state/.encryption_key`, `state/audit.key`, `state/audit_signing.key`,
`state/integrity.key`, `state/audit_sign.pem` are key material with
owner-only permissions (0o600 / icacls-restricted). They encrypt or sign
other stores — their loss means encrypted data is unrecoverable and signed
history cannot be verified; their exposure means the opposite. Back them up
and protect them accordingly.

## Retention and deletion

- **No built-in age-based expiry exists for any store.** Rotation exists only
  for `telemetry.jsonl` (size-based) — rotation caps growth, it does not
  guarantee deletion.
- **Chat content**: delete `state/chat_sessions.jsonl` (or prune lines by
  `session_id`) after confirming no active session. There is no CLI yet —
  deletion is manual and immediate.
- **Proof receipts**: `aizee proof drop` closes a proof but preserves it;
  delete `.task/proofs/<id>/` manually to erase. Deleting is destructive —
  receipts are the evidence trail.
- **Context telemetry**: delete `state/context_telemetry.db` or rows by age
  with any sqlite client. The store degrades silently if unwritable, never
  blocks traffic.
- **Audit log**: hash-chained — deleting rows breaks the chain and is
  detectable by design. Treat audit as append-only; retire by rotating the
  whole file and archiving the old one with its signing key.
- **Evidence packs**: delete the pack directory. Verification of any copy
  elsewhere is unaffected.
- **Budget/events/saga/workflow state**: safe to delete when idle; counters
  and in-flight orchestration state reset.

## Governance rules

1. Content-bearing stores are the exception, not the default: chat sessions,
   proof outputs, evidence packs, memory, durable payloads. Everything else
   is metadata, counters, or redacted ledgers.
2. New persistent stores must document themselves here in the same change —
   what, where, content or metadata, default, deletion path.
3. Never log secrets: ledgers redact by key and pattern, but redaction is a
   seatbelt, not a vault — do not design flows that put secrets into action
   metadata in the first place.
4. The gateway must never persist prompt or response content. Size-only
   telemetry is the sanctioned observability posture.
