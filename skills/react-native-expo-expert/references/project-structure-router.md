# Expo Project Structure & Router

## Project structure posture

For new Expo projects, a scalable structure is usually:

```text
app/ or src/app/        routes and layouts only
src/screens/            screen bodies and screen-private pieces
src/components/         shared components
src/features/           optional feature modules
src/lib/ or src/core/   clients, theme, utilities
```

Rules:

- Routes are thin. They compose screen implementations; they do not own large feature bodies.
- Never co-locate reusable components/types/utilities in `app/` or `src/app` merely because imports are convenient.
- Ensure a route matches `/`; it may be inside a group such as `app/(tabs)/index.tsx`.
- Use kebab-case file names and extension-free imports where platform resolution is used.
- Use platform files for platform-specific implementation (`component.ios.tsx`, `component.android.tsx`) outside the route tree.
- Do not restructure an existing project just because a template prefers a different layout. Migrate only when asked or when it is part of the task.

## Provider composition

Order providers deliberately. Common outer-to-inner shape:

1. gesture-handler root
2. error boundary/reporting wrapper
3. query client provider
4. theme/navigation provider
5. auth/session hydration gate
6. application shell

Do not render protected navigation decisions before auth/onboarding state has hydrated.

## Expo Router rules

- Use `_layout.tsx` files to define stacks, tabs, and shared screen options.
- Use `Link` from `expo-router` for navigation; use `router` APIs when imperative navigation is genuinely needed.
- In SDK versions where Expo re-exports React Navigation compatibility APIs, use `expo-router/react-navigation` rather than direct `@react-navigation/*` imports for those covered APIs.
- Always remove old route files when moving/restructuring navigation; stale files remain routable.
- Use typed routes when enabled; do not stringify every path into untyped constants if the project has type safety.

## Native navigation craft

Prefer platform-native navigation behavior:

- native stack transitions and titles
- modal/form-sheet presentations instead of fake overlay modals
- context menus and link previews on iOS where appropriate
- toolbar/header search support where the platform exposes it
- native tabs when the SDK and product shape support them

Example concepts:

```tsx
<Stack.Screen name="modal" options={{ presentation: "modal" }} />

<Stack.Screen
  name="sheet"
  options={{
    presentation: "formSheet",
    sheetGrabberVisible: true,
    sheetAllowedDetents: [0.5, 1.0],
  }}
/>
```

Use `contentStyle: { backgroundColor: "transparent" }` only when the underlying platform/material design calls for it; transparency is not a generic styling trick.

## Tabs and grouped routes

A common shape:

```text
app/
  _layout.tsx
  (index,search)/
    _layout.tsx
    index.tsx
    search.tsx
```

Group routes can share one stack while multiple tab entries push common screens. Keep group names intentional and stable because deep links/typed routes depend on structure.

## Search and headers

Prefer platform-provided header search when appropriate instead of placing a web-like input under a fake header. Verify behavior on both platforms; iOS and Android header capabilities differ.

## Auth gating

Use route protection/navigation guards supported by the project SDK rather than scattering manual redirects in every screen. The guard must wait for hydration. Deep links to gated content need deterministic behavior: either store the intended destination and resume after login, or land on a clear unauthenticated state.

## Common mistakes

- Components in route files that become accidental routes or complicate code splitting.
- Redirecting before MMKV/SecureStore hydration completes.
- Copying React Navigation examples verbatim without checking Expo Router SDK-era imports.
- Fake modal overlays instead of native `presentation` modes.
- Missing `/` route or broken deep-link root.
- Tabs that recreate state because the layout/provider hierarchy is unstable.
