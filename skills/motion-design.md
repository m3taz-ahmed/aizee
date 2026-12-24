---
name: motion-design
always: true
description: Motion Design Auditor — animation quality from 3 designer perspectives with severity-ranked findings. Do not use for building GSAP animations — use `gsap-animated-frontend` instead. Do not use for building scroll-driven sites — use `scrolltide-ai-studio` instead.
triggers:
  - motion design
  - motion
  - animation
  - ui animation
  - micro-interaction
  - microinteraction
  - page transition
  - view transition
  - scroll animation
  - بارالاكس
  - تمرير
  - سكرول
  - smooth scrolling
  - scrollytelling
  - parallax
  - framer motion
  - rive
  - lottie
  - أنيميشن
  - انيميشن
  - حركة

---
[SKILL] motion-design
[OBJ] Audit and elevate UI motion design for purpose, choreography, and accessibility across 3 expert perspectives.
[RULES]
1. [REQ] Emil Kowalski Perspective — Subtle & Purposeful:
   - Animations must be subtle, not flashy — the user should feel them, not notice them.
   - Use spring physics over linear easing for a natural, organic feel.
   - Motion should guide attention, not demand it.
   - Prefer opacity and transform over layout properties (width, top, margin).
   - Duration should feel instant — if the user notices the duration, it is too long.
   - Every transition must have a clear cause: state change, user action, or data load.

2. [REQ] Jakub Krehel Perspective — Choreography & Stagger:
   - Entrance animations should choreograph elements in sequence, not all at once.
   - Stagger items 50-100ms apart, maximum 5 items staggered — beyond that, animate as a group.
   - Define clear entrance (fade-up, scale-in) and exit (fade-down, scale-out) patterns.
   - Exit animations should be faster than entrance — users want dismissal to feel snappy.
   - Coordinate parent-child relationships — child animates after parent settles.

3. [REQ] Jhey Tompkins Perspective — Delight & Surprise:
   - Inject micro-interactions that reward engagement (button press, toggle spring, hover lift).
   - Use surprise sparingly — unexpected animation on first interaction creates delight; on every interaction it becomes noise.
   - Add easter-egg-level detail for power users (konami code, long-press reveals).
   - Interactive elements should respond within 100ms to feel immediate.
   - Delight must never block or delay the user's primary task.

4. [REQ] Timing Checklist:
   - UI element transitions: 200-400ms.
   - Page / section transitions: 400-600ms.
   - Micro-interactions: 100-200ms.
   - Loading states: 300ms minimum delay before showing spinner (avoid flash).
   - Exit animations: 30-50% faster than entrance.
   - Stagger interval: 50-100ms, max 5 items staggered individually.

5. [REQ] Easing Checklist:
   - Entrance transitions: ease-out (fast start, slow end — element arrives gently).
   - Exit transitions: ease-in (slow start, fast exit — element leaves decisively).
   - Interactive / feedback animations: spring physics (natural overshoot and settle).
   - Avoid linear easing except for continuous loops (spinners, progress bars).
   - Avoid ease-in-out for UI transitions — it feels sluggish at both ends.

6. [REQ] Choreography Checklist:
   - Stagger interval 50-100ms between items.
   - Maximum 5 items staggered individually — group the rest.
   - Parent animates before children.
   - No more than 2 simultaneous animation layers (e.g., background + foreground).
   - Coordinate shared-element transitions (list item to detail view) — match position and scale.

7. [REQ] Purpose Checklist:
   - Every animation must serve a function: spatial orientation, feedback, status change, or attention guidance.
   - If removing the animation does not degrade UX, it is decorative and must be opt-in.
   - No animation on static informational content.
   - Loading animations must reflect actual progress when available, not fake motion.

