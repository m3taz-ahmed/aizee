# Study — Betelgeuse (llama.cpp MoE inference fork)

**Date:** 2026-12-22
**Scope:** user-submitted repo `Betelgeuse-AI/Betelgeuse`; determine direct usability and transferable value for aiZee on the RTX 4050 Laptop / 6 GB VRAM / Windows host
**Clone dir:** `temp/betelgeuse-study` (depth-1, clean; purged after this evidence record)
**Studied commit:** `6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b` (main, 2026-12-21); release context v0.10.1 at `2e978aa`
**Personas:** ARCH primary; ML/PERF/SEC lenses
**External corroboration:** GitHub release notes/issues/PRs, Hugging Face model metadata, and one independent write-up. No independent benchmark reproduction exists yet.

---

## Executive verdict

Betelgeuse is a real engineering project, not just a README wrapper around llama.cpp. Its center of gravity is a set of CUDA/C++ memory-tiering systems for MoE inference: bounded expert residency, host/NVMe-backed compressed KV, elastic CUDA VMM allocation, adaptive speculative decoding, and a telemetry-rich server. The code is sophisticated and unusually honest about validation boundaries.

It is **not directly useful on the current aiZee host**. The accelerated paths are validated for Linux x86-64 + NVIDIA SM86 + 12 GB VRAM + 16 GB RAM. The local machine is Windows + SM89 + 6 GB VRAM. The Muse-Glimmer engine has a hard startup guard for exactly SM86 and at least 11,600 MiB free VRAM; Windows is explicitly unvalidated in v0.10.1; the Windows v0.10.1 binary currently has an open illegal-instruction crash report even on an RTX 4090/SM89 host.

The practical benefit is therefore:

1. **Reference architecture** for future local-inference work, not code to vendor into aiZee.
2. **Potential OpenAI-compatible provider** if a compatible Linux/SM86/12 GB machine or remote GPU box becomes available.
3. **Concrete design patterns aiZee can adopt cheaply**: verified model downloads, machine-aware auto-configuration, launch-profile discipline, schema-versioned telemetry, memory-governor control loops, honest qualification matrices, and lifecycle/signal handling lessons.

Do **not** install it as the local inference answer on the 6 GB RTX 4050. For that use case, upstream llama.cpp plus the already-registered `llama-swap` direction remains the safer path.

## Inventory

| Item | Evidence | Assessment |
|------|----------|------------|
| Repo shape | permanent standalone llama.cpp fork, MIT, ~1.4k commits, v0.10.1 | Real fork with deep core changes, not a thin shell |
| Qwen4-35B-A3B path | GGUF, BasinKV host-backed NVFP4 KV, DFlash2/Sagittarius-A draft | Innovative but SM86/12 GB/Linux-centered |
| Muse-Glimmer path | packed FQ4_G256/MT12 engine, BasinKV, DFlash2/SoloSpec | Very impressive, extremely model- and hardware-specific |
| Inkling 2 Mini path | native safetensors engine, routing oracle sidecars | Real native engine work; Linux CUDA SM86 only |
| Windows path | packages exist, but docs say unvalidated and acceleration absent | Not an adoption path today |
| Validation culture | PASS/PARTIAL/UNTESTED matrix, explicit capacity-vs-populated caveats | Strong positive example for aiZee release discipline |

## What is genuinely innovative

### 1. Host-backed compressed KV store (BasinKV / qsa-host)

