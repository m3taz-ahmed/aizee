# The Blood ecosystem — repos, tooling, community

Snapshot: 2027-01-01, against Blood **v0.0.30**. Source: cloned repos at shallow depth + `blood-watch` data (2026-12-24: **1,362 tracked Blood repos, 878 owners, ~41.5M lines of Blood** — 1,351 community repos; ~100-590 new repos/day post-launch). Verify before relying on numbers; the ecosystem moves daily. Live tracker: `anomalyco/blood-watch` (deployed instance publishes hourly JSON/CSV).

## Core language repos

| Repo | What | Notes |
|---|---|---|
| `anomalyco/blood` | The language: self-hosting compiler (LLVM native + WASM), stdlib, ~100 first-party packages, CLI, LSP, docs | 4.16M lines of Blood (largest Blood codebase); 34.5k★; default branch `dev`; MIT; v0.0.19 first public tarball, v0.0.30 current skill snapshot. Areas: `compiler/` (1.65M lines), `pkg/` (1.57M), `std/` (508k), `apps/` (366k). Ships `skills/blood/SKILL.md` — the canonical agent skill (mirrored in aiZee). Releases: `v0.0.x` tarballs with SHA256SUMS; `install.sh`/`install.ps1` in `tools/install/`. Docs: `docs/guide/*.md` topic cards + `blood guide <topic>` offline |
| `anomalyco/tree-sitter-blood` | Tree-sitter grammar (generated parser mirror) | For editors/highlighting |
| `anomalyco/blood-textmate` | TextMate grammar `source.blood` | VS Code-class editors |
| `anomalyco/zed-extensions` | Zed editor extensions | Includes Blood support |
| `anomalyco/homebrew-tap` / `scoop-bucket` | Distribution | `brew install anomalyco/tap/<x>`; Windows scoop |

## Blood toolchain & infra (written in Blood)

| Repo | What | Key facts |
|---|---|---|
| `anomalyco/thorn` | Package manager + build system for CLI tools, **written in Blood**, JavaScript recipes | Installs versioned tools (`thorn run node@22`, `thorn install postgres`); Linux/macOS/Windows x64; immutable per-version dirs; embeddable as a Blood library (typed package API) |
| `anomalyco/thorn-packages` | Default thorn registry | One dir per package; `default.js` recipe reads `thorn.version`; `resolve.js` for the index; build-from-source rule, never hardcode versions |
| `anomalyco/bpack` | Build Linux OCI images from Dockerfiles **in Blood** — no Docker/BuildKit/daemon | Static binary; runs RUN via Linux namespaces; `lib/oci` is a reusable `caps: []` Blood package |
| `anomalyco/casket` | Native build isolation (Linux/macOS/Windows) in Blood | One cooperative build in a fresh workspace; no daemon/images; prototype — not a security boundary |

## Apps & frameworks written in Blood (anomalyco org)

