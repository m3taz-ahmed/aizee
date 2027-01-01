# Follow the light to the display

Compare a neutral ramp, a saturated red, a deep shadow and the brightest reflection. Keep three readings: the linear plate, the finished still and the decoded movie. Find the first place a value changes unexpectedly.

## Know which color you hold

1. Record primaries, transfer, white, range, channel order and alpha convention. Decode the source transfer: sRGB 0.5 is about 0.214 linear. Use `color.Transfer` and `color.Primaries.conversion` (from `pkg/color`) for separate steps. For CPU-side linear Rec.709 adjustments, `pkg/color` provides `exposure`, `LiftGammaGain`, `Levels`, and `Perceptual`, while [ext.blood](../../../src/core/color/ext.blood) provides `bloodshot.color.isolum(c: color.Rgb, target_luma: f32) -> color.Rgb` — scales `c` to BT.709 relative luminance `target_luma` (clamped to `[0, 1]`), keeping hue direction and pulling toward neutral grey `(Y, Y, Y)` only when a channel would leave `[0, 1]^3` (e.g. `let swatch = bloodshot.color.isolum(color.Rgb.new(0.8, 0.1, 0.1), 0.25)`).
2. Work in linear light for energy, transmission, premultiplied compositing and shutter integration. `Trace3D.exposure` is a **multiplier**. One stop brighter means multiplying by two.
3. Balance a neutral surface, then inspect shadow detail and highlight roll-off. For a single layer, use [LayerEffect.grade](../../../src/stage/effects/grade.blood) or a [LUT](../../../src/stage/effects/lut.blood). `CubeLut.parse` and `sample` handle [cube data](../../../src/core/color/cube.blood). Feed a LUT its intended domain.
4. Set the camera response once with `stage.set_cinema_grade(bloodshot.gpu.CinemaGrade.apple_dark().with_grain_frame(sample.frame, 0))` or another [CinemaGrade](../../../src/shading/grade/cinema.blood) (pass the loop length in frames instead of `0` for a seamless loop so grain never stays frozen at `grain_seed = 0`). The grade follows shutter integration. A sign photographed in the scene takes the lens and light spill; display titles need separate contrast checks.

## Choose a look

| Starting point | Check |
|---|---|
| `none()` for diagnosis | Is the trouble already in the light? A linear plate still needs a display transform. |
| `studio_neutral()` for a prop | Bloom and halation are zero. Mild vignette, grain and ambient fill remain. |
| `apple_dark()`, `crimson_halation()`, `editorial_print()` | Inspect small white type, the darkest corner and a hot edge. A bright title should keep its counters clear. |
| [Film stocks](../../../src/shading/grade/cinema_stocks.blood) such as `super16_grain()` and `clean_digital()` | Check `agx_ocio`: the stock file selects AgX Base Rec.1886. Match grain, softness and weave to the output size and cadence. |

Bloom carries bright energy into the neighborhood. Halation warms the edge. Vignette takes light out of the corners. Change one while holding exposure fixed. A red fringe on a gray midtone suggests too low a threshold. A face changing value across the frame suggests too much falloff.

- **Shadows too bright?** `Trace3D.environment` lights geometry. `CinemaGrade.ambient_rgb` and `ambient_strength` lift the image in screen space. Compare the negative with the PNG to see which moved the black point.
- **Spikes around a bright edge?** On linear plates `star_intensity` defaults to −1, inheriting `bloom_intensity`. In the [additive model](../../../src/mac/cinema_mac.m), set `star_intensity: 0.0` to retain soft glow without the spikes.
- **Film grain frozen in place?** `CinemaGrade.grain_seed` defaults to `0`, so presets with `grain > 0` (such as `apple_dark()`, `crimson_halation()`, `editorial_print()` and `studio_neutral()`) draw the same grain pattern on every frame until you advance the seed. Call `.with_grain_frame(sample.frame, loop_frames)` inside `draw` (pass `0` for a non-looping film, or the loop length in frames so the seam matches); `verify` emits a non-fatal warning when a multi-frame film keeps `grain > 0` with a constant `grain_seed`. Note that `gate_weave_px` and `exposure_flicker` also stay inert while `grain_seed == 0`.
- **Banding in dark or saturated gradients?** Set `CanvasSpec { deep: true, .. }` so Metal composites and runs `CinemaGrade` (plus `Stage.adjust`) in 16-bit floats and rounds once into the encoder's pixel format. On macOS, Linux and Windows, `deep: true` also writes 16-bit straight-alpha sRGB RGBA PNGs for `--still`, single-view `--stills` (not `--views` sheets) and full-frame `1x` `--crop`, failing closed on every host if float-canvas readback fails. Add subtle [LayerEffect.film_grain](../../../src/stage/effects/film_grain.blood) (`FilmGrain`, seeded by `frame`) — it perturbs dark saturated channels such as deep red while leaving exact-zero channels and pure black unlifted. Deliver H.264 with `--preset print` (FFmpeg `slow`, CRF 14, `aq-mode=3:chroma_qp_offset=-2:no-dct-decimate=1:deblock=-1,-1`, keeping `ShutterMode.Auto`) so dark-red and shadow gradients retain their dither instead of banding.

