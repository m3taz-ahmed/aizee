[TECH] scroll-interactions / scroll-driven web animation
[OBJ] Version-aware reference for building websites that react to scroll: native scroll behavior, smooth scrolling, pinned scenes, parallax, scrollytelling, horizontal reels, scroll-scrubbed media, progress, infinite/virtualized scrolling, and custom scrollbars. Use this as the library landscape and decision layer; use `skills/scrolltide-ai-studio/SKILL.md` as the production runbook for high-end scroll-driven sites.
[RULES]
1. [REQ] `[VER-01]` Read the project lockfile before choosing packages or version-specific guidance. This file is a landscape/reference, not permission to install everything.
2. [REQ] Prefer the simplest primitive that can express the interaction. Order of choice: semantic/native scrolling and CSS -> IntersectionObserver/CSS scroll-driven animations -> Motion scroll values -> GSAP ScrollTrigger -> specialized scrollytelling/media/3D libraries.
3. [REQ] Never break basic scrolling. Keyboard, screen-reader, find-in-page, anchor navigation, mobile touch, browser back/forward, zoom, printing, and reduced-motion behavior must keep working.
4. [PROHIBIT] Do not scroll-jack unless the product requirement explicitly demands a controlled scroll scene. If smooth scrolling is used, preserve native input feel, keep content accessible when JS fails, and provide a reduced-motion native path.
5. [REQ] High-end scroll scenes should use one scroll loop or one orchestration owner. Do not run Lenis's own `requestAnimationFrame`, GSAP's ticker, framework state updates, and independent section loops in competing ways.
6. [REQ] Do not put scroll progress through React state per frame. Write transform/opacity/style imperatively or use MotionValues/GSAP ticker/native animation timelines.
7. [REQ] Every scroll effect needs a static or simplified fallback for `prefers-reduced-motion`, plus mobile/performance validation. Vestibular triggers (large parallax, rapid zoom, rotation, forced horizontal motion) need explicit justification.

## Scroll interaction taxonomy

| Type | Use when | Preferred implementation | Risks |
|---|---|---|---|
| Native document scroll | Content-first pages | semantic HTML + anchors + sticky elements | none when preserved |
| Reveal-on-enter | cards, sections, feature blocks | CSS `animation-timeline: view()` or IntersectionObserver | overuse/noise |
| Scroll progress bar | reading position, chapter progress | CSS `scroll()` timeline or Motion `useScroll` | meaningless decoration if duplicated |
| Sticky/pinned scene | product story, hero sequence, visual chapter | CSS `position: sticky` for simple cases; GSAP pin for complex | mobile height, layout jump, accessibility |
| Scrubbed timeline | progress directly tied to scroll position | CSS scroll-driven animations for simple; GSAP `scrub`; Motion target offsets | must finish cleanly; no dead zones |
| Parallax layers | depth/mood in editorial/hero sections | CSS transform scrub or GSAP; subtle only | vestibular discomfort, paint cost |
| Horizontal scroll reel | gallery, timeline, product sequence | native horizontal overflow for simple; GSAP pinned horizontal for cinematic | discoverability, wheel mismatch, mobile |
| Scrollytelling steps | journalism/case studies where each step changes visual state | Scrollama or explicit IntersectionObserver state machine | stale library tradeoff, content fragmentation |
| Scroll-snapping slides | full-page presentations, immersive decks | CSS `scroll-snap` for simple; fullPage.js for controlled product need | hijacking, keyboard/mobile conflicts |
| Smooth/inertial scrolling | premium editorial/cinematic sites | Lenis, integrated with GSAP ticker when needed | input latency, reduced motion, anchor behavior |
| Infinite/loading scroll | feeds/catalogs | pagination or virtualization first; IntersectionObserver sentinel | SEO/history/accessibility; never for critical unique pages by default |
| Virtualized scrolling | very long lists/grids | TanStack Virtual/react-window class tooling | not an animation tool; measurement complexity |
| Scroll-scrubbed video/canvas | product films, frame sequences | canvas/frame sequence with strict preload/performance budget; ScrollTrigger or scroll engine | memory, mobile bandwidth, decode jank |
| Scroll-driven Lottie/Rive | illustrated product/brand scenes | advance animation frame/state machine from scroll progress | asset size, decoding, reduced-motion fallback |
| WebGL/3D scroll camera | immersive scenes and product configurators | React Three Fiber/drei ScrollControls or custom scroll loop | GPU cost, fallback, input complexity |
| Custom scrollbars | dense apps or branded panels | CSS scrollbar properties first; OverlayScrollbars/SimpleBar only when needed | do not hide affordance or harm usability |
| Scroll velocity effects | subtle skew/pixelation/energy effects | derived from scroll delta in one loop; clamp aggressively | motion sickness, noise, performance |

## Library landscape verified 2026-12-05