8. [REQ] Accessibility Checklist:
   - Respect prefers-reduced-motion: reduce — disable or replace non-essential animations with instant transitions.
   - No vestibular triggers — avoid large-scale parallax, rapid zoom, horizontal auto-scroll, full-screen rotation.
   - No content flashing more than 3 times per second.
   - Auto-playing animation longer than 5s must have pause, stop, or hide control.
   - Reduced-motion fallback must convey the same information (instant state change instead of animated).

9. [REQ] Severity Rankings:
   - CRITICAL: Vestibular triggers (parallax, rapid zoom, auto-scroll) with no reduced-motion fallback.
   - HIGH: Janky animation (fps drops below 50) or animation with no functional purpose that blocks interaction.
   - MEDIUM: Wrong timing (too slow >600ms for UI, too fast <100ms for page), wrong easing direction.
   - LOW: Polish issues — inconsistent stagger, missing spring physics, decorative animation without opt-in.

[CMD] Platform selection (2026):
- Prefer native CSS/WAAPI first for simple transitions, scroll-linked progress, and compositor-friendly motion; add JS libraries only when orchestration, physics, gestures, or complex sequencing justify the cost.
- Same-document View Transitions are Baseline Newly available since Oct 2025 (`document.startViewTransition`, `view-transition-name`, `view-transition-class`, `match-element`); use progressive enhancement and respect reduced motion.
- CSS scroll-driven animations reached cross-engine Baseline Newly available after Firefox 159; wrap advanced use in `@supports` when supporting older browsers.
- Motion for React is the current successor to Framer Motion. Install `motion` and import `motion/react`; do not add new `framer-motion` dependencies. Motion 15.x is current as of Dec 2026; verify the project lockfile before coding.
- GSAP current stable line is 3.15.x (3.15.1 as of Dec 2026). Use it for complex timelines, ScrollTrigger, SVG/canvas/WebGL orchestration, and cases where browser-native primitives are insufficient.

[CMD] GSAP: `npm i gsap`
- Use `gsap.context()` for scoping animations to a component and cleanup.
- Use `gsap.timeline()` for choreography and staggered sequences.
- Use `ScrollTrigger` only when CSS scroll-driven animation cannot express the interaction.
- Use `gsap.matchMedia()` for reduced-motion and responsive handling.
- Docs: Context7 `/gsap/gsap`; verify exact installed version before implementation.

[CMD] Motion for React: `npm i motion`
- Import with `import { motion } from "motion/react"`; migration from Framer Motion is usually an import/package rename, but verify breaking changes against the installed major.
- Use `<motion.div>` with `animate` / `exit` props for declarative animation.
- Use `AnimatePresence` for exit animations on unmount.
- Use `layout` prop for shared-element/layout transitions.
- Use `useReducedMotion()` or platform media queries for accessibility-aware animation.
- In server components/Next.js, prefer `import * as motion from "motion/react-client"` where appropriate to reduce client JavaScript; use `motion/react` for standard client React.

[CMD] CSS/WAAPI Animations:
- Prefer `@keyframes` + `animation` for simple loops; `transition` for state changes.
- Use `transform` and `opacity` only for high-frequency movement; animating geometry/paint properties causes layout or paint cost.
- Use `will-change` sparingly and only for elements likely to animate within ~200ms; overuse wastes memory/compositor resources.
- Use scroll timelines (`scroll-timeline`, `view-timeline`, `animation-timeline`) for scroll progress when supported, with a static or simplified fallback.
- Query `@media (prefers-reduced-motion: reduce)` to disable or simplify.
- Avoid animating `width`, `height`, `top`, `left`, `margin`, `padding` unless the visual requirement is impossible with transforms/FLIP.

[CMD] Flutter/native motion:
- Use implicit animations for simple state transitions, explicit `AnimationController` only when control/looping/physics is required, and `TickerProvider` cleanup discipline.
- Use Rive for state-machine-driven vector animation. Rive Flutter stable is 0.14.x; 0.15.x is a dev migration line — verify exact pub versions and migration status before production use.
- Measure with Flutter DevTools frame raster/UI timings; motion quality is a performance budget, not decoration.
