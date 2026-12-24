# Android Design Guidance

Use when designing Android interfaces with Material 3 / Material 3 Expressive. Verify exact component availability against the app's Compose Material library version.

## Platform posture

Android design is not iOS design with different colors. Respect edge-to-edge, system bars, predictive back, Material motion, ripples, navigation bar/bottom app bar conventions, large-screen adaptation, and platform permission/background behavior.

## Material 3 and expressive motion

- Use one coherent motion scheme per product. Do not mix standard, expressive, iOS-like, and custom spring physics in unrelated components.
- Prefer theme tokens for color, type, shape, elevation, and motion rather than ad-hoc values.
- Expressive motion should emphasize important transformations and spatial continuity; it should not make high-frequency controls feel loose or slow.
- Springs should be perceptible but controlled. High-frequency actions need short, stable responses; hero transitions can use richer motion.
- Provide reduced-motion behavior that preserves state clarity while removing nonessential movement.

## Layout and targets

- Minimum target size: 48x48 dp.
- Use adaptive layouts at wide widths. Do not lock orientation or force a phone layout on tablets/foldables at 600dp+ unless the product requirement is explicit.
- Support edge-to-edge. Protect important content and controls from status/navigation bars using insets.
- Predictive back means navigation state must be coherent before the gesture completes; avoid destructive or ambiguous back behavior.
- Use Material ripple/pressed indication; do not replace all feedback with scale/opacity.

## Components and hierarchy

- Use `NavigationBar`, `NavigationRail`, or `NavigationSuiteScaffold` according to width and product structure.
- Use top app bars with correct scroll behavior instead of fake headers.
- Use bottom sheets, dialogs, menus, snackbars, and FABs according to Material semantics.
- Use tonal surfaces and elevation intentionally. Dark theme elevation/shadow behavior differs from light.
- Use Material Symbols or a coherent icon family. Do not mix unrelated icon systems casually.

## Typography

Use the Material type scale roles (`display`, `headline`, `title`, `body`, `label`) rather than raw `sp` values. Respect font scaling and line-height behavior.

## Android-specific QA

- edge-to-edge with gesture and 3-button navigation
- predictive back across nested navigation and modals
- smallest/largest font scale
- dark theme and dynamic color where enabled
- tablet/foldable width classes
- keyboard insets
- release build with minification/resource shrinking
- low-end device performance and motion smoothness
