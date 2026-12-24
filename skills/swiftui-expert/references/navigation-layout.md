# SwiftUI Navigation, Layout & Platform Chrome

## Navigation

- Use `NavigationStack` with typed path state when programmatic navigation is needed.
- Keep navigation state serializable/restorable where the app supports state restoration.
- Use value-based `navigationDestination` for type-safe destinations.
- Give each screen a meaningful title, even if hidden visually.
- Prefer item-bound sheets/alerts/confirmation dialogs over boolean flags when the content depends on a specific value. Boolean-only presentation can race with changing data.
- Use sheet detents, grabber, scroll behavior, and dismissal semantics provided by the platform where available.
- Do not hand-roll navigation bars/back buttons unless there is a real product need.

## Split views and large screens

- Use `NavigationSplitView` for iPad/macOS/large-display master-detail behavior.
- Do not force a phone tab/stack layout onto iPad or large displays.
- Use adaptive column/sidebar behavior when the platform supports it.
- For foldable or unusual large-screen devices, design around safe/reserved regions and continuity rather than assuming a fixed rectangle.

## Safe areas and layout

- Use `safeAreaInset` for accessory toolbars/bottom bars instead of manual padding hacks.
- Never double-apply safe-area insets.
- Use `GeometryReader` sparingly; it reports container geometry, not universal truth, and can encourage layout fighting.
- Prefer layout primitives (`HStack`, `VStack`, `Grid`, `Layout`, frames, alignment guides) over manual coordinate math.
- Test Dynamic Type, text scaling, compact/regular size classes, RTL, and keyboard overlap.

## Liquid Glass / materials

When a design intentionally adopts modern iOS glass:

- Apply to chrome, not content.
- Do not stack glass-on-glass.
- Use system materials/styles rather than recreating blur manually.
- Keep one dominant tinted action per bar.
- Test over bright imagery, dark mode, scrolling content, and accessibility contrast.
- Do not imitate the effect on platforms where it is not native; design an honest fallback.

## Accessibility

- Use `Button` and semantic controls.
- Group related accessibility elements when a composite row/card is one action.
- Provide labels, hints, traits, and values where the visual state is not obvious.
- Respect Reduce Motion, Increase Contrast, Bold Text, Dynamic Type, VoiceOver, Switch Control, and Voice Control.
- Move focus meaningfully after navigation or dynamic insertion where appropriate.

## Common pitfalls

- Sheet content reads stale item state because presentation was boolean-only.
- Titles disappear entirely instead of being hidden properly.
- Large titles/safe areas are recreated with manual padding.
- Custom tabs lose system selection, keyboard, accessibility, and adaptation behavior.
- Layout works at default text size but clips at accessibility sizes.
