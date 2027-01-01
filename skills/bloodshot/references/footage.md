# Edit and track a plate

Keep the original sound, frame timestamps, orientation, pixel aspect and color tags. Video readers on macOS, Linux and Windows drop container `elst` edit-list pre-roll and post-roll frames from the visible presentation index while retaining preceding sync samples for accurate seeking. A title over a shot lives on the output clock. A painted mark on a passing bus lives on the bus's recorded exposure. Hold the mark through repeated pictures, even if the editor delivers more frames per second.

## Choose the timeline

| Task | Blood entry point |
|---|---|
| Read recorded pictures inside a film | [VideoSource.plate](../../../src/host/io/video_plate.blood) borrows the encoded orientation; `oriented_plate` presents supported rotation and reflection upright. Keep the owner alive. [ExrPlateSource.open_pattern](../../../src/host/io/exr_plate.blood) opens a linear sequence lazily. |
| Edit in code | [bloodshot.edit.Sequence](../../../src/edit/sequence.blood) has exact frame time and half-open source windows. [Operations](../../../src/edit/ops.blood) include insert, overwrite, split, trim, slip, lift and ripple delete. Track and clip indices belong to this revision. |
| Freeze or retime | [SpeedRamp.compile](../../../src/edit/ramp.blood) takes local frame offsets starting at zero. Speeds are source frames per timeline frame. Linear speed gives quadratic source time. Check `source_at` at both boundaries. |
| Nest and animate layers | [Comp](../../../src/stage/comp/stack.blood) is an ordered stack in pixels. [CompPlan](../../../src/stage/comp/plan.blood) compiles the graph. `Layer.source_ns` resolves source time. For a single flat group, use [Stage layers](graphics.md#panels-glass-and-light). |
| Cut media, generators and tracked elements from JSON | Build the [project CLI](../../../src/cli/project.blood) below. |

## Use the Blood project CLI

```sh
./scripts/bloodshot build src/cli/project.blood
./target/project schema --index
./target/project schema --section pin --pretty
```

The native binary (also built and invoked directly by `./scripts/bloodshot project`) handles all 35 project verbs plus `fingerprint`, `check`, `info`, `frame-at` and `manifest`. Unknown verbs and unported edge cases fail cleanly with a JSON `not_implemented` error and exit code 2.

| Job | Verbs |
|---|---|
| Read, change and compare | `schema`, `init`, `apply`, `diff`, `validate`, `inspect`, `probe`, `measure`, `sample` |
| Place elements | `svg`, `place`, `nest`, `fonts`, `fit-text`, `captions` |
| Camera and tracking | `camera`, `landmarks`, `follow`, `stabilize`, `clone`, `occlude` |
| Sound and color | `audio-keys`, `loudness`, `conform`, `scopes`, `holdout`, `match`, `qualify` |
| Takes and delivery | `import-take`, `freeze`, `preview`, `still`, `render`, `package`, `verify-package` |

Clip `gain_db` takes a number in `-120..36` or the same keyframe list as `transform` (`at`, `value`, optional `ease` / `bezier` / first-key `audio_range`), so `audio-keys --range 0 -12 --tag-range` can duck a music clip directly. Keys live on clip-local project frames (independent of `speed`), interpolate in dB per 48 kHz sample after retiming and before `fade_in`/`fade_out`, follow `trim`/`split`/`roll`/`slide`/`transition`, and accept `patch` (`gain_db[0].value`), `shift_keys`, `scale_keys`, `scale_values` (with `props: ["gain_db"]`), and `loudness --emit-ops` (which shifts every key value and retains the original first-key `audio_range` tag). Each render, mux, or loudness window is capped at 64 varying `gain_db` spans and 300 envelope-seconds (57,600,000 bytes of 48 kHz mono `f32le`); constant spans use no envelope file.

For a single untrimmed MP4/MOV clip whose only edits are audio (`gain_db` scalar or keyed, `fade_in`, `fade_out`, `audio_offset_samples`, `audio`, or `--no-audio`), pass `project render cut.json --preserve-video -o out.mp4` to stream-copy the original video packets and track timescale without another lossy video generation. It requires `--engine auto` or `ffmpeg`, omitted or matching `--codec` (`h264`/`hevc` `yuv420p` or `prores` `yuv422p10le`), full-range `[0, extent)`, no `stream_plate` media, explicit MP4/MOV `format_name` and `format.start_time` 0, matching size and constant frame rate, `start_pts` 0, exact integer-step `time_base`, no whole-ms quantized PTS (fallible `V:0` probe), opaque explicitly `progressive` 1:1-SAR video with identity display matrix (no flip/rotation or non-zero `rotate` tag) and explicit `tv`/`bt709` range/matrix/primaries/transfer, and no picture edits or encoding flags; otherwise it fails closed before exporting (see `project schema --section preserve_video`).

To trim or join MP4/MOV files directly without a project or re-encoding, run `./scripts/bloodshot movie trim take.mp4 --from 60s --to 120s --out part.mp4` (add `--exact` to refuse non-keyframe starts or moved B-frame ends) or `./scripts/bloodshot movie join a.mp4 b.mp4 --out whole.mp4` (also in standalone `bloodshot movie`; supports `--replace` and `--json`). Both copy compressed packets via local `ffmpeg`/`ffprobe` (`-protocol_whitelist file`), preserve rotation, color tags, and `time_base`, normalize `join` inputs (including audio-first files) to `[0: video, 1: audio]`, refuse incompatible streams and overlapping/non-monotonic audio seams, reject directory-qualified `--out` spellings before normalization, bound packet probes (2,000,000 packets/stream and per joined output stream, 128 MiB streamed CSV, 4 KiB/line, 4 MiB metadata JSON), and verify exact staged video and audio packet counts (including preroll/audible split) and durations before atomic publication.

## Pin a logo to a plane

On Metal, supply an unrotated `shot.mov` at 1920×1080, 60 fps, at least 120 pictures, plus `logo.png`. Identify a textured patch on picture 45. Change the rectangle to its **encoded** `x,y,width,height`. Tracking counts decoded pictures from zero; `--to` is exclusive. Use fresh output paths.

```sh
./scripts/bloodshot track --input shot.mov --to 120 --reference 45 \
  --roi 420,380,360,320 --model homography --adaptive > target/plane.json
./target/project init shot.mov logo.png --rate 60 --size 1920x1080 \
  --still-frames 120 -o target/base.json
./target/project apply target/base.json -o target/pinned.json --ops '[
  {"op":"set","id":"clip2","fields":{"at":0,"track":1,
   "pin":{"path":"plane.json","plate":"clip1","loss":"hide"}}}]'
./target/project diff target/base.json target/pinned.json
./target/project validate target/pinned.json --preflight
./target/project inspect target/pinned.json --at f45 --pictures
./target/project still target/pinned.json --at f45 -o target/pin.png
```

`init` puts the clips end to end. `apply` moves the logo to the track above the movie, starting at zero. The pin path is relative to the project. `plate` names a **clip**: the [pin](../../../src/project/host/project_pin.blood) follows the displayed picture through trims and retimes. It does not inherit plate transforms. Check `pose.track_frame`, then the reference, fastest motion and both sides of each loss. `--preflight` checks the render plan without drawing.

For [numbered PNG or JPEG renders]](https://github.com/anomalyco/bloodshot/blob/dev/docs/editing.md#import-a-numbered-image-sequence), use `project init frames/f_%04d.png --source-rate 25 -o target/cut.json` (`%d` and `####` also work). The `image_sequence` source reports gaps and size changes by frame number. Packaging, verification, hashes and preview checks include every frame.

Decode preserves alpha in linear `RGBA16F`. For deep macOS project output, use an exact canvas-size source with no crop, pan or scaling, unit tint and no active `fx.picture` to bypass the 8-bit UI target. Linux and Windows project layers bind as sRGB `RGBA8`. They honor PNG `sRGB`/`gAMA` but ignore ICC profiles; macOS uses system color management.

## When the artwork slides

1. **Clock:** inspect presentation timestamps with `ffprobe -v error -select_streams v:0 -show_frames -show_entries frame=best_effort_timestamp,pts,duration -of csv shot.mov`. Keep integer ticks and the stream time base. Check duplicates, variable cadence and rotation before adjusting a path.
2. **Model:** choose translation, similarity, affine or homography. Homography needs at least four well-distributed correspondences on one plane. `--adaptive` can reacquire using alternate references. For moving cloth try `--model surface`; for a curved label see `--model cylinder` and `--wall` in `track --help`.
3. **Support:** [masks](../../../src/stage/tracking/support.blood) exclude unreliable matches. Inspect KLT tracks and [robust fits](../../../src/stage/tracking/estimate.blood) against withheld points. Reproject into final pixels. Split at cuts (`project landmarks shot.mov --rate 60` reports `"picture"` cuts alongside `"onset"` and `"beat"` audio cues, including on video-only clips; tune sensitivity with `--picture-threshold`). Set loss to `hide`, `hold` or `error`.
4. **Occlusion:** a tracking mask controls the solve. Use a timed matte for foreground coverage. Inspect each cell of a [cloth mesh]](https://github.com/anomalyco/bloodshot/blob/dev/docs/cloth.md) for flips and stretch before lighting it.

**Track one feature in Blood.** Build equal-size [GaussianPyramid](../../../src/stage/tracking/pyramid.blood) inputs. [track_point(a, b, p, max_fb_px)](../../../src/stage/tracking/klt.blood) follows an 11×11 patch forward and back. The round-trip limit is in original pixels. A match has `src` and `dst`. Treat `.None` as lost: a flat patch, a single straight edge or an occluder can defeat the solve. `track_point_masked(a, b, TrackPointQuery { point, max_fb_px }, before, after)` adds `before` and `after` `TrackSupport` masks.

## Replace an object

**For a mark on the solved plane**, start with the untreated full-frame movie from the pin lesson. Put a box around the mark in reference pixels (`x y width height`). Use [clone search](../../../src/project/cleanup/clone_search.blood) to find nearby clean texture:

```sh
./target/project clone target/base.json --plate clip1 --track target/plane.json \
  --box 520 460 36 44 --suggest --json
```

Inspect `suggestions` and the sampled `search.pictures`. Lower scores fit the surrounding texture better. Look for repeated detail and objects crossing the donor. The guarded `ops` use the first offset; choose another with `--offset dx dy` in place of `--suggest`.

**For a larger replacement**, reconstruct the clean background from registered nearby exposures. Match the new object's support, lens and motion blur. Estimate light direction from an existing shadow and source size from its penumbra. Compare the receiver with and without the object. Restore hands, ledges and other foreground occluders.

Filter premultiplied colors in linear light: `front + (1 − front alpha) × back`. For a key try [chroma_key](../../../src/stage/effects/chroma_key.blood), [matte_cleanup](../../../src/stage/effects/matte_cleanup.blood) and [light_wrap](../../../src/stage/effects/light_wrap.blood) in that order. Check the edge against black and white. Match [grain and color](grade.md) after the composite, then [check the decode](qa.md#inspect-the-decode).