| Repo | Lines of Blood | What |
|---|---|---|
| `anomalyco/blood-web` | — | **The web framework** (v4, targets Blood 0.0.30): SSG/SSR/streaming/islands/live/SPA in pure Blood. Zero-import WASM islands (`bw_call`, no wasm-bindgen); zero-marker hydration; tiered JS 0 B → ~10.6 KB br boot; typed RPC, auth (Argon2id/OAuth PKCE), sync/CRDT (`pkg/crdt` Eg-walker + Peritext-style rich text), websockets, Cloudflare Worker contract (`BWW2`: D1/R2/cron). Dev server with state-preserving HMR. Layout: `pkg/web/{,slots,docs,runtime,auth,http,dev,build,cli}` |
| `anomalyco/bloodshot` | big | **Code-first film studio**: 3D modeling, MetalRT path tracing, simulation (fluids/cloth/fracture/hair), 2D motion graphics, compositing, editing, sound mastering — films compile to ~5 MB native binaries, deterministic per-frame. Ships `skills/bloodshot/` (mirrored in aiZee). CLI: `catalog`, `verify`, `render`, `qa`, `--set` params |
| `anomalyco/blood-sound` | big | **Code-first sound studio**: physically modeled instruments (209 catalog entries), 240 SFX presets, 130 FX, DAW plugins (CLAP/VST3/AUv2/LV2 — 130 plugins from one zero-alloc static lib), voice synthesis/repair/prosody, composition (`Piece`/`Score`/MIDI). Ships `skills/blood-sound/` (mirrored in aiZee) |
| `anomalyco/bleed` | ~285k (88% of repo) | **Design tool in the browser** (bleed.build): layout + photo editing + live shaders + code on one canvas, humans and agents together. Compiled to WASM for web, native for desktop (mac/win/linux alpha). Ships `skills/bleed-design/SKILL.md`. Agent docs: bleed.build/llms.txt |
| `anomalyco/switchblade` | — | Native keyboard launcher (mac/win/linux), signed + self-updating; apps/files/clipboard/answers/window management |
| `anomalyco/crypt` | 157k | Local-first mail client: server per machine, apps as windows; desktop (Metal/wgpu/D3D12) + browser UI, `inboxctl` CLI, MCP server, zero built-in AI |
| `anomalyco/thermite` | 120k | Infrastructure as code for agents: describe infra in JS/TS, preview-before-touch, resume after interruption; Blood library in `blood/` |
| `anomalyco/psychoscript` | 87k | Confined, resumable JavaScript interpreter: bytecode VM, no ambient access, suspend→bytes→resume; used by baku/opencode tooling for untrusted model/plugin code |
| `anomalyco/isocast` | 30k | OBS alternative: scenes/sources, ISO per-source recording, half OBS's CPU on Mac, CLI + MCP control, obs-websocket compatible |
| `anomalyco/baku` | 15k | Agent-first headless Blender: warm daemon, CLI + MCP, bpy API in JavaScript (Psychoscript, no Python) |
| `anomalyco/hex` | 11k | Local voice dictation mac/win/linux (partially Blood) |
| `anomalyco/blood-p2p` | — | **Pure-Blood WebRTC P2P transport** replacing iroh for opencode/deadbolt: STUN/TURN/ICE/DTLS 1.2/SCTP full RFC stack, sans-IO core (`test_caps: []`, zero unsafe/FFI), BFS model-checked with `pkg/verify`, 33-mutant break gate, pairing tokens, relay server in prod at p2p.anoma.ly; native C-ABI (`cdylib`) + freestanding WASM wrappers |
| `anomalyco/blood-discord-bot` | small | Zero-dependency Discord REST v10 MCP server in Blood; stdio + `--http` modes, MCP 2026-07-28 native; token only via `curl -K -` stdin — exemplary security posture |
| `anomalyco/blood-watch` | — | Ecosystem tracker (this data's source), itself pure Blood + WASM client; dedupes `.blood` files across repos, hourly counts |
| `anomalyco/blood-benchmarks` | 53k | Benchmark suite vs Rust/C/C++/Go/Zig with honesty contract (`METHODOLOGY.md`): ABBA/random ordering, ≥10 runs, parity checks, NOISY disclosure. Highlights: JSON up to 1.43× vs C/C++, image decode 3.24× vs libpng, honest-losses section. Blood `--release` = LLVM `-O3` since v0.0.15 |

## Notable community repos (top by size, Dec 2026)

Community ≠ anomalyco — vet quality yourself. The pattern to notice: **large-scale ports validate the language** (compilers, databases, game engines).

| Repo | What |
|---|---|
| `cardotrejos/blood-esp32` | ESP32-S3 Xtensa target for Blood (embedded!) |
| `umararshad4/blood-projects` | Apple Silicon dev toolkit, 63 Bolt commands |
| `vjeux/stlaplus` | Line-by-line port of TLA+ tools (SANY, TLC, PlusCal) — by vjeux |
| `ericjuta/omb` | oh-my-pi terminal coding agent rewritten in Blood |
| `maria-rcks/b3code` | T3 Code rewritten in Blood |
| `MarrowMC/marrow` | Minecraft mod loader, live reload |
| `six-tech/BAdk` | Port of adk-rust v3.1.0 — 51 capability-isolated packages |
| `smolcars/bloody-tsc` / `simon-marcus/ts-blood` | TypeScript 7 compiler ports to Blood (two independent!) |
| `voidfab/bloodmagic` | GPU UI lib, plugin architecture, single-source shaders |
| `magndotcc/sanguinite` | Minecraft Java Edition server in Blood |
| `spacemandev-git/bones-games-engine` / `tinrab/bitey` | AI-native game engines (native + WebGPU) |
| `Varethic/openai-blood` | OpenAI-compatible API SDK |
| `adonm/duckblood` | Vectorized columnar OLAP SQL engine, pure Blood |
| `grierj/blood-sqlite` | SQLite in pure Blood, ordered index scans |
| `nicosuave/iceblood` | Iceberg-native analytics engine |
| `polentino/pokeblood` | Pokemon Red rebuilt, browser WASM |
| `carterworks/wristfeel` | Ristar (Genesis) emulator native+browser |
| `didntchooseaname/focus` | Markdown/Obsidian vaults in a native app |
| `intentic/intentic` | Open-source workspace for coding agents |
| `ZainW/mrow` | PR review queue, native Mac app |
| `7ebastian/sound-library` | Semantic sound library CLI with CLAP embeddings |

## Adjacent anomalyco projects (NOT Blood, but often integrated)

These are the org's pre-Blood flagships — mostly Rust/TS. Blood is becoming their implementation language over time (see crypt/thermite/isocast above), but these remain non-Blood:

- `opencode` (238k★, Rust) — the open-source coding agent; blood-p2p replaces its iroh transport; `opencode-rune` desktop client
- `sst` (26k★, TS) — full-stack apps on your own infra; `ion` moved into it
- `opentui` (14k★) — terminal UI library (TS)
- `rune` (15k★, Rust) — native UI framework; apps: graft, hokum, clip, spaceman. **Note:** Blood's own `pkg/ui` is the Blood-native equivalent — don't confuse the two
- `openauth`, `models.dev`, `darkline` (PDF), `rift`, `tear` (deterministic simulation testing), `strobe` (perf measurement), `browse`/`browser-control` (agent browser driving), `phonecall`, `deadbolt`, `flicks`, `furiten`, `wrath`, `openmono` (font)

## Working with the ecosystem — practical rules

1. **Versions pin everything.** Every repo above pins a Blood toolchain (`workspace.blood` → `toolchain:` or `scripts/blood-rev`). blood-p2p pins v0.0.28, bloodshot/blood-sound target 0.0.30, blood-watch 0.0.22, discord-bot 0.0.22. Mismatched toolchain = syntax errors everywhere. `blood toolchain use` or `BLOOD_TOOLCHAIN=X.Y.Z`/`BLOOD_TOOLCHAIN_AUTO=1`.
2. **First-party deps** come from the blood repo itself: `Dep { name: "x", source: .Blood }`, pinned by commit + BLAKE3 in `package.lock`; `blood pkg fetch` pulls them.
3. **The canonical agent entry point** for any Blood repo: its `AGENTS.md` + `skills/*/SKILL.md` if present. Blood repos are built agent-first.
4. **Windows:** everything is more experimental. Blood itself works (Clang+MSVC+SDK needed); bloodshot/blood-sound ship no Windows binaries (build from source, "experimental"); switchblade ships signed Windows builds; crypt desktop is D3D12.
5. **Distribution channels:** `anoma.ly/release/<product>/<channel>/...` JSON + install scripts (ed25519/sig verification), homebrew tap, AUR `-bin` packages, npm for a few (thorn, psychoscript).
6. **When building something new in Blood**, mine these repos for patterns before writing from scratch — especially: blood-p2p (sans-IO verification discipline), blood-watch (pure-Blood WASM client + CLI), blood-discord-bot (minimal MCP server), crypt (large app architecture), blood-web examples (web tiers).
