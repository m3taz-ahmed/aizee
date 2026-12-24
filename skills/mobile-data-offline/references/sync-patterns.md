# Offline Sync Patterns

Offline-first sync is a protocol design problem, not a retry loop. Write down ownership, conflict resolution, deletion behavior, and migration interaction before implementing.

## Core model

A typical local-first system has:

- local database as user-visible source of truth
- outbound pending operations or dirty-row tracking
- inbound server change feed/watermark
- tombstones/deletion events
- conflict policy
- sync metadata table(s)
- migration/version metadata

## Pull-then-push vs push-then-pull

Two common flows:

- **pull then push:** reduce chance of pushing based on stale state; simpler for last-writer-wins server truth.
- **push then pull:** surface local writes quickly and resolve server acceptance immediately; can conflict more often if remote state changed.

Neither is universally correct. Choose based on server authority and collaboration frequency. Do not copy WatermelonDB or any other library protocol blindly without understanding server support.

## Change tracking

WatermelonDB-style systems teach useful concepts even when not using the library:

- track row status (`synced`, `created`, `updated`, possibly deleted)
- track changed columns for field-level behavior
- use local IDs for unsynced records
- server returns authoritative IDs/timestamps/version metadata
- first sync is a distinct bootstrap case

Column-level client-wins conflict resolution can be useful when users edit independent fields. It is dangerous when fields have cross-field invariants.

## Conflict policies

Choose deliberately:

| Policy | Use when | Danger |
|---|---|---|
| Server wins | Server is authority; local cache is disposable | User can lose offline edits silently |
| Last writer wins | Simple personal data, low collaboration | Clock skew/lost updates |
| Field-level merge | Independent fields edited offline | Cross-field invariant violations |
| Operational transform/CRDT | Collaboration-heavy data | Complexity and backend requirements |
| Manual conflict UI | High-value user data | UX burden, must be designed |

Never silently discard user work without a deliberate policy.

## Time and ordering

- Do not trust client wall-clock timestamps as sole ordering authority.
- Prefer server monotonic versions/revisions/timestamps.
- If using `last_modified`, server must update it monotonically for every mutation.
- Account for clock skew and equal timestamps.
- Store watermarks exactly as opaque server cursors where possible rather than parsing them.

## Deletes

- Use tombstones or authoritative deletion events.
- Missing rows in a partial payload are not proof of deletion.
- Purge tombstones only after all affected clients can no longer need them, or according to server retention contract.

## First sync and replacement sync

Define the exact meaning:

- fresh account bootstrap
- first login on a new device
- reinstall with preserved local data
- account switch
- server-side data reset
- local schema corruption/replacement sync

Replacement sync is a last-resort recovery path, not the routine solution to protocol bugs.

## Migration interaction

Sync protocol versions and local schema versions interact. When local migrations alter meaning, decide whether:

- pending rows migrate and remain pending
- watermarks survive
- a full re-pull is required
- server compatibility is versioned

Test migration with unsynced writes present.

## Sync UX

Expose states honestly:

- synced
- syncing
- offline
- pending changes
- sync failed retryable
- conflict/user action needed

Do not pretend local writes are server-persisted if they are queued.

## Minimum test matrix

- first sync empty/non-empty account
- offline create/update/delete then reconnect
- concurrent multi-device edit
- server delete while offline edit exists
- retry after partial failure
- logout and account switch
- schema migration with pending operations
- clock skew/duplicate retry/out-of-order response