| Package | Observed state | Role | Guidance |
|---|---:|---|---|
| `motion` | 15.0.1, 2026-12-04 | React/JS animation; `useScroll`, `useTransform`, `useSpring` | Current default for React component-level scroll-linked motion. Use `target`, `container`, `axis`, `offset`; do not put progress in state. |
| `lenis` | 1.3.30, 2026-12-01 | smooth scrolling | Current package. For GSAP integration drive Lenis from GSAP ticker, call `lenis.on('scroll', ScrollTrigger.update)`, use `lagSmoothing(0)`, and disable smoothing for reduced motion. |
| `@studio-freight/lenis` | 1.0.42, 2024-03-17 | old Lenis namespace | Legacy package name. Do not add to greenfield projects; migrate deliberately to `lenis`. |
| `gsap` + ScrollTrigger | 3.15.x stable line | complex timelines, pinning, scrub, horizontal scenes, batch reveals | Best for complex orchestration. Use `gsap.matchMedia()` / ScrollTrigger media handling, cleanup/revert, reduced-motion conditions. |
| `locomotive-scroll` | 5.1.2, 2026-12-02 | smooth scrolling + viewport detection/parallax | Package has fresh releases again, but evaluate carefully against Lenis before adoption; do not assume legacy v4 docs match v5. |
| `scrollama` | 3.2.0, 2022-06-17 | scrollytelling steps via IntersectionObserver | Still conceptually useful but stale; prefer explicit IO state machines for new framework-heavy apps unless compatibility is proven. |
| `react-scroll-parallax` | 3.5.0, 2025-09-28 | React parallax helpers | Useful for simple React parallax; avoid for complex pinned scenes where GSAP/custom engine gives more control. |
| `react-intersection-observer` | 11.0.1, 2026-08-26 | React viewport detection | Good primitive for reveal/step logic; not an animation engine by itself. |
| `fullpage.js` | 4.0.41, 2026-03-04 | fullscreen snap-scrolling pages | Powerful but opinionated and license-sensitive for commercial use; prefer CSS scroll-snap unless controlled slides are essential. |
| `@tanstack/react-virtual` | 3.14.32, 2026-12-03 | virtualization for huge lists | Use for performance in long feeds/tables; not a scroll-animation library. |
| `lottie-web` / `lottie-react` | 5.13.0 / 3.1.2 | After Effects JSON playback | Can be scroll-scrubbed by seeking frames; budget decode/render cost and provide static fallback. |
| `@rive-app/react-canvas` | 4.42.0, 2026-12-03 | Rive React runtime | Drive inputs/state machines from scroll progress; verify exact runtime version and asset licensing. |
| `@theatre/core` | 0.7.2, 2024-05-19 | timeline/motion editing | Interesting for editor-driven motion, but stale enough that new adoption needs proof-of-concept. |
| `@react-three/drei` | 10.7.9, 2026-09-25 | R3F helpers including scroll controls patterns | Use for WebGL/3D scenes only; not a substitute for DOM scroll animation. |
| `overlayscrollbars` | 2.17.1, 2026-11-17 | custom scrollbars | Use only for app-like panes where native scrollbar behavior is insufficient. |
| `simplebar` | 6.3.3, 2025-11-09 | custom scrollbars | Similar caution; CSS first. |
| `aos` | 2.3.4, 2018-10-03 | legacy animate-on-scroll | Treat as legacy. Do not adopt greenfield; replace with CSS/IO/Motion during refactors. |
| `scroll-out` | package landscape uncertain | legacy reveal effects | Treat as legacy unless lockfile already contains it. |

## Decision matrix

1. Simple reveal/progress: CSS scroll-driven animations where Baseline support is acceptable; otherwise IntersectionObserver plus class toggles.
2. React component scroll progress: Motion `useScroll` + `useTransform`; compose with `useSpring` only when smoothing is desired.
3. Pinned cinematic sequence, horizontal scroll, complex scrub timelines, SVG/canvas orchestration: GSAP ScrollTrigger.
4. Premium smooth scrolling across the whole page: Lenis, but only after confirming anchors, reduced motion, keyboard/touch, and framework integration.
5. High-end marketing/storytelling page: use `skills/scrolltide-ai-studio/SKILL.md`; it already contains shipped-build patterns, one-loop engine guidance, checkpoints, and screenshot verification.
6. Journalism-style stepper: explicit IntersectionObserver state machine first; evaluate Scrollama only if its API exactly fits and staleness is accepted.
7. Massive list/feed: virtualization and pagination semantics first; decorative animation second.
8. Fullscreen slide deck: CSS scroll-snap first; fullPage.js only when controlled sections/license/mobile behavior are acceptable.
9. 3D camera scroll: custom scroll loop or R3F/drei patterns; keep DOM content usable without WebGL.

## Canonical integration snippets

### Motion scroll progress

```jsx
const ref = useRef(null)
const { scrollYProgress } = useScroll({
  target: ref,
  offset: ["start end", "end start"],
})
const opacity = useTransform(scrollYProgress, [0, 0.2, 1], [0, 1, 1])
return <motion.section ref={ref} style={{ opacity }} />
```

### Lenis + GSAP ScrollTrigger ownership

```js
const lenis = new Lenis({ autoRaf: false })
lenis.on('scroll', ScrollTrigger.update)
gsap.ticker.add((time) => lenis.raf(time * 1000))
gsap.ticker.lagSmoothing(0)
```

Use one owner for the frame loop. Cleanup the ticker listener, Lenis instance, and ScrollTriggers on unmount/route change.

### Reduced motion gate

```js
const mm = gsap.matchMedia()
mm.add({ reduceMotion: '(prefers-reduced-motion: reduce)', noPreference: '(prefers-reduced-motion: no-preference)' }, (context) => {
  if (context.conditions.reduceMotion) {
    // Render final/static states; do not pin, scrub, zoom, or parallax.
    return
  }
  // Create scroll effects here.
})
```

## Verification checklist

- Test desktop wheel, touch scrolling, keyboard arrows/space/page keys, Home/End, anchor links, zoom 200%, mobile viewport resizing, browser back/forward, and RTL where applicable.
- Capture screenshots or video at multiple scroll checkpoints, not just the hero. For Scrolltide-style work follow `skills/scrolltide-ai-studio/checks.md` and its scrollshot loop.
- Measure long tasks, dropped frames, memory growth, image decode cost, network waterfall, and interaction latency. Do not claim smoothness from code inspection.
- Test reduced motion and forced-colors/high-contrast modes.
- SEO-critical content must exist in HTML and remain accessible without scroll completion.
- Scroll effects must not move focus away from the user's reading position or trap keyboard users.
