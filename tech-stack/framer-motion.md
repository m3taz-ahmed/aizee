[TECH] framer-motion / Motion for React
[OBJ] React animation standards for the current Motion package. Framer Motion is the legacy name; new projects should use `motion` and import from `motion/react` unless the lockfile proves a legacy constraint.
[RULES]
1. [REQ] `[VER-01]` Read `package-lock.json`/`pnpm-lock.yaml` before implementation. If the project uses legacy `framer-motion`, migrate deliberately; do not mix legacy and current package imports without a migration boundary.
2. [CMD] New install: `npm install motion`; React import: `import { motion } from "motion/react"`. Vue uses the separate `motion-v` package.
3. [REQ] Components: Use `motion` components; `AnimatePresence` for unmounting; `layout`/`layoutId` for shared layout transitions.
4. [REQ] Performance: Animate `transform` and `opacity` first. Motion's hybrid engine uses native browser animation APIs where possible and JS fallback for springs/gestures/interruption; still measure real frames.
5. [REQ] A11y: Respect reduced motion (`useReducedMotion` or platform media queries) always. Reduced output must preserve the same state information.
6. [REQ] Server components: prefer `import * as motion from "motion/react-client"` where appropriate in Next.js App Router; otherwise isolate client boundaries with `"use client"` and minimize shipped JS.
7. [REQ] Platform primitives: same-document View Transitions and CSS scroll-driven animations are Baseline Newly available in modern engines; use native primitives when they are simpler than library orchestration, with progressive enhancement. For scroll interaction choice beyond Motion itself, load `tech-stack/scroll-interactions.md`.
8. [PROHIBIT] Do not add new `framer-motion` dependency for greenfield work. Do not use `latest`/floating versions. Do not animate layout properties when transform/opacity can express the effect.
