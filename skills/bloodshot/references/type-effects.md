# Display typography and composable text effects

Shape display type once outside `Painter.draw` into outline triangles, then compose pure per-glyph
transforms and optical layer passes each frame. Everything lives in `namespace bloodshot` under
`src/stage/text/`.

## Low-level outline primitive

`TextInkTri` (32-byte baseline-local triangle, `ax..cy`, `cluster`, `flags`) and `GlyphInkBounds`
(`il, ir, it, ib`, y-down relative to the baseline) are public. On any `TextAnimatorLayout`:

- `layout.cluster_triangles(i)` returns the sorted `[TextInkTri]` slice for cluster `i`.
- `layout.cluster_ink_bounds(i)` returns `Option<GlyphInkBounds>` in cluster-local coordinates.
- `layout.ink_bounds()` returns `Option<GlyphInkBounds>` across the whole paragraph.

Drop down to these whenever you want a custom SDF bake, warp, or renderer.

## `DisplayLine` and `GlyphPose`

```blood
let face = bloodshot.DisplayFace {
    slot: 16u8, size_pt: 240.0, squeeze: 0.72, tracking_em: -0.02, hang_leading: true
}
let line = bloodshot.DisplayLine.shape("150", face)?
let spot = bloodshot.DisplaySpot {
    x: 960.0, y: line.baseline_for_center(540.0), align: 0.5, ink: hero_ink, seat_sole: true
}
line.draw_with(mut stage, spot) { i, n =>
    let rise = bloodshot.MaskedRise { since_s: t, lean: 0.08 }.pose(i, n, line.face.size_pt)
    let land = bloodshot.WordLanding { since_s: t, from_scale: 1.0, from_track_em: 0.12 }.pose(i, n, line.face.size_pt)
    rise.then(land)
}
```

- `DisplayFace.squeeze` condenses or expands horizontally without re-shaping.
- `DisplayFace.hang_leading` optically hangs a leading `1` and leading/trailing punctuation outside
  the alignment edge.
- `DisplaySpot.seat_sole` snaps small baseline overshoot/drift so flat display caps sit strictly on
  `y` (true descenders are left alone).
- `GlyphPose.then` and `compose_glyph_effects` stack any combination of `GlyphEffect` variants
  (`.Pose`, `.Rise`, `.Landing`, `.Push`, `.Scatter`, `.Typewriter`).
- `StaggerOrder` orders glyphs deterministically: `.LeftToRight`, `.RightToLeft`, `.CenterOut`,
  `.EdgesIn`, and `.Random { seed }`.

## Built-in effects and passes

| Type / fn | Purpose |
|---|---|
| `type_spring`, `impact_push`, `impact_ring` | Closed-form `(response_s, damping)` spring, single-sided kick pulse (peaks at `over_s / 6`), and damped ring. |
| `MaskedRise` | Per-letter spring rise (and optional exit) through a tight feathered baseline aperture with arrival/exit defocus and optional `lean`. Call `.draw` for the masked layer or `.pose` to stack. |
| `WordLanding` | Scale-settle, slide-in, kerning snap (`from_track_em`), and tilt landing, plus `.kick(n)` and `.flare(n)` envelopes. |
| `PushThrough` | Exponential dive-through scale, radial spread, fade, and `.blur_px()`. |
| `GlyphScatter` | Seeded per-glyph burst (`amount: 0 -> 1`) or assemble (`1 -> 0`) with gravity and spin. |
| `Typewriter` | Staggered glyph reveal plus `.draw_cursor` blinking caret. |
| `Scramble` | Deterministic glyph-resolve via `.resolve(target, alphabet)` or zero-shaping `.draw` from a pre-shaped pool `DisplayLine`. |
| `MirrorReflect` | Vertical reflection across `at.y + gap_pt` with depth fade, `squash_y`, `skew_x`, blur, and optional animated ripple. Use `.draw_layer` + `.reflect_pose` to reflect animated poses. |
| `HalationPass` / `draw_halated` | Two-width (tight + wide, optional ambient) linear-light glow. `draw_halated` places the glow layer behind a second crisp ink layer so the core never washes out; `.adjust` runs once over a `CanvasSpec.deep` frame with zero extra triangles. |
| `TabularDigits` / `Odometer` | Cylindrical mechanical odometer (`1..=16` digits, commas, decimals, optional `prefix`/`suffix`). Top `carry_wheels` use exact cascading `9 -> 0` carry; lower wheels use bounded whole-turn reels (`<= max_digits_per_frame`) with per-wheel vertical `DirectionalBlur` before the aperture mask. Sync sound ticks to `Odometer.lock_time(col)`. |
| `CaptionCue` / `draw_captions` | Word-timed captions (`CaptionWord`, `CaptionStyle`, `CaptionHighlight`: `.Ink`, `.Underline`, `.Tint`, optional `Stage.surface` plate), `active_caption`, and pure-Blood `format_srt` / `format_vtt(cues, word_timing)` export. |
| `SvgStyle` / `draw_svg` | Draws a parsed `SvgDocument` (`parse_svg`) onto `Stage` (`src/stage/svg.blood`): filled compound paths with holes via `SvgPath.triangulate` (shared interior edges marked `TRI_SHARP_*`), stroked polylines via `SvgPath.flatten` (chunked across `CTX_STROKES`), `viewBox` mapping with centered aspect-preserving fit, `opacity`, optional `tint`, and atomic `max_tris` / `max_strokes` guards (`fails { Error }`). |

## Triangle budget and static tracked labels

- `DisplayFace.shape_scale` defaults to `clamp(size_pt / 42, 1, 5)` above 48 pt so large display
  titles stay crisp and well inside the 4,096-triangle frame budget.
- For multi-layer heroes like `Odometer`, prefer `HalationPass.adjust` (on `CanvasSpec.deep: true`)
  over `draw_halated` so the wheel triangles are emitted once and the aperture mask stays strictly
  before halation.
- `FaceTable.type_line` honors `StyledTextSpec.loose`: keep `0.0` for static tracked labels
  so they do not consume `STAGE_MAX_GLIDES` (96) slots.