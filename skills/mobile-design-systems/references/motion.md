# Mobile Motion Design

Motion is feedback, spatial continuity, and hierarchy — not decoration. Design calm by default with one to three hero moments per product surface area.

## Frequency gate

Classify interaction frequency before choosing animation intensity:

| Frequency | Motion posture |
|---|---|
| 100+ times/day | Immediate, nearly invisible feedback; no flourish |
| 10-100 times/day | Short state feedback; simple continuity |
| 1-10 times/day | Moderate transitions and emphasis allowed |
| Rare/hero moments | Richer motion acceptable if purposeful |

Tabs, list rows, primary repeated actions, typing, and pull-to-refresh should never perform grand entrances.

## Motion principles

- Prefer spring/physics-based motion for interactive objects that can be interrupted.
- Prefer short curves for state changes that cannot be interrupted.
- Animate because state changed, not merely because a composable appeared.
- Preserve spatial continuity: element expands from where it came from, sheet comes from bottom, modal context remains visually related.
- Do not animate layout properties that trigger expensive relayout when transform/alpha can communicate the same change.
- Never let animation delay destructive confirmation or critical error visibility.
- Haptics, if used, should be sparse and semantically meaningful.

## Per-stack spellings

Use the platform API rather than hand-rolling physics:

- SwiftUI: `.smooth`, `.snappy`, `.spring`, `.interactiveSpring`, transaction/disabled animation for reduced-motion variants.
- Compose/Material 3: motion scheme tokens where available; spring damping/stiffness or standard easing tokens according to library version.
- Reanimated 4/Expo: duration-based spring spelling where the API supports it; otherwise configure damping/stiffness/mass explicitly. Keep high-frequency motion in worklets/UI runtime.
- Flutter: implicit animations for simple transitions, `AnimationController` + curves/springs for sequenced motion, Hero only with stable meaningful tags.

## Reduced motion

Reduced motion is not "no feedback." Replace movement with:

- instant or short crossfade
- static state change
- concise haptic where appropriate
- clear visual affordance

Implement reduced-motion variants in the same feature commit. Do not bolt them on later.

## Common motion tells

- Every screen uses a slide transition even when tabs should not slide.
- List rows use entering animations in virtualized lists, causing recycled-row chaos.
- Gesture release lacks momentum or uses unrealistic linear motion.
- Rubber-band/overscroll behavior is inconsistent with platform physics.
- Animation is only evaluated in debug mode on a fast desktop/simulator.
- Pressed states are absent while decorative enter animations are elaborate.

## Verification

- Test release build on the slowest supported device.
- Test interruption: tap/drag/back while animation is running.
- Test reduced-motion setting.
- Test 120Hz/ProMotion/high-refresh behavior where supported; do not assume all devices render at the same cadence.
- Measure dropped frames/hitches when animation is part of a performance complaint.
