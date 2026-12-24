# Expo Data Fetching, Offline & Auth Hydration

## Fetch/client posture

Prefer the platform/fetch-based client or the project's existing HTTP abstraction. Do not add axios merely out of habit. If axios already exists, respect project conventions and its interceptors.

A robust fetch wrapper:

- checks `response.ok`
- maps HTTP/network errors into typed errors
- attaches auth tokens securely
- supports cancellation with `AbortController`
- avoids leaking raw response/stack internals to users

## Four-state screens

Every data screen has at least four states:

1. loading
2. error
3. empty
4. content

Additional overlapping states:

- refreshing with existing content
- offline/paused
- unhydrated persisted state
- unsynced local mutation
- refresh error with cached content

Rules:

- Loading is not empty. Empty means the request resolved and returned zero items.
- Use `ListEmptyComponent` or a designed empty view with a relevant next action.
- Keep cached content visible during refresh failure and show a nonblocking retry affordance.
- In TanStack Query v5, distinguish `isLoading`, `isFetching`, `fetchStatus === "paused"`, and presence/absence of `data`.
- Gate redirects/shells on hydration of persisted auth/onboarding state.

## TanStack Query

Typical defaults are a product decision, not universal constants. Understand:

- `staleTime`: how long data is considered fresh
- `gcTime`: how long unused cache remains in memory
- retry count/backoff
- structural sharing
- network mode (`online`, `offlineFirst`, `always`) and paused fetch status

Use deterministic query keys. Object key order does not matter in hashing, but array order does. Build key factories instead of ad-hoc strings:

```ts
export const profileKeys = {
  all: ["profiles"] as const,
  detail: (id: string) => [...profileKeys.all, id] as const,
};
```

Namespace user-specific data when shared-device/account switching is possible.

## Mutations

- Disable repeat submission while pending.
- Preserve drafts on failure.
- Invalidate or update affected queries deliberately.
- Optimistic updates need rollback or explicit unsynced state.

Two optimistic strategies:

- UI-level optimism: use mutation variables to render pending intent.
- Cache-level optimism: write cache in `onMutate`, snapshot prior state, roll back on error.

Choose one; do not mix accidentally.

## Offline and cancellation

- Use NetInfo/connectivity state as input, not as the only source of truth. A network interface being up does not prove the API is reachable.
- Abort stale requests where correctness requires it, especially search/typeahead flows.
- Debounce user input before query execution.
- Treat paused queries as offline/prerequisite states rather than loading forever.
- If persisting query cache, define exactly what may persist, for which user, and when it is wiped.

## Secure auth token flow

- Tokens belong in `expo-secure-store`.
- Auth bootstrap should hydrate once, then expose a clear status: loading, unauthenticated, authenticated, error.
- Refresh-token logic must deduplicate concurrent refreshes.
- On logout, order cleanup deliberately: cancel queries, reset analytics identity, clear user-scoped cache, reset auth store, sign out, navigate.

## Environment variables

`EXPO_PUBLIC_*` values are bundled and public. Use them for API URLs/public configuration only. Never use them for service-role keys, private client secrets, or signing material.

## Common mistakes

- Spinner blink because refresh and first-load are treated identically.
- Blank white screen for empty results.
- Redirect flash on every cold start because auth hydration is not gated.
- Query cache leaking prior user data after logout.
- Retry loops that ignore cancellation/offline state.
- Secrets in `EXPO_PUBLIC_*` because “it is only environment configuration.”
