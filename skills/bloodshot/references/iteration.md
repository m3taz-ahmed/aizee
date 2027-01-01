# From an edit to a picture

Lock the reference, frame, seed and camera. Predict one difference. Pick the cheapest observation that could prove you wrong.

| Question | Use |
|---|---|
| Does the API exist? | `./scripts/bloodshot catalog "Scene3D.diffuser" --limit 3 --json`. Indexes functions, types, recipes and `pub` struct fields (with docstrings and defaults). Read `signature` and `///` at `source`. |
| Which frames fail CPU checks? | `./target/<film> --lint --json` collects up to 64 defects (`VerifyConfig.max_defects`). Narrow with `--from`/`--to`, `--beat` or `--chunk`, or stop on the first with `--fail-fast`. |
| Did a word move? | `./scripts/bloodshot inspect copper_relay f90` (or `--dump-layout f88,f90` / `f88..f92` / `f88..=f92` for `{"frames":[...]}`) for JSON with post-layer `view_rect` and `Stage.tag` regions. Compare two single-frame dumps with `./scripts/bloodshot state-diff a.json b.json`. |
| Where is the fastest action? | `./scripts/bloodshot scout <film>` on a film with `Stage.subject` marks. The CPU projects the supplied extremities and suggests picks. |
| Does the pose work? | `--still target/pose.png --at f90 --shutter-deg 0` on the film. A bare `--still` skips outer accumulation, but a 3D painter can still use the in-path shutter. |
| Does the exposure work? | `./scripts/bloodshot frame copper_relay f90 target/frame.png` uses `--still` with `--match-render`. For several exposures, use one batch below. |
| What hit or lit this pixel? | `./target/celadon --pick 960,540 --at f57 --json` on macOS MetalRT and Linux/Windows CPU (see [below](#inspect-a-detail)). |
| Does the sequence read? | `./scripts/bloodshot strip copper_relay` spans the shot. `./scripts/bloodshot beats copper_relay` picks markers and midpoints. |
| Did encoding change it? | [Inspect the decoded movie](qa.md#inspect-the-decode). |

## Give a film controls

Run `./scripts/bloodshot params celadon` after [installing the lesson](first-film.md#lesson-2-turn-a-rim-into-a-volume--scene3d). It builds on demand. The warm equivalent is `./target/celadon --params --json`. An empty list is valid: Copper Relay has no editable controls.

```sh
./target/celadon --params --json --set lift=300ms --set lift=+20ms
./target/celadon --lint --set lift=320ms
./scripts/bloodshot scout celadon --set lift=320ms
./target/celadon --stills target/rise --at f0,f98,f52,f119 --set lift=320ms --json
./scripts/bloodshot strip celadon target/rise.png --set lift=320ms --around lift --pad f6
```

The CPU [scout](../../../src/host/capture/scout.blood) projects four points on the rim. With these controls, `fastest` moves from frame 46 to 52 and `tightest` from 92 to 98: exactly six frames for a 100 ms slip at 60 fps. Pass the returned `at` list to `--stills` with the same settings. These are bounds on the marked points; check the rest of the silhouette and any occlusion in the pictures.

### Check a foreground obstruction

For a static mesh under a moving pinhole camera, name the instance immediately
after drawing it. Mark its world-space extremities with the same unique name
and the actual camera's finder. For example, in `draw`:

```blood
stage.scene3d.instance(cube,pose,paint)
stage.scene3d.set_instance_name("Cube")
stage.scout_obstruction("Cube",cam.finder(stage.canvas.w/stage.canvas.h),corners)
```

Run `./scripts/bloodshot scout <film>`. `subjects[].in_frame` still measures
framing alone. The extra `obstruction.samples` rows give frame, subject,
state, reason, `visible_fraction`, `subject_hits` and `camera_inside`.
Use `obstruction.at` with `--stills` to review everything except `visible`.
Use `stage.subject` instead on intentional wipes or to disable the scan.
Neither verification nor rendering runs the scan.

Each sample compares nearest two-sided triangle depths on an 8×8 grid over
the marked bounds. Only rays hitting the named mesh count. The fraction
is the share reaching that mesh first (`visible`, `partially_obscured`,
`fully_obscured`). Containment uses welded closed components of other
meshes. Small gaps and thin blockers can fall between rays. Inspect stills
for lighting, reflections, post effects, overlays and final pixel coverage.

`indeterminate` has a null fraction. Reasons include clipped or behind-eye
marks, missing or repeated names, zero hits, coincident depths, the eye on a
surface or inside the subject, and unsupported scenes. The scan conservatively
rejects even unrelated visible glass, transmission, alpha masks, holdouts,
material extensions, volumes, special surface draws, sphere clouds, painted
or deforming meshes, shutter motion and lens effects. A camera-visible spot
aperture gives `visible_spot_aperture` anywhere in the scene. Hidden spots,
`Scene3D.project` fields and camera-hidden instances are ignored.
Supply valid meshes and matching marks for the current frame.
Limits per sample: 128 draws, 8,192 triangles and 24,576 vertices counted
per instance, 1,024 UTF-8 bytes per subject name. The first 256 requested
frame/subject pairs are checked; `skipped` counts the remainder. Narrow the
frame range to inspect later shots. See the [seven-frame fixture](../../../src/host/capture/obstruction_tests.blood).

- Edits resolve in order. A signed **time** offsets the previous value in whole milliseconds. A signed scalar replaces it. Every invocation here starts with the authored defaults and resolves `lift` to 320 ms.
- `--around` needs a `TimeParam` with `duration_ms` and a strip or video. `--pad` extends each derived edge. Explicit `--from` or `--to` wins on its side. `--beat` selects a timeline marker instead.
- To keep and replay a look from the CLI, save a JSON object of overrides and pass `--params-json target/look.json` (further `--set` edits apply last; see below). Native resident playback uses [TakeSource](../../../src/host/io/take_source.blood) and `src/project/media/live_take.blood`.
- To author controls, copy `controls`, `run` and `main` from [Celadon](../examples/celadon.blood), which wires them through `run_parametric_cli(args, bind_controls, build_film)` (or parse `FilmParams` directly as in [Copper Relay](../examples/copper_relay.blood): bind typed ranges, check dependent values, call `finish` **before** loading assets, return on `.None`, and pass the resolved flags to `run_scene_cli` otherwise). Bind a cue once and drive the pose, label and sound from it. [Other bindings](../../../src/host/commands/params.blood) cover integers, choices, booleans (`BoolParam`, accepting `true`/`false` and `1`/`0`), colors and text, plus [`vec3`](../../../src/host/commands/params_json.blood) (`Vec3Param`, accepting `x,y,z` or `[x, y, z]`).
- **JSON overrides and cache keys:** `FilmCli` accepts `--params-json <PATH|JSON>` (a JSON file path or inline `{...}` object of strings, numbers, bools or 3-number arrays). `run_cli` applies overrides with precedence `BLOODSHOT_PARAMS < --params-json < --set`. In a film that calls `FilmParams.parse` directly (like Copper Relay), call `params.apply_cli_overrides()?` before binding parameters to apply the same `BLOODSHOT_PARAMS < --params-json < --set` precedence (`finish()` fails with a CLI error if `--params-json` was passed without it); `apply_json`, `load_json_file` and `load_env` remain available for custom sources. Call `domain_digest(ParamDomain)` (`.All`, `.Geo`, `.Sim`, `.Look`, `.Camera`, `.Edit`, `.Audio`) for a deterministic SHA-256 hex digest; `.Look` or `.Camera` tweaks leave `.Geo` unchanged, while `.All` invalidates every domain.

## Batch the pictures

Use `verify` after source changes. Direct binaries skip the build check. Stills, sheets and layout dumps also bypass the video verification step.

```sh
./target/copper_relay --layout-size \
  --stills target/near --at f89,f90,f94 --json
./target/celadon --size 480x270 --scale 1 \
  --stills target/angles --at f57 --views '0,30,60;0:15,30:15,60:15'
```

`--stills` opens one `SceneReader`, seeks in request order and writes `fN.png` per pick. Use distinct `f`-prefixed indices. A bare number on the film clock means milliseconds. For Scene3D, `--views` arranges yaw angles in columns and `;` separates equal rows. The second row adds 15° elevation. `--size` is **per view**. Use a single view for [linear negatives](grade.md#keep-a-negative).

For an order check, request a second batch in reverse into a fresh directory. Compare the same frame with `cmp` on raw, non-denoised lossless files; with `denoise_passes` (Celadon sets `3u32`) or OIDN, compare with `./scripts/measure compare` (`psnr_db`, `ssim`, `mae`). Read batch timings with `--json`.

Run the pure-Blood [sheet CLI](../../../src/cli/sheet.blood) through the `sheet` and `image` wrappers (both build on demand):

```sh
./scripts/bloodshot sheet --in target/near --cols 3 --labels --out target/near-sheet.png --json
./scripts/bloodshot sheet --in talk.mp4 --every 30s --tile-w 320 --cols 16 --labels --out target/talk.png
./scripts/bloodshot sheet --in talk.mp4 --frames 12s,95s,01:02:03 --labels --out target/picks.png
./scripts/bloodshot image crop target/near/f90.png --rect 680,200,200,140 --out target/roi.png
```

For a two-hour 1920×1080 talk, the first video command lays out 240 pictures
in 16 columns and 15 rows. With labels and the default 4 px gap the sheet is
5180×3056, within the 16384 px limit on either side. The temporary directory
needs room for the selected full-resolution PNGs. `sheet` reads the first video
stream and measures times from its first visible frame (0s).
`--frames` accepts zero-based indices mixed with `ms`, `s`, `MM:SS` or `HH:MM:SS`
times (fractional seconds allowed). Each time picks the first frame at or after it;
order and repeats are preserved. A time beyond the last picture fails. `--every 30s`
uses ticks at 0, 30, 60, … seconds, emitting a picture only once if it crosses several
ticks. `--every 30` still steps by 30 frames; `--count` spaces picks by frame number.
Time picks scan up to one million video packets using `ffprobe` and compare
integer timestamps in the stream’s time base. Labels show the picked frame's original presentation
time to hundredths, switching to `MM:SS.cc` and `HH:MM:SS.cc` for longer clips.

`sheet` accepts a directory, comma-separated images or one `.mp4`/`.mov` (via local `ffmpeg`/`ffprobe`), with `--frames`/`--every`/`--count`, `--tile-w`, `--crop x,y,w,h`, `--gap`, `--ref`, `--ev` and `--transfer agx|srgb|linear`. `image` forwards to `sheet image` and provides `crop`, `grid` (`--step`, `--major` in unsigned integer pixels, defaults `100` and `500`), `probe` (`--rect`, `--json`, keeping linear EXR floats; dominant hue in [`image_probe`](../../../src/host/image/image_probe.blood) uses a chroma-weighted 36-bin (10°) circular hue histogram smoothed with `[1, 2, 1]` and averaged within ±20° of the modal peak, capping HDR highlight weight at `1.0`, so bimodal scenes like warm-gold + cool-blue report the true dominant hue accurately), `exr2png` and [`deflicker`](../../../src/host/image/image_deflicker_cli.blood). For localized, shot-aware temporal deflicker on a naturally sorted `.png` directory (bounded `2 * radius + 1` window of 8-bit or 16-bit frames, preserving 16-bit PNG depth, channel layout and alpha; 8-bit inputs stay RGBA8), run `./scripts/bloodshot image deflicker --in DIR --out DIR` (`--out` must differ from `--in`) with optional `--rect x,y,w,h` (outside pixels stay byte-identical), `--feather PX` (default `32`), `--radius N` (`0..120`, default `3`), `--sigma PX` (`>= 0`, default `16.0`), `--strength F` (`0..1`, default `1.0`), `--blend F` (`0..1`, default `0.0`), `--max-gain F` (`>= 1`, clamps gain to `[1/r, r]`, default `2.0`), `--cuts f1,f2,...` (0-based first frame of each new shot; no bleed across cuts) and `--json`. For a cold replay with receipt hashes, run the pure-Blood `proof` helper (uses `ffmpeg`): `./scripts/bloodshot proof copper_relay target/contact --at 89,90,94 --size 960x540 --scale 1 --samples 8 --replay 90` (`--against` checks a prior receipt; its `--at` takes **frame numbers**).

## Inspect a detail

```sh
./target/copper_relay --crop 1430,450,280,180@f90 --scale 3 --out target/join.png
./target/celadon --pick 960,540 --at f57 --pick-dist 1,2,3 --json
```

`--crop x,y,w,h[@time]` is a standalone mode that requires `--out <path.png>` (do not combine it with `--still` or `--stills`; `--out` is rejected without `--crop`). It takes a rectangle **inside the output**, in physical pixels from the top left (`@time` defaults to `--at`). Here `--scale` magnifies the slice 1–4× by nearest neighbor. Expect an 840×540 PNG. On macOS MetalRT and the Linux/Windows CPU tracer (non-temporal 3D), [render_crop](../../../src/host/capture/render_loop.blood) is a **true region render**: it traces only the ROI (plus its spatial-filter, bilateral-air, or OIDN halo) while keeping full-frame projection, aspect and per-pixel RNG keys. Flat 2D shots, temporal 3D, and (on Linux/Windows) photon-caustic or `wgpu` renders still render the whole frame and slice it.

On macOS MetalRT and the Linux/Windows CPU tracer, `--pick x,y` (run directly on the built binary) inspects the [3D hit](../../../src/host/ffi/pick.blood): position, shading/geometric normals, UV, material, reflection ray, `aim_highlight` lamp positions for `--pick-dist` (default `1,2,3`), and per-light (up to 64), environment and indirect shares. Pass a chosen point to [`aim_highlight`](lighting.md#put-a-stripe-on-a-curved-rim). Inside the interactive [viewer](../../../src/host/viewer/viewer_pick.blood), cursor picking tests a CPU ray at shutter open. To isolate a reflection visually, change one light and compare [the same view](rendering.md#measure-two-pictures).

## Spend time on the right pass

- **Layout:** HD is 1920×1080 at 2×. `--layout-size` outputs one pixel per layout point from the film's resolved canvas (landscape, portrait or control-driven, across 1×/2×/4× backing scales) and keeps framing, fps, frame numbers, shutter and audio in a single launch. It runs after `--preset` and before explicit `--size`/`--scale`, and requires even integer point dimensions in `16..=7680` (otherwise pass `--size WxH --scale 1`). A different aspect ratio changes the composition.
- **Pacing:** `--draft` defaults to 960×540, 30 fps, one tap, zero shutter angle and no audio. CPU verification stays on. `--previs` uses 12 fps, skips verification and omits sound. Frame numbers move with fps. Compare the same time in seconds.
- **Look:** use [path overrides](rendering.md), then restore final settings. One outer shutter sample can still contain many path samples.
- **Preparation:** [FilmCli.uses_audio](../../../src/host/commands/command.blood) lets a constructor skip an expensive score for silent requests. When rendering video in parallel chunks (`--chunk k/N` or `render_macs`), export the delivered 48 kHz stereo 16-bit PCM mix once with `./target/<film> --audio-out target/mix.wav` (no GPU host opened; cannot combine with `--no-audio`). Bake heavy procedural textures across cores with [Field2D.bake_par](../../../src/shading/texture/tex2d.blood) and [Color2D.bake_par](../../../src/shading/texture/tex2d_color.blood) (`PixelKernel` + `std.Shareable`). `FilmCli.still_frames` can bound a sparse bake. Include every shutter tap and neighboring probe. `last_still` bounds a causal recording only if source time increases monotonically. Fall back to full coverage on `.None`.
- **Reuse:** sibling film edits leave this film's binary valid. Changes to its source, the engine, packages or workspace invalidate it. The Metal cache is shared across checkouts: `BLOODSHOT_METAL_CACHE`, `$XDG_CACHE_HOME/bloodshot/metal`, `~/.cache/bloodshot/metal`, then `target/.metal-cache` (if `target/` exists). Use [BLOODSHOT_NO_CACHE=1](../../../src/mac/pathtrace_cache.h) to measure startup cold, and `BLOODSHOT_NO_BLAS_CACHE=1` (non-empty and not `0`) to bypass static BLAS caching and compaction. For expensive procedural bakes, [AssetCache](../../../src/host/io/asset_cache.blood) stores atomic, SHA-256-verified `.bmas` v1 files (up to 1 GiB) via `put_mesh`/`mesh`, `put_tex`/`texture`, `put_bytes`/`bytes` and `prune_lru`. Build keys with `CacheKey.new(name, version)` (`.tag`, `.u64`, `.f64`, `.bytes`, `.source_file`, `.hex`) and include `domain_digest`. `AssetCache.from_env()` checks `BLOODSHOT_ASSET_CACHE`, `$XDG_CACHE_HOME/bloodshot/assets`, `$HOME/.cache/bloodshot/assets`, then `target/asset-cache`; mismatched or corrupt files return `.None`.
- **Measure:** separate load/build, scene construction, first exposure, warm frames, encoding and transfer. Batch JSON gives `open_ns`, `pictures[].read_ns`, `pictures[].png_ns` and `elapsed_ns`. Time the command too: scene construction precedes the batch clock. [Diagnose a stall](engine.md#locate-a-stall) at the first missing milestone.

## Leave a reproducible comparison

Save the command, input versions, settings, frame rate, frame range and expected change beside the proof under `target/`. Show the same event at the same scale, first in context and then at 1:1. Name the one thing that changed. Include the preceding and following frames when a still could hide a jump.
