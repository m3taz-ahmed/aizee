# Make the consequence readable

Draw the last frame that proves the point. Now draw the frame just before the change. In [Copper Relay](first-film.md#lesson-1-hear-the-contact), the lamp is dark, the receiving socket is empty and the pin has a clear path. A glowing socket in the opening frame would give the ending away.

## Block the cut

1. **Silhouette.** Mark the sender, receiver and negative space between them. At thumbnail size, check where the eye goes before and after contact. Move a tangent apart or overlap decisively.
2. **Value.** Reduce the picture to three masses. Spend the strongest local contrast on the event. On a shiny object this may take a dark card beside the key.
3. **Action.** Pick the instant of commitment: a button bottoms out, a weight leaves a hand, a number goes final. Hold the cause and effect in one frame if the viewer needs to connect them. Mute the film. Then listen to the main transient alone. Do the pictures and sound agree?
4. **Hold.** Count reading time from the last important word becoming clear. Start with `max(0.6, words / 3.5)` seconds for simple copy. Give code, unfamiliar units and comparisons more time. For a stagger of n lines, subtract `(n−1) × delay + travel + settle` from the time available.

If identity matters across a cut, carry a notch, baseline, screen direction or speed through it. Cross a line of action in a visible move or a neutral view. To suggest an event outside the frame, let something leave and hold on a delayed reaction: a quivering surface, a change of light, a clatter.

## Set one clock

Use [BeatGrid](../../../src/core/rhythm.blood) for a tempo or `frame_to_ns(frame, fps)` for an edit. Compute every boundary from its index. Repeatedly adding one rounded frame duration drifts. At 120 BPM, `beat_ns(3)` is the picture cue at 1,500,000,000 ns; `beat_s(3)` puts the tick at 1.5 s. `Seq.beat` labels the current cursor.

Schedule a track in the constructor, keep the `Prop` on the rig, and put `seq.compile_timeline()?` in the scene. Read it with `stage.at(prop.id, sample)` inside the painter.

```blood
priv fn slide(mut seq: bloodshot.Seq) -> bloodshot.Prop {
    let x = seq.prop("caption.x", 84.0)
    x.ease_at(mut seq, 168.0, bloodshot.EaseSpan {
        at_ns: bloodshot.ms(250),
        duration_ns: bloodshot.ms(420),
        ease: bloodshot.Ease.snap(),
    })
    x
}
```

Use `sample.t_ns` for continuous motion, including shutter taps. Declare actual edits in `Scene.cuts` (nanoseconds); switch on `sample.t_ns >= cut_ns`. This keeps taps in their shot. Adding cuts to suppress a bad join loses the check you need. Declare intentional fast whip-pans in `Scene.whips` (so shutter taps are not clamped) and intentional still frames in `Scene.holds` (so QA does not flag `frozen_spans`).

## Look at the spacing

Plot a landmark at `f−2, f−1, f, f+1, f+2`. The relay covers 540 pt in one second as `540 u²`. It travels only 135 pt in the first half and **17.85 pt in the last frame**. Easing out before contact would take the force out of the hit.

| Action | [Curve](../../../src/core/ease.blood) or [spring](../../../src/core/dsl.blood) | Inspect |
|---|---|---|
| Arrive and read | `Ease.snap()`, `ExpoOut`, `CircOut`, `spring_snappy()` | First-frame jump and final stability |
| Push, pan, leave | `Ease.whip()`, `spring_camera()`, `Ease.exit()` | Peak speed, exits through the edge |
| Pull back and hit | `anticipate_and_snap` or an explicit counter-pose and acceleration | Source of force and hard stop |
| Redirect a moving control | `Prop.spring_at` on its existing track | Position and velocity at the interruption |
| Press or wobble | `spring_tactile()`, `spring_settle()`; `spring_jelly()` only on a small accent | Clearance at overshoot. Jelly can travel another 27.5%. |
| Change brightness, alpha or blur | `ramp`, `Smoothstep`, `smoother` | Preserve contrast during the change. Keep the latter two off all spatial motion. |

A cubic `Ease.Bezier` draws **time vs progress**. Where defined, endpoint slopes are `y1/x1` and `(1−y2)/(1−x2)`. Multiply by distance/duration to match speeds at a join.

Separate the **route** from its **speed**. [PointTrack.compile](../../../src/core/anim/spatial.blood) builds an arc-length table. Spatial handles are offsets from the key. Temporal ease controls distance traveled. Use `compile_roving` to time intermediate keys by distance between two fixed keys. At a corner, compare incoming and outgoing velocities with `pose_side`.

For a held drawing under a moving camera, make `let cel = bloodshot.ExprTime.at(sample.t_ns).posterize_time(12u32, 1u32)`. Read [ScalarTrack](../../../src/core/anim/keyframes.blood) or `PointTrack` with `value_at_time(cel)`; sample the camera on the original clock. [ExprTime](../../../src/core/anim/expressions.blood) applies offsets and holds in call order. `loop_in` and `loop_out` operate outside the authored keys.

**Stop the world under a live camera.** In `pkg/timeline/time_ramp.blood`, `timeline.TimeRamp.compile` binds output frames to source frames with signed rates. `exposure` maps the open, center and close through the ramp. Use `first_crossing` for a cue that fires once even if the source reverses.

**Schedule the end of the spring.** From rest at critical damping, residual distance is `D × (1 + ωt) × exp(−ωt)`, `ω = 2π / duration`. A 420 px camera move with a 0.56 s spring still has 5.71 px to go at nominal duration. Allow **49 frames** at 60 fps to get within 0.5 px. Check with the [Blood calculator](../scripts/shot):

```sh
skills/bloodshot/scripts/shot spring 420 --duration 0.56 --tolerance 0.5 --fps 60
```

## Blur, proof and safety

- **Motion blur:** fast curves (`Ease.snap()`, `Ease.whip()`, `spring_snappy()`, `spring_camera()`) peak at high `px/frame`. Keep the default `ShutterMode.Auto` (180°, `Hann`) and bridge any layer moving `> ~1.5–2 px/tap` (`> ~24–32 px` across 16 taps) with `DirectionalBlur.bridge_taps` (see [camera.md](camera.md#one-exposure)) so fast moves smear cleanly instead of leaving ghost copies.
- **Visual proof before render:** approve `--stills`, `beats` or `strip` (including a mid-move shuttered frame and a 1:1 `--crop` on fine type or contacts) beside your reference before starting a full 60 fps render.
- **Flash safety:** keep both general-luminance and saturated-red flashes to **≤ 2 per sliding second** (WCAG 2.3.1 hard limit is 3), including the worst-ninth / local window and across cuts and loop seams. Verify with [qa](qa.md#flash-safety).

## Close a loop

For N output frames, ensure virtual **frame N matches frame 0**: position, velocity, gaze, emitter phase, light and sound. Deliver `[0,N)`. Compare the `N−1 → 0` transition against `0 → 1` so the wrap takes one natural step with neither a duplicate-frame hitch nor a jump. Include births from the previous cycle, warm the simulation to a repeatable state, pass `--loop` when rendering or taking `--stills` so centered motion-blur shutter taps and `ShutterMode.Auto` probes wrap across the seam (unless `Scene.cuts` declares a cut at `0` or `duration_ns`), fold audio tails with `Score.bounce_loop` and [test the decoded seam](qa.md#inspect-the-decode).