**Two camera models:** setting `veiling_fraction`, `exposure_ev` or `sensor_curve` activates the scene-linear camera model in place of additive bloom, halation, ghosts and spikes. `exposure_ev` is in stops. For [Celadon](../examples/celadon.blood), inspect the lip under a neutral look before adding optical spread.

## Which output is linear?

| Film output | What the file holds | Use it for |
|---|---|---|
| `--still` or `--stills` PNG | **Display sRGB.** For a linear plate, [cinema](../../../src/mac/shaders/cinema.metal.inc) applies AgX, composites display titles and encodes the picture. A flat UI frame skips the plate's AgX step. | Judge the finished look. Applying AgX again changes it. |
| `--stills` with `--negative` | **Scene-linear Rec.709** ZIP HALF EXR, opaque, after plate exposure and shutter integration, before camera optics, AgX and titles. The PNG still gets written. | Compare radiance, retain highlights or grade again. |
| [AOV EXRs](rendering.md#inspect-the-light-passes) | **Ungraded.** Linear lighting and albedo, plus numeric guides and labels. No AgX. | Isolate a contribution, inspect a normal or find the object at a seam. |

## Keep a negative

```sh
./target/celadon --stills target/negatives --at f0,f57,f102 --negative --json
./scripts/measure probe target/negatives/f57.exr --at 0.5,0.45 --radius 3 --exr-mode agx --json
```

After [installing Celadon](first-film.md#lesson-2-turn-a-rim-into-a-volume--scene3d), use a new directory. [SceneReader.read_negative](../../../src/host/capture/scene_reader.blood) returns display pixels and writes `fN.exr`. One view per frame. Existing EXRs are protected. A flat scene has no negative.

**Read the original numbers.** [bloodshot.decode_exr_rgba](../../../src/host/measure/measure_exr.blood) handles uncompressed HALF/FLOAT scanlines directly and ZIP/ZIPS through the host. It returns `DecodedExr` with top-down row-major `rgba` floats (`f32`). For example, sample the center pixel:

```blood
priv fn center_rgb(path: str) -> bloodshot.V3
    needs { bloodshot.Host, std.sys.Fs, std.sys.Env } fails { bloodshot.Error } {
    let plate = bloodshot.decode_exr_rgba(path)?
    let w = plate.width.to_u64()
    let i = 4 * ((plate.height.to_u64() / 2) * w + w / 2)
    bloodshot.v3(plate.rgba[i], plate.rgba[i + 1], plate.rgba[i + 2])
}
```

**Measure the display.** `measure`'s `probe` and `compare` default to `--exr-mode agx`, `audit` to `srgb`. All three modes [convert to RGB8](../../../src/verify/measure/measure_aov.blood); even `--exr-mode linear` clamps to [0,1]. For unclamped EXR stats (including negatives, NaN and Inf) or quick tone-mapped PNGs from the CLI, use [`./scripts/bloodshot image probe` and `exr2png`](iteration.md#batch-the-pictures), or the float reader above in Blood.

## Work backward from a color

```sh
./scripts/measure solve-color '#b72929' --grade apple_dark --exposure 0.96 \
  --log-contrast 1.016 --uv 0.5,0.45 --irradiance 2.4 --json
./scripts/measure solve-color 0.42,0.03,0.03 --grade apple_dark --exposure 0.96 --forward --json
```

The first asks what scene radiance could produce that red at a particular point. It reports `clamped_below_ambient`: the local pool sets a floor. Check `floor_srgb_255` and `roundtrip_err_255` before changing the material. The second predicts the display color of a linear input. Supply `--aspect` for a non-square view. This local calculation omits bloom, halation, channel fringes and grain. Measure the finished image too.

If only the movie lifts the blacks, check range and transfer tags. For shifted reds check matrix and primaries; for a frayed one-pixel red rule inspect chroma subsampling. [Inspect the decode](qa.md#inspect-the-decode).
