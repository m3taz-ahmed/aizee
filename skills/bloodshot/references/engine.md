# Extend the engine

Read [the architecture]](https://github.com/anomalyco/bloodshot/blob/dev/ARCHITECTURE.md), [the gate]](https://github.com/anomalyco/bloodshot/blob/dev/AGENTS.md#the-gate), [the style guide]](https://github.com/anomalyco/bloodshot/blob/dev/docs/style.md) and [the glossary]](https://github.com/anomalyco/bloodshot/blob/dev/docs/GLOSSARY.md). Begin with one caller, one example input and one observation that would prove the change worked.

## Find the owner

`./scripts/bloodshot catalog "sdf_mesh" --limit 3 --json` returns the signature, source and summary. Open the declaration and its `///` contract. Read a nearby test. For live engine limits, materials, transfer, camera and environment variables, run [probe](../../../src/cli/probe.blood) via `./scripts/bloodshot probe --json` (builds on demand; optional `--section all|limits|materials|transfer|camera|env`). If an example in search results is unfamiliar, check `./scripts/bloodshot list --names` before trying to build it.

| Change | Start here |
|---|---|
| Reusable math, lens, geometry or field | [core](../../../src/core/), [camera](../../../src/stage/camera/), [geometry](../../../src/geometry/), [shading](../../../src/shading/), [noise](../../../src/core/noise/) |
| Picture, text or audio primitive | [Stage](../../../src/stage/frame.blood), [text](../../../src/stage/text/), [audio](../../../src/audio/) |
| Rule or report | [verify](../../../src/verify/check.blood), [rules](../../../src/verify/rules.blood), [sound integration](../../../src/host/capture/verify_scene.blood) |
| Parameter, CLI or reader | [bindings](../../../src/host/commands/params.blood), [film flags](../../../src/host/commands/command.blood), [dispatch](../../../src/host/commands/cli.blood), [SceneReader](../../../src/host/capture/scene_reader.blood) |
| New tool | Write it in Blood. Keep the entry small like [qa](../../../src/cli/qa.blood), driver in [host](../../../src/host/qa/qa_cli.blood), computation below. Run via `./scripts/bloodshot qa` (wrapper-managed tools `audio`, `movie`, `qa`, `sheet`, `image`, `probe` and `daylight` build into `target/.bin/` so output folders like `target/qa` never collide; directory targets are refused with exit 1), or build directly with `./scripts/bloodshot build src/cli/qa.blood`. |
| Shot-specific solvers and films | [studies](simulation.md#the-study-shelf), [flagship](../../../src/examples/flagship/) |

The [manifest](../../../src/package.blood) orders `core → scene → verify → host → leaf`. Code and tests can use earlier batches. Put shared logic low enough for every consumer. Add new folders to the owning batch. `pkg/` is the pinned upstream snapshot. Change a package upstream.

## Trace a pixel

Follow a film constructor → `Painter.draw` → [eval_scene_frame_into](../../../src/stage/eval.blood) → frame buffers → [capture](../../../src/host/capture/render_loop.blood) → [post passes](../../../src/host/capture/capture_post.blood) → [encoder](../../../src/host/encode/encoder.blood). Find the first disagreement between an expected value and the one crossing that boundary.

- Specify units, origin, valid range, neutral default, color space, alpha convention and failure behavior. Keep the warm frame path allocation-free. Preserve `t_ns → Frame` for evaluation, verification, seeking and rendering.
- A [layer effect](../../../src/stage/effects/contract.blood) packs a tag and up to 15 finite parameters. Include time and seed if they matter. Check stride, alignment and padding in both languages, register the Metal pass and list its source. Check the actual support and fallback on other hosts; Linux and Windows lower custom shader stamps in C23 and need only `glslc` at runtime (no C compiler; `BM_*` `#define` directives accept integer `u`/`U` and decimal or scientific float literals with optional `f`/`F`; see [stamp README]](https://github.com/anomalyco/bloodshot/blob/dev/src/linux/stamp/README.md)).
- Include every visible input in [frame identity](../../../src/host/capture/frame_hash.blood). Test identity, one changed field, repeated frames, a backward seek, a cut and a disocclusion. For a cache, test a missing entry, corruption, changed source bytes and an interrupted write.
- For a recorded performance, capture committed world poses before culling. Keep stable IDs, bind geometry, units and source time. A viewer should be able to request a late frame first.

**Boundary test:** [frame_to_ns](../../../src/core/time.blood) floors the rational boundary. `ns_to_frame` returns the last frame whose integer boundary is at or before t. [cut_frame](../../../src/core/shot_window.blood) returns the first at or after a cut. Test the boundary and each neighboring nanosecond at several rates. For audio, use absolute source times and count samples per channel.

## Locate a stall

| Last evidence | Next isolation |
|---|---|
| No build | Check the verb in `help`, the film in `list --names` and [setup]](https://github.com/anomalyco/bloodshot/blob/dev/docs/setup.md). Verify `BLOOD_BIN` and `BLOOD_STD_STORE` point to a matching pair. On macOS `lsof target/.compiler.lock` shows open descriptors. The file alone says nothing about ownership. |
| Stale project or tracking host | With `BLOODSHOT_PREBUILT_ONLY=1`, use `./scripts/bloodshot warmup` for those hosts. Build individual films separately. |
| Binary starts, no `render: starting` | Check asset paths, voice WAVs and construction cost. A film can construct the scene even for `--help`. Isolate `verify`, then a small shuttered still. A bare film can open a window. |
| First exposure slow | Compare setup, first and warm reads in one [batch](iteration.md#batch-the-pictures). Inspect [GPU diagnostics](rendering.md#change-one-cost-at-a-time) (`BLOODSHOT_GPU_INFO=1` logs `trace: stages` with `setup_ms`, `blas_ms`, `accel_ms`, `photon_ms` and `air_ms`, plus `cinema: grade` with `grade_ms` on macOS). Repeated launches repay startup costs. On a cold macOS Metal binary archive, the two all-branches `BsControlGeneric` tests take ~176 s to compile (~7 s warm, and can exceed 300 s under parallel load); `./scripts/bloodshot check` defaults `BLOOD_TEST_TIMEOUT_MS=600000` on macOS when unset, and direct `./scripts/bloodshot test` runs can pass `--timeout 600` or `BLOOD_TEST_TIMEOUT_MS=600000`. |
| Later exposure or close stalls | Read stderr for the last frame and encoder error. Isolate that exposure and a short range. Check space for scratch and final output. `render --timeout` takes whole positive seconds after build; a timeout exits 124. |
| Process waits for input | `project preview` and supported `take` previews read JSON lines on stdin. Send a complete line, read the reply and copy the picture before the next request. |

## Prove the change

`--only` matches a path substring among files containing tests. Select the caller when the primitive has no tests.

```sh
./scripts/bloodshot test --only src/geometry/sdf/sdf3d.blood
./scripts/bloodshot test --only src/verify/qa_tests.blood
```

Run the relevant command. Use `./scripts/bloodshot dag` for batch changes and `./scripts/bloodshot static` for layout and hygiene. For shader, layer, text, effect or path-tracer changes run `./scripts/bloodshot pictures` on macOS and inspect the differences. Run `./scripts/bloodshot check` once at the end for the full gate. Report which checks actually ran.
