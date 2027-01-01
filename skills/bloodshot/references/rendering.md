# Noise, fireflies and slow frames

Measure a bright edge, a quiet shadow and the fastest move. Keep one fixed-budget reference. Compare the same frame and a short run of adjacent frames. A clean still can hide crawling noise.

## Direct-light preview on wgpu

For lighting and blocking on Windows or Linux, try these `Trace3D` settings with `BLOODSHOT_TRACE=wgpu`. Keep the shot's lights and environment. For unevenly lit scenes, compare `BLOODSHOT_LIGHT_TREE=1` with `auto` (see below).

```blood
let preview = Trace3D {
    spp: 24u32, bounces: 1u32, denoise_passes: 1u32,
    adaptive_error: 0.0, air: Air3D {}
}
```

One bounce loses indirect fill and skips the [thin-glass reflection split](materials.md#clear-thin-glass-on-wgpu). `Air3D {}` removes air extinction and shafts. Restore depth and atmosphere before judging interiors. Time adjacent frames and cuts separately: a new shader variant can still pause for compilation.

**Dark shadows shimmer at low spp?** Compare consecutive frames without temporal history. At the same sample cap, try `adaptive_error: 0.0` to prevent [early stopping](../../../src/linux/trace/gpu/trace.wgsl.inc) near `min_spp` (default 8); this can cost more samples. Compare two spatial passes with one (`denoise_passes: 1u32`) or zero for raw 8 spp blocking. Fewer passes can leave finer grain in place of moving blotches.

For glossy floors, test `Trace3D.filter_glossy: 1.8` on a multi-bounce render (softens indirect highlights). For fine normal-map sparkle, try `Material3D.specular_aa: 0.8` (`0..1`); check for lost highlight detail. Raise spp if the shadow still crawls.

## Change one cost at a time

After [installing Celadon](first-film.md#lesson-2-turn-a-rim-into-a-volume--scene3d), try these MetalRT exposures. Each environment assignment affects just that command.

```sh
BLOODSHOT_GPU_INFO=1 BLOODSHOT_SPP=32 BLOODSHOT_ADAPTIVE_ERROR=0 \
  ./target/celadon --size 640x360 --scale 1 --stills target/fixed --at f56,f57,f58 --json
BLOODSHOT_GPU_INFO=1 BLOODSHOT_SPP=32 BLOODSHOT_ADAPTIVE_ERROR=0.03 \
  ./target/celadon --size 640x360 --scale 1 --stills target/adaptive --at f56,f57,f58 --json
```

| [Override](../../../src/gpu/pathtrace_overrides.h) | Meaning | Check |
|---|---|---|
| `BLOODSHOT_SPP=1..1024` | Camera samples per pixel. Also caps minimum, opaque and edge budgets. | Check the rim, reflection and dark return. `--shutter-samples` controls a separate outer loop. |
| `BLOODSHOT_BOUNCES=1..32` | Path depth. | Compare the inside of the cup. Too little depth loses indirect fill and can blacken glass. |
| `BLOODSHOT_ADAPTIVE_ERROR=0..0.5` | Relative error target. Zero disables early termination. | Leave room above `Trace3D.min_spp` (default 8). A smaller tolerance requires a tighter estimate. |
| `BLOODSHOT_FILTER_GLOSSY=0..10` | Path roughness regularization, off at **0.0**. | Try 1 against 0. Smoother glossy returns can suppress rare bright paths at the cost of biased, softer reflections. |
| `BLOODSHOT_LIGHT_TREE=auto\|0\|1` | SAOH many-light BVH on all four backends: MetalRT, Linux/Windows CPU, `wgpu` and Vulkan (default **auto**). | `auto` enables at `>= 16` finite lights (matching `0` below 16); `0` uses a flat CDF; `1` forces it on for `>= 1` finite light. `BLOODSHOT_LIGHT_TREE=1` can also reduce noise with `< 16` lamps when lamp power or distance is very uneven. Invalid values fail cleanly. |

[Trace3D](../../../src/scene/scene3d.blood) defaults to 32 spp, 8 bounces and zero adaptive error; a film can override them. A fixed `sample_key` helps line up comparisons. Check another seed before accepting a subtle difference. Use `[pixels × spp × outer taps]` as a first cost estimate, then time it.

To vary outer shutter taps per cut in one pass, pass `--shutter-range START..END:N` (half-open 0-based frame indices, `N` in `1..=16`, repeatable or comma-separated, overlaps rejected; falls back to `--shutter-samples` outside any range). It applies to `--render`, `--stills`, `--still` (when covered or with `--match-render`) and `--crop`, and records the canonicalized schedule in `--resume` metadata (omitted when unset so existing manifests stay identical). For 2D PNG overlays, `--still --transparent` and `--stills --transparent` preserve straight-alpha RGBA across hosts (including flat Linux stills that otherwise clear to the opaque theme tint); `Scene3D` and linear EXR plates stay opaque (`alpha = 1.0`). With `CanvasSpec { deep: true, .. }`, `--still`, single-view `--stills` and full-frame `1x` `--crop` write true 16-bit straight-alpha sRGB RGBA PNGs and fail closed on readback errors on macOS, Linux and Windows. On macOS, multi-frame 8-bit `--stills` PNG batches encode in parallel (up to 4 workers and 64 MiB in flight, atomic temp-and-rename). `--stills --resume` clears a sibling `.resume.json` when `--crop`, `--strip`, or `--session` writes a matching `f<digits>.{png,exr}` (including ASCII case variants on case-insensitive volumes).

**Read stderr with `BLOODSHOT_GPU_INFO=1`.** The [pipeline](../../../src/mac/pathtrace_pipeline_mac.m) selects [BS_SURFACE_ONLY](../../../src/mac/pathtrace_msl_mac.m) (`tier=surface`) for eligible scenes without active plume, cryo or `Medium3D` fields (zero-density `Medium3D` and empty plumes automatically stay on `tier=surface`), `tier=full` otherwise. `flat=1` flattens the sample and bounce loops for eligible fixed-budget shots. Adaptive sampling, split glass, spatial denoising or history can select `flat=0`. Cacheable, non-refittable, single-pose static mesh and static `Groom3D` BLASes in `256 KiB..64 MiB` (raw) are compacted automatically on standalone command buffers (when the caller's command buffer is not yet enqueued) when smaller; `bloodshot_trace_blas_stats` records compacted count and before/after bytes in slots `17..19`, and `BLOODSHOT_NO_BLAS_CACHE=1` bypasses both caching and compaction. On MetalRT, when every `ior == 1.0` `Medium3D` hull is a closed, shear-free 12-triangle box (up to 8, no priority/matte/holdout/alpha/shadow-group overrides, and no panes, plumes, cryo, mist or air), the boxes are hidden from the TLAS and intersected analytically as OBB intervals (with fast any-hit shadow occlusion first). These are diagnostics. Keep the features the shot needs.

The compacted adaptive path refines groups of pixels in waves, using nearby errors on the same object and extra care at mixed edges. On MetalRT, `--crop` aligns multi-wave adaptive strip dimensions, tile splits, and a `numWaves - 1` px halo (kept even at `2x` trace detail) to the full-frame `(0, 0)` grid so stopping decisions match the full frame. Where logged, compare `avg`, `trace_ms` and `waves` to the cap. Include reader setup and output in [end-to-end timing](iteration.md#spend-time-on-the-right-pass).

On macOS, MetalRT paces non-adaptive path strips in [pathtrace_strip_pace.h](../../../src/mac/pathtrace_strip_pace.h) to stay under the interactive GPU watchdog while keeping output bit-identical (absolute pixel coordinates and full-frame Sobol IDs). Normal scenes and light Apple9+ scenes (`< 64` `alpha_map` instances) keep the full 512M fixed-sample ray-segment budget; dense `alpha_map` cutout scenes tighten the initial budget (down to 1M on Apple9+ and 64K on pre-Apple9 software RT at `>= 1024` cutout instances) and shape sub-8-row budgets into 16-px-aligned 2D tiles. `BLOODSHOT_TRACE_BAND_ROWS` also caps non-adaptive strip height when spatial-denoise scratch banding is inactive (such as `denoise_passes: 0`). When a completed strip's measured GPU time (`GPUEndTime - GPUStartTime`) exceeds the interactivity threshold (200 ms on pre-Apple9; 250 ms for dense `alpha_map` or 500 ms otherwise on Apple9+), subsequent tiles shrink toward 150/250 ms (stopping at the 16k/4k-pixel occupancy floor or when a >=40% smaller tile saves <20% GPU time), switch to synchronous submission with a brief yield, and reuse the lowered cap across bands and frames of the same scene. On transient `MTLCommandBufferErrorTimeout` or `Impacting Interactivity` preemption errors (never page faults, invalid resources, revoked access, OOM or stack overflows), offline non-adaptive tiles drain in-flight buffers, halve along the longer axis, and retry (up to 64 splits per dispatch, failing closed at `16×16`).

On Linux and Windows, `BLOODSHOT_TRACE` selects the backend (`auto`, `cpu`, `wgpu` or `vulkan`; default `auto`). The `wgpu` path tracer runs eligible spatial à-trous denoising and `Air3D` single-scattering shafts on the GPU (compositing shafts in place before a single 16 B/px readback when GPU denoising is active and no media AOV is requested), and paces hardware-GPU submissions to stay under the OS GPU watchdog while keeping exact Sobol order (bit-identical output): each frame starts with an 8-row-aligned ~16k-pixel, 1-spp probe strip and scales `spp` then `rows` toward a 250 ms budget (shrinking `spp` then `rows` down to 8 on slow submits). Integrated GPUs stay capped at 64k pixels per strip and 4 spp per batch (`32 rows × 4 spp` at 1080p), Linux requests a high-performance adapter, and software adapters skip pacing. Uncaptured driver errors and device loss fail the tile error scope immediately; incomplete-tile errors report the tile, pixel, sample count and `BLOODSHOT_TRACE=cpu`. The Vulkan ray-query path tracer also runs eligible dual-lobe spatial à-trous denoising (1–6 passes, uncropped, no temporal history) on the GPU, reading back 16 B/px plus a 16 B status word when `BLOODSHOT_AOV_DIR` is unset and `PassReveal3D` is inactive (and keeping raw planes for AOV export or host-side `PassReveal3D` compositing when active; ineligible frames fall back to the CPU filter, reported as `denoise=gpu|cpu|off` and `readback=` under `BLOODSHOT_GPU_INFO=1`), and supports camera-only shutter motion blur (`Scene3D.begin_shutter` with static, non-deforming geometry; moving instances and deforming meshes remain rejected), homogeneous glass volume scattering (`sigma_s` and `phase_g`), static local `Mist3D` pockets (smooth and folded; nonzero `travel` remains rejected), `Material3D.dielectric_priority` (8-slot nested dielectric stack including `ior == 1.0` air bubbles and `transparent_shadows`), participating `Air3D` extinction and extended `Fog`/`Air3D` fields (uniform, feathered `AirBox3D` and uneven stochastic-comb transmittance on the GPU, with single-scattering shafts composited by the CPU `pt_shafts` pass), subsurface scattering (Burley diffusion and volumetric `subsurface_random_walk`), `Pane3D` (including thin-film coating, ripple, and `Residue3D` dust) and static `Scene3D.optical_shell`, procedural surface detail (`Grain3D` grain, agate, knit, and weave, `wear`, scalar `weathering`, `wetness`, and `wetness_map`; `wetness_mesh_uv` and `Material3D.weather` remain rejected), `PassReveal3D` (composited by the CPU `pt_reveal_apply` pass, raw and GPU-denoised), `Material3D.matte_group` / `BLOODSHOT_AOV=matte`, eye-media AOVs (`volume`, `sky`, and `transmittance`, with `Air3D` shafts added by CPU `pt_shafts`), per-light-group AOVs (`group0`..`group7`), `Scene3D.terrain`, static `Scene3D.regolith` and `Scene3D.surveyed_regolith` (moving regolith remains rejected), `Scene3D.star` (`Stellar3D` and `Corona3D`, including photosphere convection, quiet and magnetic corona, coronal extinction, inertial starfield/galaxy, and `stellar_edge_spp` limb budget), Chiang 2016 `Material3D.fiber` and `Material3D.hair` on mesh instances (swept tubes and ribbons; `Groom3D` and `Weave` cloth `fiber_tt_weight`/`fiber_r_weight`/`fiber_tint` extensions remain rejected), OpenPBR LTC fuzz, parallax occlusion mapping, and straight print ink (including printed holdouts).

## Diagnose with a pair

| Symptom | Compare | If confirmed |
|---|---|---|
| Random grain on a matte shadow | Same shot at 4× spp | Spend samples where the variance lives. Check emitter size and indirect depth. |
| Isolated bright specks behind glass | Remove one light, then try a [split pane](materials.md#choose-the-response) | Check shell normals, overlaps and caustics. `firefly_limit` softens outliers (default 18, zero disables); set `filter_glossy` separately (`0..10`, default `0`) to regularize noisy indirect glossy bounces. For noisy/fine-bump OIDN guides, try `BLOODSHOT_DENOISE_AUX=prefilter`. |
| A line crawls as the camera moves | Remove the fine normal map; inspect the uncompressed sequence | Filter the relief, check UV density and choose enough samples for coverage. |
| A stripe stays put after relighting | Compare albedo, normals and specular below | Remove baked lighting from color; inspect tangent seams or face normals. |
| Doubled contour | Compare one instantaneous pose, one exposure and temporal history | Check [who owns the shutter](camera.md#one-exposure) and reset history at cuts. |
| Waxy detail | Raw paths versus spatial filtering versus denoising | Turn down the offending stage. Check detail again in motion. |

## Keep fine detail

`Trace3D.denoise_passes` controls spatial à-trous filtering (0–6). `coverage_filter` helps mixed pixels on the final spatial pass. For [temporal reconstruction](../../../src/host/ffi/history3d.blood), `Temporal3D` uses its own `spatial_passes` and a bounded history of up to twelve earlier exposures. Check a cold seek over a cut and disocclusion.

For [Open Image Denoise](../../../src/mac/pathtrace_resolve_mac.m) on supported Metal hardware, set `BLOODSHOT_DENOISE=oidn` (on Linux and Windows, literal `BLOODSHOT_DENOISE=oidn` fails with an explicit error on both CPU and `wgpu`, including at `denoise_passes == 0`, instead of silently falling back to à-trous). OIDN **replaces** the spatial à-trous passes (`Trace3D.denoise_passes`) rather than stacking after them, so frames are not double-filtered (it is skipped only on viewer batch/draft and temporal warmup). When `denoise_passes > 0`, OIDN recombines `albedo × diffuse + specular` (using `Temporal3D`'s resolved buffers when active) together with the `split_glass` / key-light front-reflection buffer before denoising, so `split_glass` reflections are retained; at `denoise_passes == 0`, it denoises the combined plate and enables the albedo and normal guides automatically. A nonempty `BLOODSHOT_OIDN_LIB` must be an absolute path to the **library file**. A failed override stops the load. Otherwise the loader tries `libOpenImageDenoise.dylib` in the following order (skipping `~` entries when `HOME` is unset or relative):

1. `~/.local/opt/oidn/lib/` (installed by `./scripts/bloodshot setup` on macOS arm64)
2. `~/.local/opt/oidn-2.5.1/lib/`
3. `/opt/homebrew/opt/open-image-denoise/lib/` (skipped if it lacks `libOpenImageDenoise_device_metal*.dylib`)
4. `/Applications/Blender.app/Contents/Resources/lib/` (fallback if already present)

If only a CPU-only build is found, the loader fails with a hint to run `./scripts/bloodshot setup` (or set `BLOODSHOT_OIDN_LIB`).

```sh
BLOODSHOT_DENOISE=oidn BLOODSHOT_DENOISE_QUALITY=balanced \
  BLOODSHOT_DENOISE_AUX=clean BLOODSHOT_GPU_INFO=1 \
  ./target/celadon --stills target/oidn --at f56,f57,f58
```

Quality is `fast`, `balanced` or `high` (default). Auxiliary albedo and normal guides use `auto` by default: `clean`, or `prefilter` when a `Medium3D` with `light_sampling` (or active plume) is in the scene or finite-aperture DOF is active, because lit-medium scattering and DOF both leave noisy primary guides. Try `prefilter` for other noisy guides — including smooth solid glass (`denoise_passes: 0` OIDN `guideChain`) looking into a scattering liquid, where it cuts guide speckle sharply while keeping glass rims crisp — or `noisy` to mark them as such. On MetalRT, primary `Plume3D` transmittance smoothly blends guide albedo, normal, and depth across both surface hits and sky misses (and active plumes set OIDN's mist flag). The shared Metal queue can run filters asynchronously when supported. Look for `async=1`; separate `oidn_init_ms` from `oidn_exec_ms`. Logging can synchronize work, so remeasure without diagnostics. Full-coverage, noise-free, finite-depth primary-hit emitters (at least 2 spp, `<= 1%` relative standard error, no front glints, and no lit or open-air `ior == 1.0` `Medium3D` in the scene) bypass OIDN with 3×3 border inpainting so 1–2 px emitters stay sharp without halos; 1-spp renders (where sample variance is identically zero), partial-coverage AA/DOF edges, sky misses and scenes with open-air `Medium3D` (lit or unlit) remain denoised.

### Keep subpixel strands, twigs and wires

For offline MetalRT, try `--trace-detail 2` on a small crop first. The flag overrides `BLOODSHOT_TRACE_DETAIL`, which overrides `CanvasSpec.trace_detail` (`u32`, default `1`). Only `1` and `2` are valid. Linear probes also read the environment variable. The interactive viewer, Linux and Windows keep the native trace grid.

```sh
BLOODSHOT_DENOISE=oidn BLOODSHOT_SPP=32 \
  ./target/celadon --trace-detail 2 --temporal-merge 1 --stills target/detail --at f56,f57,f58
```

At `2`, each axis doubles for the trace, raw history and denoiser. Each of the four sites gets `ceil(spp / 4)` samples, so 32 becomes 8 per site and 33 becomes 9. Positive minimum, opaque and edge budgets round up the same way. Zero still disables optional caps. The adaptive error threshold stays per site. Fixed budgets divisible by four keep the same primary sample count; adaptive termination and total render time can change.

Metal averages each 2×2 block in linear HDR before optics, grading and overlays. Crop coordinates, type, negatives and final images keep the output size. `BLOODSHOT_AOV_DIR` writes **trace-size** diagnostics, including IDs and depth. The trace grid must fit within 16,384 pixels per axis. Allow four times the pixels for guides, filtering and temporal history. Groom radii stay in local scene units. The usual merge eligibility rules below still apply, including per-pixel rejection for moving `Groom3D`.

To compare sample budgets, copy [the fur study](../examples/fur_detail.blood) into `src/examples/studies/` (create the directory if needed) and run `./scripts/bloodshot verify fur_detail`. Render `--stills target/coat --at f0,f1,f2,f3 --json` with OIDN enabled at each setting, changing the output directory each time. Only the sample key varies. For an independent reference, leave OIDN off and use `BLOODSHOT_SPP=1024 ./target/fur_detail --still target/reference.png --at f19`. Compare with `image diff` and `qa --frames target/coat --fps 60 --flicker --json`.

### Merge raw frames before OIDN

For a noisy MetalRT sequence, start with three exposures:

```sh
BLOODSHOT_DENOISE=oidn BLOODSHOT_DENOISE_AUX=prefilter \
  ./target/celadon --render target/glaze.mp4 --temporal-merge 1
```

`--temporal-merge 0|1|2` overrides `BLOODSHOT_TEMPORAL_MERGE`. In Blood, set `CanvasSpec.temporal_merge`. Zero (the default) keeps the original path. One gathers `t−1, t, t+1`; two gathers `t−2` through `t+2`. `--loop` (`CanvasSpec.temporal_loop`) wraps over the **whole film**, even for a chunk or `--stills --negative`, and also wraps centered motion-blur shutter sub-samples and adaptive `ShutterMode.Auto` probes modulo `duration_ns`. A declared cut stops the window in either direction; a cut at `0` (or `duration_ns`) closes the seam. Without `--loop` the window shrinks at the ends.

The renderer replays the painter at the output cadence. It uses the wrapped frame index for the sampling scramble, overriding a fixed `sample_key` and replacing `Temporal3D` history while merging. Up to three or five independent sample sets contribute on stable surfaces. Rejection, weighting and clipping reduce the effective count. A seek fills missing raw exposures. A sequential step usually traces one new exposure. `BLOODSHOT_GPU_INFO=1` reports the actual counts, logs `trace: merge f<tick> skipped (<reason>)` when a frame falls back to single-frame rendering, and logs `trace: merge break f<now> vs f<old>: ...` (naming the differing camera field or draw index, role and word) when a neighbor breaks compatibility. The five-slot cache uses 72 bytes per pixel per slot, plus camera, pose and packet storage.

Each tap must agree on the visible surface, depth, normal, material and lighting. A moving mirror image can invalidate a tap even on a stationary floor. High-transmission glass, visible lights and their immediate neighbors keep the center sample. The merge preserves center guides and runs before OIDN, optics, UI and grading. With zero spatial passes you can also inspect the raw merge without OIDN. With spatial passes enabled, use OIDN.

Same-topology deforming meshes (`shutter_mesh`, 1- and 2-pose `DynamicMesh3D`, and `Patch3D`) merge using exact mid-shutter barycentric reprojection, with per-pixel rejection for topology changes, sudden folds, disocclusions, reflections of deforming objects, moving or swapped `Groom3D` (static, unswapped `Groom3D` spans with bit-identical open and close knots merge) and burning foliage; uninstanced two-pose bank spans no longer mark static rest frames `deforming`. Separate EXR backdrops and sphere clouds still use single-frame rendering. Material extension (`mat_exts`) and static `Medium3D` side tables **do** merge when every packed neighbor matches the center frame's `data`, `ext_of_draw` and `mediums` tables word for word; a neighbor whose side tables change, along with incompatible draw records or relights, shortens the window. `BLOODSHOT_AOV_DIR` still exports the center trace's original AOVs; that diagnostic mode and post passes needing transient trace data can require another center trace. Use `--stills --negative` to export the reconstructed linear plate.

## Measure two pictures

Use the [Blood measurement CLI](../../../src/host/measure/measure_cli.blood) on matching views, for example the two [stripe tests](first-film.md#lesson-2-turn-a-rim-into-a-volume--scene3d). Keep size and framing identical. If `resized` is true the candidate was resampled to the reference.

```sh
./scripts/measure grid target/wide/f57.png target/rim-grid.png --step 0.1 --minor 0.05
./scripts/measure compare target/wide/f57.png target/rough/f57.png \
  --crops auto:4 --heatmap --out target/change --json
./scripts/measure audit target/wide/f57.png target/rough/f57.png \
  --regions 'rim:0.25,0.2,0.75,0.45' --silhouette px:62,170,8 --bands 5 --json
```

Start with the four worst tiles. A bright halo on both sides of every edge suggests misregistration. Changes along the stripe alone suggest a material difference. `compare` also always reports [perceptual metrics](../../../src/host/measure/measure_metrics.blood) (after resizing the candidate to the reference): `ssim` (Rec.709 luma, 11×11 Gaussian), `delta_e76_mean` and CIEDE2000 `delta_e00_mean`, `delta_e00_p95`, `delta_e00_max` (shown on the `percept` line in text output). At matching native sizes, [hp_ratio](../../../src/verify/measure/compare.blood) compares fine luminance contrast (candidate / reference). A low value can mean lost texture; a high one can mean noise.

Place a tighter normalized box over the actual highlight for the [region audit](../../../src/host/measure/measure_audit_cli.blood). Compare p10/p50/p90/p99 luminance, clip counts and p99−p50 spread. A few hot pixels can move the last value while leaving the median still. Check the silhouette row scans and outer bands for edge and backdrop changes.

**Does the light move with the lamp?** Use the original [cup exposure](first-film.md#lesson-2-turn-a-rim-into-a-volume--scene3d) and move only the key to the other side. Measure the response in Blood:

```sh
./target/celadon --lint --set key_x=2.85
BLOODSHOT_SPP=8 ./target/celadon --size 640x360 --scale 1 \
  --stills target/right --at f57 --set key_x=2.85
./scripts/measure relight-diff target/cup/f57.png target/right/f57.png \
  --out target/relight --json
```

Look at `highlight_shift_px` and `frozen_frac` beside the pictures. Check which light owns the brightest feature. The second light stayed fixed. If a shadow clings to the painted surface, inspect the color map under flat light.

For EXR inputs, [choose a display transform or read the floats](grade.md#keep-a-negative) before comparing.

## Inspect the light passes

```sh
BLOODSHOT_AOV_DIR=target/rim-passes ./target/celadon --still target/rim.png --at f57
./scripts/measure aov-sheet target/rim-passes auto target/rim-passes.png --json
```

These are ungraded, linear HALF ZIP files. Lighting passes include the trace exposure. The normal and depth guides carry numbers; `id` uses false color. The [spatial filter](../../../src/mac/shaders/pathtrace_resolve.metal.inc) restores the albedo factor to diffuse light, so adding raw diffuse and specular cannot reproduce the final picture.

Use a fresh directory per exposure: another capture at the same tick overwrites the files. [AOV files](../../../src/mac/pathtrace_aov_mac.m) use the **sampling tick**: Celadon's fixed key gives `f191_*.exr`, even at `f57`. `auto` needs one tick. `BLOODSHOT_AOV` selects from **19** comma-separated passes (11 base passes plus 8 per-light-group passes). The default group is `albedo,normal,roughness,depth,diffuse,specular,id` (instance ID). Diffuse and specular drop out at zero denoise passes. Request `volume,sky,transmittance,matte` explicitly and inspect those EXRs separately (`matte` writes antialiased RGB coverage for `Material3D.matte_group` 1/2/3; all four backends — MetalRT, the Linux/Windows CPU tracer, `wgpu`/WGSL and Vulkan — export all **19/19** AOVs: 11 base plus 8 light-group passes, with no `wgpu`-to-CPU fallback for `light_groups`). On all four backends, also request `group0`..`group7` (or the `light_groups` shorthand) for per-light-group linear radiance EXRs routed by `light_group: 0..7` (on `Material3D`, `Spot3D`, `PointLight3D`, `AreaLight`, `AimedSilk`, `ScrimOptions`, `HighlightPanel3D`, or `Scene3D.set_light_group`; environment/sky and ungrouped emitters go to `group0`, and `sum(group0..group7)` equals un-denoised linear beauty at `firefly_limit: 0.0`). Switch off pass capture for the final timing.

**Read the albedo audit.** On a uniform surface `albedo_audit.shading_leak_warn` is a reason to look for painted lighting. The [test](../../../src/verify/measure/measure_aov.blood) flags a directional luminance difference above 0.08 or p90−p10 above 0.30. Real color changes can also trigger it. Check the foreground mask; `--keep-bg-id` keeps a backdrop identified from the four corners.

## Render across remote Macs

[scripts/farm/render_macs]](https://github.com/anomalyco/bloodshot/blob/dev/scripts/farm/README.md) builds and runs the pure-Blood `tools/farm` dispatcher with SSH multiplexing and content-addressed (CAS) delta sync:

```sh
./scripts/farm/render_macs --binary target/celadon --frames 0..119 --out target/farm-cup \
  --auto-assets --format both --negative --resume
```

- **Mode (pick one):** `--frames SPEC`, `--still AT`, `--crop SPEC` or `--pick SPEC`. `--format png|exr|both` sets expected outputs (defaults to `png`, or `both` with `--negative`).
- **CAS & staging:** `--remote-cache DIR` (env `BLOODSHOT_FARM_CAS`, default `~/.cache/bloodshot/cas`), `--cas-max-gb N` (default 40, `0` = unlimited), `--no-cas`, `--auto-assets` (add `--source` or `--allow-audio` as needed), `--asset-dir DIR` and `--manifest PATH`.
- **Forwarding & wrapping:** `--set NAME=VALUE` (repeatable), `--exec-prefix CMD` (env `BLOODSHOT_FARM_EXEC_PREFIX`, wraps only the render phase), `--audio PATH` (muxes a mastered WAV when paired with `--mux` and `--fps`; generate it without rendering video via `./target/<film> --audio-out out.wav`, also useful with `--chunk k/N --no-audio`). `--params-json <PATH|JSON>` is wired in `FilmCli` (`run_cli` and `FilmParams.apply_cli_overrides` apply `BLOODSHOT_PARAMS < --params-json < --set`). `--aov` is forwarded verbatim and not defined by `FilmCli`, so pass `BLOODSHOT_AOV` via `--env KEY=VAL` for standard films.
- **Strict `--resume`:** skips an output only when every expected file passes PNG `IEND` / EXR v2 header checks and any `.sha256` sidecar matches.

## Persistent lookdev session (`--session`)

Keep the compiled film, GPU device, pipelines, cached BLASes/textures, and last frame resident across edits by piping one JSON object per line to `./target/<film> --session [--size WxH] [--scale S]` (one JSON reply per line on stdout; diagnostics on stderr; exits `0` on `EOF` or `quit`):

```json
{"cmd":"params"}
{"cmd":"set","name":"glaze","value":0.45}
{"cmd":"set","values":{"glaze":0.45,"key_x":-2.0}}
{"cmd":"undo"}
{"cmd":"render","at":"f0","out":"target/a.png","spp":8}
{"cmd":"render","at":"f0","out":"target/b.png","object":0,"pad":8,"spp":8}
{"cmd":"render","at":"f0","out":"target/c.png","rect":[40,40,120,90]}
{"cmd":"quit"}
```

- **Controls:** Films wired through `run_parametric_cli(args, bind, build)` (like Celadon) validate `set` strictly by declared type and range; unknown names, wrong types, or out-of-range values mutate nothing and return `{"ok":false,"error":"...","valid":[...]}`. `undo` pops a 64-entry stack. Fixed `run_cli`/`run_scene_cli` films report `params: []`.
- **Partial re-render & diff:** `rect` (default `pad` 0) and `object` (draw index; union of previous and new projected AABB plus DOF CoC, default `pad` 8) trace only that region on MetalRT and splice it into the cached frame. Each `render` replies with `mode` (`full`/`rect`/`object`), optional `fallback_reason`, `traced_rect`, `traced_pct`, `changed`, `changed_pixels`, `changed_pct`, `bbox`, `mae`, `rmse`, `max_diff` (all zero/`null` on the first frame), `elapsed_ms`, `may_be_stale_outside`, `stale_reasons`, and `out` (`.png` or `.exr`).
- **Auto-promotion & staleness:** Missing cache, frame/size/camera change, temporal mode, `.exr` output, off-screen/missing/near-plane-crossing objects, and non-Metal platforms promote to `full` with `fallback_reason`. Partial renders flag `indirect_bounces` (`bounces > 1` or probes), `shadow_or_transform`, `emissive_or_light`, `transmissive_or_caustics`, `post_bloom_or_grade`, and `overlay_2d`.
