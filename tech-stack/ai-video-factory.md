# AI Video Factory — Agentic Video Production Reference

Verified from the upstream repository on 2026-12-05. Upstream: `https://github.com/ersinkoc/AI-Video-Factory`, MIT license, repository version `0.7.8` in root `package.json` (README banner may lag behind).

## What it is

AI Video Factory is an open-source, agent-orchestrated video production system that turns a topic, footage, YouTube source, or motion-graphics brief into publishable narrated videos and Shorts. It combines Claude/ACP agents, media-provider routing, human approval gates, quality scoring, caching/cost controls, and Remotion rendering.

## Requirements

- Node.js 24+
- pnpm 11
- FFmpeg
- signed-in Claude Code or `ANTHROPIC_API_KEY`
- optional provider keys: fal, Gemini, ElevenLabs
- optional: Docker for Postgres/Redis/S3, yt-dlp for YouTube analysis, Manim + LaTeX for math boards

Quick start:

```powershell
git clone https://github.com/ersinkoc/AI-Video-Factory.git
cd AI-Video-Factory
pnpm install
Copy-Item .env.example .env
pnpm ys doctor
pnpm ys render-demo
pnpm studio
```

Studio runs at `http://localhost:3100` and intentionally has no login; keep it bound to trusted local/network contexts.

## Production modes

1. **Episode from a topic** — narrated animated video in vector, living-stills, mixed, or fully generated modes; 64 style packs; multilingual narration; publishing package and optional vertical Short.
2. **Short from your footage** — up to 20 uploaded videos/images; frame/transcript analysis; editable beat-based edit; 9:16 render with captions/text/music.
3. **Shorts from a YouTube video** — scene/transcript/replay analysis of a video the user owns; ranked Short candidates become editable footage-Short episodes.
4. **Motion-graphics film** — brief-driven kinetic type, charts, diagrams, cards, particles, simple 3D, rhythm sheet, synthesized score; no people/drawings; optional narration.

## Practices worth adopting in aiZee work

- **Stage-gated production:** style → story/script approval → concept approval → voice → shots → keyframes/clips → timeline → preview approval → render → package → short → review.
- **Idempotent/resumable stages:** save state after each sub-step; rerunning resumes rather than duplicating paid work.
- **Cost-first routing:** estimate before paid calls, cache by content hash, centralize provider fallback/ranking, and separate model-agent spend from media-provider spend.
- **Blind visual review:** a reviewer first states what it sees without being told the asset name; a separate gate scores recognizability/reference faithfulness.
- **Evidence-bound quality:** preview evidence, rendered-output measurements, editorial review, and human decisions remain distinct; a successful render is not approval.
- **Review-before-render threshold:** draft frames below the quality bar are replanned; unresolved failures require explicit human approval.
- **Benchmark fixtures:** freeze inputs/media/manifests before comparing quality runs; verify hashes before/after; separate technical measurement from editorial scoring.
- **No runtime skill illusion:** tool-free JSON agents must not claim they searched registries, invoked external skills, or rendered external projects unless a real pipeline operation did so.

## Integration posture for aiZee

Treat AI Video Factory as an external specialized production system, not as a library to vendor wholesale into aiZee. Use it when a user wants a local/open-source end-to-end factory with Studio approvals and Remotion output. Use aiZee skills/workflows for briefs, scripts, prompt engineering, brand governance, compliance, channel packaging, and measurement around it.

Do not copy upstream files without license-preserving, deliberate vendoring. Prefer linking/cloning upstream, pinning a commit/release, and documenting provider keys, cost, and content-rights responsibilities.

## Risks and duties

- Provider/model output requires rights, licensing, disclosure, and platform-policy review.
- Generated likeness/voice requires consent and provenance controls.
- YouTube downloading/short extraction is only for content the user owns or has rights to use.
- Cost estimates are not invoices; monitor actual provider spend.
- Studio has no authentication; do not expose it publicly.
- AI review scores are advisory evidence, not truth; human approval remains required for publication.