Evidence: [`tools/qsa-host/qsa-host-store.h`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/tools/qsa-host/qsa-host-store.h#L40-L49) and [`#L273-L338`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/tools/qsa-host/qsa-host-store.h#L273-L338).

- Q4_0 and NVFP4 KV rows share a 576-byte/cell layout.
- NVFP4 rows are byte-compatible with the vLLM Qwen4 QSA writer: 128 packed E2M1 bytes + 16 E4M3 scales per 256-wide head row.
- Host pinned memory is the historical tier, with a small GPU hot tier and optional NVMe overflow.
- Supports generation-checked ownership, exact dirty-block writeback, sequence removal/copy, layer-streamed prefill, direct GPU-resident history, CUDA VMM growth, and transition from direct GPU history to host-backed overflow.
- Explicitly rejects context shift and state save/restore rather than pretending unsupported operations work.

This is the deepest reusable idea: memory hierarchy as a first-class inference subsystem. It is not portable Python-level code, but the design vocabulary transfers directly to any future local-model serving layer.

### 2. Bounded MoE expert cache

Evidence: [`src/llama-moe-cache.cpp`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/src/llama-moe-cache.cpp#L345-L470).

- Per-device expert banks with permanent and dynamic slots.
- Unified logical addressing across permanent/dynamic banks.
- LRU replacement, host backing, optional file/pread backing, staged copies, tier1 victim cache, CUDA events, and busy-slot victim probing.
- Telemetry per layer: hits, misses, CPU misses, H2D bytes, exposed waits.
- Optional CUDA VMM elastic resizing.

This is a serious implementation of the core MoE consumer-GPU problem: the total model is huge, but per-token expert demand is sparse. It avoids the cheat of dropping experts by treating PCIe/host memory as a cache hierarchy rather than as a slow static offload.

### 3. Memory governor

Evidence: [`src/llama-memory-governor.cpp`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/src/llama-memory-governor.cpp#L132-L275).

The governor is a priority-ordered control loop:

1. Grow GPU-resident KV history while a safety reserve remains.
2. Reclaim dynamic expert-bank capacity down to workload-specific floors.
3. Overflow to host-backed NVFP4 with a large hot cache.

This is a transferable control-plane pattern for aiZee: measure free memory before a batch, choose the least harmful degradation, preserve invariants, and log a structured ledger explaining the decision.

### 4. Adaptive speculative decoding cost model

Evidence: [`tools/server/server-context.cpp`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/tools/server/server-context.cpp#L1820-L1842) and [`#L5676-L5773`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/tools/server/server-context.cpp#L5676-L5773).

- Confidence-driven adaptive verification width for DFlash2.
- Uses measured draft/switch/verification costs and calibrated survival probabilities.
- Can fall back to width zero before or after drafting.
- Maintains cooldowns, EWMA acceptance, width histograms, and draft/verification timing.

This is more mature than fixed-width speculative decoding. The generalizable idea is not the CUDA implementation but the cost model: speculation is worthwhile only when expected accepted tokens per millisecond beat ordinary decoding.

### 5. Server telemetry and hardening

Evidence: [`tools/server/server.cpp`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/tools/server/server.cpp#L195-L207), [`server-context.cpp`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/tools/server/server-context.cpp#L8139-L8155), and [`server-http.cpp`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/tools/server/server-http.cpp#L113-L171).

- `/betelgeuse/telemetry` exposes schema-versioned JSON (`schema_version: 1`).
- Server state, memory, model, request, speculative, and hardware metrics feed an embedded dashboard and `bel-monitor` TUI.
- DNS-rebinding guard, CSRF/origin guard, CORS handling, API-key middleware, loopback/tool-exposure checks, and router-child browser rejection exist.

The security shape aligns with aiZee's local-server rules: loopback by default, explicit API key for exposure, origin checks on browser-mediated requests.

### 6. Launch profiles as reproducible operations

Evidence: [`scripts/qwen4/route-pipeline.sh`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/scripts/qwen4/route-pipeline.sh#L13-L59).

- Named profiles (`ordinary`, `managed`, `pull`, `reference`, `long`, `astra-long`) centralize complex environment and flag combinations.
- Uses a benchmark lock, refuses to start while the GPU is in use, and writes JSONL execution telemetry.
- Caveat: the script is still researcher-specific (`~/fluxaeros-data`, build-tree paths), so it is a pattern, not a reusable product artifact.

## What is mostly repackaged or inherited

| Area | Reality |
|------|---------|
| Generic GGUF inference | inherited llama.cpp capability; Betelgeuse adds little on unsupported hardware |
| OpenAI-compatible API | inherited/extended llama.cpp server surface |
| Hugging Face download flow | useful hardening, but conceptually standard pinned-download tooling |
| Dashboard/UI polish | good engineering, not the core innovation |
| Model branding | Qwen4, Muse-Glimmer, Inkling artifacts exist on Hugging Face; the engine is model-specific rather than a general MoE solution |

## Validation honesty and credibility notes

Positive signs:

- [`docs/final-qualification-matrix.md`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/docs/final-qualification-matrix.md#L1-L49) explicitly distinguishes PASS, PARTIAL, and UNTESTED.
- Windows packaging/runtime is marked UNTESTED in that matrix.
- Hardware docs say acceleration is validated only on the SM86 reference system and other SMs need source builds with no claimed performance: [`docs/hardware.md`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/docs/hardware.md#L8-L16).
- The README distinguishes capacity from populated validation: 512K is validated capacity; populated generation is validated only to 64K for the recommended Qwen4 target.
- Glimmer docs disclose that batch-one versus batched speculative execution is not universally equivalent and recommend `base` for ordinary decoding: [`docs/glimmer-server.md`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/docs/glimmer-server.md#L221-L224).

Important caveats:

- Qwen4 512K documentation says the full populated 128K/256K/512K benchmark is manual and not yet qualified: [`docs/betelgeuse-512k.md`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/docs/betelgeuse-512k.md#L3-L7).
- Host-store mode rejects context shift and state save/restore; multi-turn divergent prompts depend on recurrent snapshots or full re-ingest: [`docs/betelgeuse-512k.md`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/docs/betelgeuse-512k.md#L380-L408).
- The fast batched DFlash2 verifier is experimental and not bitwise-identical to sequential verification.
- The independent write-up found no independent verification of the author's byte-exact claims.

## Current maturity signals

Open issues/PRs checked on 2026-12-22:

- Issue #54: `betelgeuse run qwen4-35b-a3b` crashes because the wrapper passes server-only `--spec-draft-adaptive` to `bel-cli`. PR #55 proposes the minimal fix.
- Issue #56: terminating the Python wrapper can orphan `bel-cli`/`bel-server`, leaving ~11.5 GB VRAM allocated and causing the next run to OOM.
- Issue #58: Windows v0.10.1 CUDA13 package crashes immediately with `STATUS_ILLEGAL_INSTRUCTION` on an Alder Lake CPU + RTX 4090 SM89 before model load.
- Issue #57 is a feature proposal for bit/token exactness, reinforcing that exactness is still an open concern.

Other signals:

- `tools/server/tests/unit/test_betelgeuse_telemetry.py` still asserts version `0.9.0` while CMake is at `0.10.1` — test fixture drift.
- CUDA-heavy tests are mostly manual/hardware-dependent rather than a portable CI gate.
- The project has moved extremely quickly (October-December 2026), with substantial AI-assisted development. That is not inherently bad, but it raises the bar for operational verification before trusting it.

## Hardware fit for the aiZee host

| Constraint | Betelgeuse expectation | Local host | Verdict |
|------------|------------------------|------------|---------|
| OS | Linux x86-64 validated | Windows | blocked for accelerated paths |
| GPU architecture | SM86 prebuilt/validated; other SM needs source build | SM89 | unvalidated; binary packages target SM86 |
| VRAM | 12 GiB validated minimum; Glimmer requires >= 11,600 MiB free | 6 GiB | hard blocker |
| RAM | 16 GB validated | host-dependent, but VRAM already fails | not sufficient as a differentiator |
| Windows support | docs: not validated for v0.10.1; issue #58 crash | Windows | blocked |
| Generic GGUF | possible in principle | possible with upstream llama.cpp too | no unique benefit |

The Glimmer check is explicit: `prop.major != 8 || prop.minor != 6 || free_b < 11600 * mib` throws `Glimmer requires an idle 12 GiB SM86 device` ([`glimmer.cu`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/tools/server/glimmer/glimmer.cu#L239-L244)).

Qwen4 may be more flexible than Glimmer in theory, but the validated profiles and measured numbers assume 12 GB. The wrapper's own auto allocator computes expert cache from `VRAM - estimated weights - reserve`; on 6 GB this collapses to zero for the recommended Qwen4 quant, making the useful path unrealistic ([`betelgeuse.py`](https://github.com/Betelgeuse-AI/Betelgeuse/blob/6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b/tools/ux/betelgeuse.py#L579-L594)).

## aiZee integration map

| Pattern | aiZee today | Disposition |
|---------|-------------|-------------|
| OpenAI-compatible local endpoint | `runtime/gateway_proxy.py` already forwards `/v1/chat/completions` to `openai` providers with tiers and failover | Future integration if compatible hardware exists: add Betelgeuse as `kind: openai`, `base_url: http://host:port` (no `/v1` suffix), probably `tiers: [extraction]` first |
| Schema-versioned telemetry | aiZee has audit/turn-meter/gateway metrics but not one canonical inference telemetry schema | Adopt pattern when local inference lands: `schema_version`, timestamp, server state, memory breakdown, model identity, request metrics |
| Memory-governor control loop | aiZee policy/budget gates govern cost/actions, not VRAM-shaped serving decisions | Adopt conceptually in any local-model supervisor: reserve-first, degrade in priority order, structured ledger |
| Verified model downloader | installers/downloaders are single-purpose | Adopt pattern: pinned URLs/files, SHA256 manifests, resume, fail-closed checksum verification, no silent partial state |
| Machine-aware auto-config | `runtime/machine_profile.py` + drivers already adopted from apkstart study | Strengthen with Betelgeuse-style measured budgets: VRAM, RAM, CPU ISA, driver, free-not-total memory |
| Named launch profiles | skills/scripts exist, but complex services often rely on ad-hoc env vars | Adopt pattern: profile files/scripts as the only supported way to launch complex local inference configurations |
| Qualification matrix | eval harness and docs exist, but release evidence is distributed | Adopt a PASS/PARTIAL/UNTESTED matrix for hardware-dependent features and local-inference claims |
| Process lifecycle discipline | aiZee services/spawners already exist | Treat issue #56 as a design warning: signal forwarding, process groups, orphan reaping, and post-exit VRAM/resource verification are mandatory |
| Honest capacity-vs-populated benchmarks | aiZee eval culture is strong | Reinforce: never market allocation capacity as validated workload completion |

## Recommended use if compatible hardware appears

Only after a Linux x86-64 + SM86 + 12 GB VRAM machine is available:

1. Install v0.10.1 or later on that machine; verify package checksums.
2. Run its doctor/hardware checks and a smoke generation.
3. Run upstream llama.cpp as a control on the same model/context.
4. Measure: cold/warm prefill, ordinary decode, speculative decode, cancellation, memory high-water, orphan cleanup, tool-call correctness, long-context passkeys.
5. Use `--glimmer-mode base` or non-speculative ordinary mode for correctness-critical baselines; treat batched speculative modes as experimental.
6. If stable, configure aiZee gateway:

```yaml
providers:
  - name: betelgeuse-local
    kind: openai
    base_url: http://127.0.0.1:18080
    timeout: 120
    context_window: 262144
    tiers: [extraction]
```

Then route low-cost long-context extraction or summarization through it while keeping final reasoning on a stronger provider. Do not expose the server beyond loopback without API key/TLS or an SSH tunnel.

## What not to adopt

- **Do not vendor CUDA/C++ engine code into aiZee.** It is highly model-, architecture-, and CUDA-version-specific; maintenance cost is far outside aiZee's Python governance core.
- **Do not treat it as a general llama.cpp replacement.** On unsupported hardware it is worse or no better than upstream.
- **Do not rely on speculative batched output for correctness-critical agent actions** until bit/token exactness is settled.
- **Do not use the current Windows package.** It is explicitly unvalidated and has a live illegal-instruction report.
- **Do not expose it remotely without auth.** Loopback + API key/TLS/SSH tunnel only.

## Ranked adoption candidates for aiZee

1. **Reference-only catalog entry** — register Betelgeuse as a local-inference reference with hardware caveats; no runtime dependency.
2. **Gateway integration recipe** — document the future provider shape; implement only when compatible hardware exists.
3. **Telemetry schema pattern** — adopt schema-versioned inference telemetry if/when aiZee gains a local-model supervisor.
4. **Machine-profile strengthening** — use measured VRAM/RAM/driver/ISA budgets and fail-closed hardware unsuitability messages.
5. **Release/evidence matrix** — use PASS/PARTIAL/UNTESTED and capacity-vs-populated distinctions for hardware-dependent claims.
6. **Lifecycle audit** — ensure any aiZee-spawned inference server forwards termination signals, kills process groups, and verifies resource release after exit.

Rejected: direct installation on the RTX 4050 host, vendoring CUDA kernels, copying the model-specific Glimmer engine, and treating benchmark headlines as validated long-context production behavior.

## Licensing and provenance

- Root project: MIT (llama.cpp lineage).
- BasinKV integration: Apache-2.0, with license file vendored.
- Inkling/Strata components: MIT attribution files present.
- Model artifacts have their own licenses (notably Apache-2.0 for the main artifacts reviewed); model usage policies must be checked separately before redistribution or product use.
- No code was vendored into aiZee in this study.

## Cleanup record

The shallow clone was clean at HEAD `6ead97b5e6b67db10d8ab7ef3e816b1d69bc1b8b` and was purged after this report per aiZee temp-study policy. This document is the evidence record.
