# Set type and move the frame

Design the resting picture. Draw a spine through the important left edges, a baseline through comparable figures and a box for the longest label. In `CanvasSpec.hd1080p60()` the corners are 960×540 **points** apart. A one-point rule is two output pixels.

## A squeezed, outlined headline

This helper fits beside [Copper Relay's painter](../examples/copper_relay.blood). Call `headline(mut v, mut stage)` inside the root stack on a spare title frame. The word is laid out once per draw at its full size. A layer squeezes the finished ink about the center.

```blood
priv fn headline(mut v: ui.View<bloodshot.PreviewMsg>, mut stage: bloodshot.Stage) {
    let ink = ui.Color.srgb(248u8, 236u8, 205u8, 1.0)
    let edge = ui.Color.srgb(170u8, 47u8, 16u8, 1.0)
    let style = bloodshot.TypeStyle.new(108.0, ui.FACE_SEMIBOLD, ink).tracking(-0.035)
    let x = 480.0 - style.width("RELAY") * 0.5
    stage.layer_begin(v, bloodshot.gpu.LayerTransform { anchor_x: 480.0, sx: 0.82 })
    stage.type_line(mut v, "title", "RELAY", bloodshot.StyledTextSpec { x, y: 196.0, style })
    stage.layer_effect(bloodshot.gpu.LayerEffect.drop_shadow(bloodshot.gpu.DropShadow {
        radius_px: 0.0, spread_px: 3.0, dx_px: 0.0, dy_px: 0.0, tint: edge
    }))
    stage.layer_end(v)
}
```

[DropShadow](../../../src/stage/effects/drop_shadow.blood) expands alpha **behind** the fill. Spread is 0–12 physical pixels before the transform. At `sx: 0.82` a 3 px outline becomes 2.46 px horizontally. Check the hole in the R. For an open-face look on a solid ground, match the fill to that ground. For a whole paragraph choose a face with the right proportions.

## Set the line by ink

- **Measure what you draw.** `TypeStyle.width` pairs with `Stage.type_line`. Try −0.04 em for a poster, natural spacing for body copy, +0.08 em for an uppercase label. At 80 pt the first removes 3.2 pt per gap. Inspect pairs at 1:1.
- **Measure once where accuracy matters.** In the constructor `exact_advance` places the next run, `exact_ink` locates visible edges and `TypeBox.measure` gets baseline and cap height. `draw_text_tracked_at` accepts `exact_char_offsets`. For a registered file use [FaceTable.measure](../../../src/stage/text/type_style.blood) and `covers`. Test every glyph, punctuation included. Platform fallback can change both ink and metrics.
- **Load a face from a `.ttc`/`.otc` collection.** On macOS and Linux, pass `"path#PostScriptName"` to `register_font_file` or call [`register_font_face`](../../../src/stage/text/font_collection.blood) (slots `16..=255`, exact case-sensitive PostScript name). Every drawn custom face slot (`16..=255`) must also be listed in `Scene.fonts` (on macOS, `FontSpec { slot, spec: postscript_name }` for a collection face); otherwise `--lint` reports `missing_scene_font` and capture (`capture_scene_gpu_canvas` and `export_scene_png`, including `--still`, `--crop`, `--beats`, `--strip` and `--no-verify`) fails closed with `ErrorKind.Host` instead of falling back to the system font. On macOS, project monospace font-fallback checks resolve against SF Mono (matching the Metal renderer, falling back to the user fixed-pitch font only if unavailable). Registered-font runs containing valid UTF-8 characters outside the 99-glyph table are measured with cached exact shaped advances during `--lint`. Inspect names with `ttc_list_faces`; on Windows, extract a standalone font with `ttc_extract_face_by_psname` first.
- **Declare a 3D plate behind overlay type.** Because `Scene3D` is path-traced on the GPU, the CPU verifier otherwise checks text contrast against the theme's base tone. Call [`Stage.plate_ground(rect, color)`](../../../src/stage/plate_ground.blood) (canvas points) or `Stage.plate_ground_full(color)` once per frame in the same pass as the type; it draws nothing and sits beneath all 2D fills, surfaces and stamps (up to 64 backdrop stamps per audited frame, shared with `OpticalBeam` and `InkWater`).
- **Reserve the widest number.** Keep the decimal, unit and suffix still. Align by the decimal or use fixed cells. Verify the frame that gains a digit and the frame that loses one.
- **Reveal one thought.** Pass a [TextReveal](../../../src/stage/text/reveal.blood) inside `TextRevealSpec` to `Stage.text`. Use `RollUp` in a clipped slot, `InkSweep` over a fixed line, `LetterRise` over a matching ground, `KerningSnap` for a title, `Odometer` for digits. Runs and paired slot, wipe, seated and odometer masks expand symmetrically through height-only `AutoTextFit` so taller measured faces clear descenders without shifting baselines. Land the stressed word on the voice. Start the hold after `settled_ns`.
- **Copy-free rolling counters and odometers.** Place digits in equal-width tabular cells inside a tight vertical aperture clip covering **both** ink and glow, with a soft top/bottom rim fade. Bound each column's reel speed (for example a capped number of turns per column) rather than driving a drum from `raw_value / 10^k` on huge jumps, which aliases into noise. Attach `LayerEffect.directional_blur(DirectionalBlur.bridge_taps(0.0, dy_px, taps))` (`90°` vertical) on the reel layer so fast spins smear continuously instead of stamping ghost digits. Caveat: [draw_slot_roll and draw_masked_rise](../../../src/stage/draw.blood) size their mask boxes with the `text_w` estimate, which can clip or over-pad registered custom faces; measure registered faces with `FaceTable.measure` and build an explicit clipped layer until a composable outline-type module lands.
- **For independent glyphs** build `SfText.animator_layout` once. [Stage.animated_text](../../../src/stage/text_animator.blood) takes a `TextAnimator` stack and [RangeSelector](../../../src/stage/text/text_animator_range.blood) slices. Animate by grapheme, non-space character, word or line. `animated_text_along` takes path segments and `AnimatedTextSpec`. Handle the returned error, especially `MissingOutline`. These letters consume triangles.

## Panels, glass and light

Use `Stage.surface` with `bloodshot.gpu.Surface.sculpted(radius)`, `.brushed(radius)` or `.glass(radius)`. Put content above the surface. For flat rules, discs and labels (as in [Copper Relay](../examples/copper_relay.blood)), prefer `draw_panel` with `PanelSpec` and `draw_text` with `TextSpec` ([stage_specs](../../../src/stage/stage_specs.blood)). Set nested radii from the same center: `inner = max(0, outer − inset)`. Move an edge behind the glass so the refraction is visible. Check small type over the palest and darkest frames after the [grade](grade.md).

A [LayerTransform](../../../src/stage/layer/transform.blood) transforms and fades a group once. Rotation is in degrees; blur is in pixels. Bracket flat, non-nested runs. Layers composite above unlayered art in declaration order. Up to 64 layers, [16 effects per layer](../../../src/stage/effects/contract.blood). `CameraRig` projects `LayerEffect.mask`, active `DisplaceRamp` endpoints on `LayerEffect.turbulent_displace` (`ramp: Option<DisplaceRamp> = .None`, also wired in project JSON), and perspective-warp / corner-pin layer effects (including source crop and near-plane depth limit) in backing pixels alongside the layer (identity poses stay bit-identical). On a `CanvasSpec { deep: true, .. }` canvas, `MacroLens` and `CinemaGrade` run in linear float, [Stage.adjust](../../../src/stage/effects/contract.blood) (`stage.adjust(v, clear, effects, opacity)`) seals any open layer and applies a source-free whole-frame adjustment layer over everything composited so far, and stills write true 16-bit straight-alpha sRGB RGBA PNGs (failing closed on readback error) on macOS, Linux and Windows. Use `Stage.place_bleed` or `bleed_begin(v)` / `bleed_end(v)` for deliberate exits across an edge; `Stage.image` calls inside `bleed_begin` / `bleed_end` are also exempt from edge-overflow checks, including inside a moving layer. `Stage.image_clipped` and `Stage.video_clipped` with an explicit non-empty clip rect — including one equal to the full viewport — also pass edge-overflow checks when the clipped visible region stays inside the viewport (unclipped spills and zero/no-clip rects still fail).

**Craft over filler.** Build cards and trays from `Stage.surface` with real tonal contrast, give condensed display type deliberate optical sizing and tracking, and smear fast motion with `LayerEffect.directional_blur` — skip flat gray boxes, generic traffic-light card decks, blurry polka-dot bokeh and stacked alpha copies.

**Ink in water.** Leave the root unfilled. Call `water(mut stage, bloodshot.secs(sample.t_ns))` inside the painter. [Stage.ink_water](../../../src/stage/frame.blood) keeps a full-frame field fixed under the vector camera. The wave starts at the receiver on contact and lasts 2.5 seconds.

```blood
priv fn water(mut stage: bloodshot.Stage, now: f32) {
    let wave = bloodshot.gpu.InkPulse.fired(802.0, 270.0, 1.5, now, 0.8)
    let field = bloodshot.gpu.InkWater.new().with_drop(802.0, 270.0).with_pulse(0, wave)
    stage.ink_water(stage.canvas, field, now)
}
```

[InkWater](../../../src/shading/stamps/ink_water.blood) holds six pulse slots and costs three shader rects. Its [Metal pass](../../../src/mac/shaders/shader_ink_local.metal.inc) defaults to a `#0A0A0A` ground in sRGB; chain `.with_ground(color)` for a custom backdrop, `.looped(period_s)` for a closed circular drift orbit (bit-identical at `t = 0` and `t = period_s`), or set `linear: true` to write and composite in linear light. When drawn in the same frame as `Scene3D`, `InkWater` composites on top of the 3D image and does not affect `BLOODSHOT_AOV=matte`. For light in the foreground, use `Stage.shader`. Pair `optical_beam_rect` with [ShaderKind.beam](../../../src/shading/stamps/shader.blood) for `OpticalBeam` (set `preserve_hue: true` on `ShaderKind.OpticalBeam` to keep the hot fringe, halation and white-hot core on `tint`'s own hue instead of shifting warm beams toward incandescent orange), or `ShaderKind.hatch` for `HatchSpan`. For custom MSL stamps, [CustomShaderSpec](../../../src/shading/stamps/shader_registry.blood) accepts `denoise: true` (default `false`) to run OIDN color-only HDR denoising with firefly clamping over the linear `RGBA16Float` base plate after a `half4` stamp on macOS (fails cleanly if OIDN cannot load or on a `uchar4` stamp; ignored on non-Metal hosts). Let the camera project the stamp. [Budget](../../../src/scene/budget.blood) each pass for 256 shader rects; each frame gets 4,096 quads, 4,096 strokes and 4,096 UI triangles.

## Give each mark an owner

| Subject | Start here | Test |
|---|---|---|
| Diagram | [Sketch.path](../../../src/stage/sketch_path.blood), [bezier_arc](../../../src/stage/sketch.blood), `quad_t_at_arc`, `arrow_head` | Share one distance between the packet and trail head. Sample an earlier distance for the tail. Meet the node at its edge. |
| Animated shape | [ShapePath](../../../src/stage/shape/path.blood): `rectangle`, `ellipse`, `polystar`, `merge_paths`, `round_corners`, `offset_path`, `trim_paths`, `to_sketch` | Check closed contours and winding. Trim start/end are percentages. |
| Chart | [draw_bar_chart, draw_sparkline](../../../src/stage/kit/charts.blood) | Keep a common zero for bar lengths. Preserve units, ties and mark identity through sorting. Inspect f−1, f, f+1 at rank changes. |
| Interface | [Cursor](../../../src/stage/kit/cursor.blood), [menus](../../../src/stage/kit/menus.blood), [terminal](../../../src/stage/kit/terminal.blood), [tokens](../../../src/stage/kit/token_stream.blood), [annotations](../../../src/stage/kit/annotate.blood) | Land the hotspot, compress on press, show a response before moving on. Group typing in bursts. |
| Symbol | `ImageSpec.sf_symbol` on supported systems or an asset in `Scene.images`, then `Stage.image` | Slots are 1–64. Capture and post-pass previews bleed neighbor RGB into `alpha == 0` texels on upload and downsample minified `Scene.images` with a cached separable premultiplied-linear area filter across 1×/2×/4× scales; on macOS, untagged sRGB 8-bit RGBA PNGs copy straight-alpha bytes directly without a premultiplied round-trip. |

Watch once at the smallest delivery size. If the viewer has to pause, first give the eye more time in a stationary frame.
