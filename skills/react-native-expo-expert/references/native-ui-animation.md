# Expo Native UI, Animation & Gestures

## Native UI first

Where the installed Expo SDK provides `@expo/ui`, prefer it for native controls such as:

- bottom sheets
- switches
- sliders
- pickers
- menus
- grouped form rows/fields

Do not automatically reach for web-like custom controls or cross-platform replicas when a native control exists.

Important distinctions:

- `@expo/ui` list-like grouped rows are not a virtualization primitive. For large dynamic data use `FlatList`, `FlashList`, or an equivalent virtualized list.
- Platform trees belong in `.ios.tsx` / `.android.tsx` files under components/screens, not inside route files.
- Bottom-sheet APIs differ across ecosystems. Do not pass gorhom-style props to Expo native sheets or assume identical dismissal semantics.
- Universal native UI availability varies by SDK and runtime. Verify Expo Go/dev-client/support matrix before relying on it.

## Motion architecture

There are effectively two runtimes to keep straight:

- React/JS runtime: state, business logic, rendering decisions
- UI runtime: high-frequency animation and gesture-derived values via Reanimated worklets

Rules:

- Use Reanimated for gesture-coupled/high-frequency motion.
- Do not use the legacy core `Animated` runtime as the default for new interactive animation.
- Keep gestures and gesture-derived animation on the UI runtime where possible.
- Bridge back to React only for discrete state commits, using the current bridge API for the installed Reanimated version (for example `scheduleOnRN` in current guidance; avoid deprecated bridge APIs).
- With modern React compiler/runtime interop, follow the library's `.get()`/`.set()` or current recommended access pattern rather than stale examples.
- Define gestures in stable memoized structures where required; do not recreate gesture graphs unnecessarily.

## Gesture setup

- `GestureHandlerRootView` must wrap the app/root layout before gesture-dependent components.
- Use the current gesture-handler hook/API version installed in the project; do not copy v2 examples into a v3 project.
- Use platform momentum/rubber-band behavior intentionally. Do not use linear physics for scroll-like release.

## Animation frequency and taste

- No hover assumptions on touch. Use pressed states.
- Frequency gate: if an action happens 100+ times/day, animation should be nearly invisible.
- Tabs generally should not slide dramatically; they switch context.
- Reserve expressive motion for rare transitions, onboarding moments, or meaningful object continuity.
- Ship reduced-motion variants with the animation.
- Test on a release build on the slowest supported device. Debug JS performance is misleading.

## Virtualized lists

Never attach entering/exiting layout animations blindly to rows inside virtualized lists. Recycling means rows are not stable screen objects. If row insertion/removal animation is needed, use library-supported keyed patterns and verify memory/frame behavior.

## Keyboard

Use a keyboard-controller library/pattern compatible with the project rather than relying only on `Keyboard.addListener` for complex form UX. Test:

- focused input visibility
- scroll position preservation
- keyboard dismissal on drag/tap where appropriate
- input accessory/toolbar behavior
- Android edge-to-edge/system insets
- focus return and validation errors

## Haptics

Use haptics for meaningful confirmation, selection, impact, or errors. Do not decorate every tap. Android and iOS haptic fidelity differ; simulated/limited behavior on one platform must not drive the design.

## Common traps

- Reanimated spring examples copied from the wrong major version.
- Momentum missing because gesture end velocity is ignored.
- Rubber-band behavior inconsistent with platform scroll physics.
- Reduced-motion setting ignored.
- Animating layout properties that cause expensive relayout when transform/opacity is sufficient.
- Judging fluidity in Expo Go/debug rather than release/dev-client builds.
