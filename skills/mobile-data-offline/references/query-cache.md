# Query Cache & Server State

TanStack Query-style caches manage server state. They are not automatically durable offline databases.

## Core behavior to understand

- Queries are stale by default unless `staleTime` says otherwise.
- Unused cache is garbage-collected after `gcTime` (commonly five minutes by default, but verify project configuration/version).
- Retries commonly use exponential backoff; do not add another blind retry loop outside the client.
- Structural sharing preserves object identity where data did not change, reducing downstream renders.
- `staleTime: Infinity` and framework-specific static behavior are not the same concept in every version/adapter; verify exact semantics.
- Object key order does not affect deterministic hashing, but array order absolutely does.

## Key design

Use key factories:

```ts
export const issueKeys = {
  all: ["issues"] as const,
  lists: () => [...issueKeys.all, "list"] as const,
  list: (filters: IssueFilters) => [...issueKeys.lists(), filters] as const,
  details: () => [...issueKeys.all, "detail"] as const,
  detail: (id: string) => [...issueKeys.details(), id] as const,
};
```

Rules:

- Include every input that changes the server response.
- Namespace user/account-specific data.
- Keep serializable stable values in keys; do not include class instances/functions accidentally.
- Invalidation should use the narrowest correct prefix.

## Network modes and paused state

Verify exact adapter/version behavior. Conceptually:

- online-oriented mode pauses when offline
- offline-first may serve cache and attempt differently
- always mode may ignore network status

A paused query is not the same as first-load loading. UI must distinguish:

- first load in progress
- offline/paused with no data
- cached content present
- background refetch
- refresh error with cached content

## Mutations and optimistic updates

Two common optimistic patterns:

### UI-level optimism

Render `mutation.variables` as pending intent without rewriting the canonical cache immediately. Good for simple create/update feedback.

### Cache-level optimism

In `onMutate`:

1. cancel affected queries
2. snapshot previous cache
3. write optimistic cache
4. return rollback context

On error restore snapshot. On success invalidate or reconcile authoritative response.

Do not mix both accidentally or leave a fake object in cache after failure.

## Persistence

Persisted query cache requires a deliberate contract:

- what data may persist
- for which user
- encryption/sensitivity requirements
- eviction/retention
- logout/account-switch wipe
- hydration timing before redirects

MMKV/local storage persistence can improve startup, but it is not a consistency protocol.

## Common mistakes

- Duplicating server state into client stores and then inventing manual synchronization.
- Invalidating broad root keys after every mutation.
- Treating `data === undefined` as empty.
- Showing first-load spinner during every background refetch.
- Not preserving form drafts on failed saves.
- Cross-user cache leaks on shared devices.
- Assuming cache persistence equals offline-first sync.
