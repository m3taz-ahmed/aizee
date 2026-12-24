# iOS Design Guidance

Use when designing iOS/iPadOS interfaces. These rules are directional; verify exact APIs against the app's deployment target.

## Platform posture

iOS users read chrome, motion, and haptics as product quality. Native correctness is not cosmetic. Prefer UIKit/SwiftUI system behaviors for navigation, sheets, toolbars, context menus, text selection, keyboard, drag/drop, and Dynamic Type before inventing replacements.

## Liquid Glass / material discipline

When targeting iOS versions with Liquid Glass-style materials:

- Use glass for chrome: navigation bars, toolbars, tab bars, sheets, floating controls.
- Do not use glass for ordinary content cards or large reading surfaces.
- Never stack glass on glass. Nested translucent layers create muddy contrast and false depth.
- Prefer semantic system materials and system-provided bar backgrounds over hand-blurred replicas.
- Do not build fake glass on Android or older iOS versions. Fallbacks should be honest materials/colors.
- If a compatibility opt-out exists for legacy UI during a platform transition, treat it as temporary. Do not architect new work around bypassing platform direction.
- Tint at most one primary action in a bar. Too much tint destroys hierarchy.
- Dimming/scrim strength must preserve legibility; test over colorful content, photos, and dark mode.

## Typography

Use Dynamic Type and the system type ramp unless brand typography is deliberate. Never freeze text at one size.

Typical iOS ramp categories:

- Large Title
- Title 1 / Title 2 / Title 3
- Headline
- Body
- Callout
- Subheadline
- Footnote
- Caption 1 / Caption 2

Use semantic roles instead of pixel sizes. Test accessibility sizes for critical flows and make truncation behavior intentional.

## Interaction and layout

- Minimum target size: 44x44 pt.
- Use system navigation back behavior and large-title behavior where appropriate.
- Respect safe areas, home indicator, keyboard avoidance, split views, and pointer/keyboard on iPad.
- Sheets should use system detents/grabber/scroll behavior rather than custom overlays.
- Context menus and previews are part of iOS navigation craft; do not hide essential destructive actions only inside undiscoverable menus.
- Haptics should confirm meaningful events, not decorate every tap.

## Visual hierarchy

- Use grouped lists and separators for settings/forms.
- Use cards only for meaningful objects, not as a universal container.
- Use SF Symbols with correct rendering mode/weight; do not mix unrelated icon families casually.
- Use semantic colors (`label`, `secondaryLabel`, `systemBackground`, `secondarySystemBackground`, separator, fill, tint) so dark mode and accessibility adjustments work.

## Store-quality bar

Before release, run a pre-submission product-quality pass:

- Does the app have enough native functionality and durable value to avoid looking like a thin web wrapper or template clone?
- Is the first-run value visible before sign-in/paywall where possible?
- Are screenshots/metadata consistent with actual UI?
- Is account deletion available when required?
- Are permissions explained in context and only requested when needed?
