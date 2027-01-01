# Camera, focus and shutter

Name the thing a move reveals. Keep a fixed view as a reference. If a pan weakens the contact, let the subject travel through the frame.

## Pick the projection

| Need | Use |
|---|---|
| Sharp vector UI or a diagram | Build [CameraRig](../../../src/stage/camera/rig2d.blood) on the timeline before compiling. `pan`, `push_in`, `reset` work in points and nanoseconds. Put the rig in `Scene.camera`. Leave content, surfaces and clips in world coordinates. |
| A printed sheet tilts and its near edge goes soft | [MacroLens](../../../src/stage/camera/lens.blood) reprojects pixels. Hand `Stage.set_lens` a `LensPose`. [bloodshot.lens.Shot](../../../src/stage/camera/lens_shot.blood) adjusts coverage for tilt and roll; use `raw()` for the pose. Keep lens zoom near 1 when type matters. |
| Parallax, real reflections or depth of field | `Scene3D` with [Camera3D.photograph](../../../src/scene/photography.blood). Set sightline and focus separately. |
| A move that holds a mark | [Camera3D.finder](../../../src/scene/camera/viewfinder.blood), `Viewfinder.project`, `FrameBounds.zoom_to`, `Camera3D.pin_subject`. [Crane3D.prime](../../../src/scene/camera/crane3d.blood) frames a span with a fixed focal length. |
| Fit a camera to a box or points | Run `./scripts/measure fit` ([measure_cli_geom](../../../src/host/measure/measure_cli_geom.blood), wrapping `land_camera_on_box` and `fit_camera_points` in [measure_fit](../../../src/host/measure/measure_fit.blood), level Y-up). Frame a box or sphere with `--box X0,Y0,Z0,X1,Y1,Z1` or `--radius R` (`--center X,Y,Z`, default `0,0,0`), plus `--dir` (`0,0,-1`), `--up` (`0,1,0`), `--fov` (`1..160`, default `40`), `--size WxH` (`1920x1080`), `--aspect F`, `--at [px:]X,Y` (`0.5,0.5`), and `--fill F` (`0.7`) or `--pixel-radius PX`. Or solve from at least 3 correspondences with `--points X,Y,Z:PX,PY;...` (`--init-eye` default `0,0,5`, `--init-target` default `0,0,0`, `--lock-fov`). Add `--json` for `eye`, `target`, `fov_y_deg`, `distance` and `reproj_err_px`. The underlying Blood helpers remain `priv fn` in `namespace bloodshot`. |

```blood
priv fn push(mut seq: bloodshot.Seq) -> bloodshot.CameraRig {
    let cam = bloodshot.CameraRig.build(mut seq.tl, 960.0, 540.0)
    let _ = cam.push_in(mut seq.tl, bloodshot.CameraPushSpec { at_ns: bloodshot.ms(500), center_x: 740.0, center_y: 270.0, zoom: 1.6, beat_ns: bloodshot.ms(500) })
    cam
}
```

Use `let cam = push(mut seq)` before `compile_timeline`, then `camera: .Some(cam)` on the scene. The receiver moves toward the center as the approaching pin comes into view. Check whether it costs too much of the approach.

## Focus on a surface

Choose where to stand for perspective. Change focal length from there to frame the picture. In [Celadon](../examples/celadon.blood), one unit is 100 mm. The active gate is 0.24 units high, the lens 0.49 units long: 24 mm and 49 mm. The eye aims below the rim while the focus plane tracks the **near lip**.

```text
forward           = unit(target − eye)
focus distance    = dot(focus point − eye, forward)
vertical field    = 2 atan(sensor height / (2 × focal length))
pupil radius      = focal length / (2 × f-number)
height at depth z = z × sensor height / focal length
detail in pixels  = detail × output height / height at z
```

Focus must be positive. Set f-number to zero for a pinhole test. Then open the aperture and compare. Try a rack in optical power `1/distance`. Watch which plane becomes sharp on the way.

```sh
skills/bloodshot/scripts/shot lens --focal 50 --depth 500 --detail 0.4 --sensor 24 --height 1080
```

All lengths here are in mm. The frame covers 240 mm vertically, so a 0.4 mm chip is **1.8 pixels** high before foreshortening, blur or compression.

## Turn a flat picture into a room

1. Keep the real aspect and crop. Mark the corners, a baseline and three landmarks. For a centered plane of height H parallel to the sensor, set distance to `H × focal / sensor height`. Map top-left normalized `(u,v)` to `((u−0.5) × width, (0.5−v) × H)` about its center.
2. Match the last flat exposure and first dimensional one. Compare landmarks, light and black point under one display transform. Check the finest type. A doubled grade looks like a lighting change.
3. Carry speed through the join. For constant proportional growth interpolate log magnification. Reveal depth through contact shadows, a moving reflection or a reachable horizon. On the way back, return the fixed marks and leave one visible consequence.
4. Cutting under a wipe? The occluder must cover both views at **every shutter tap**. Check the closest frames on each side.

## One exposure

At 60 fps, 180° lasts 8.333 ms. A subject traveling 18 pixels per frame smears about 9 px at constant speed. More time samples smooth that trail. A shorter shutter shortens it.

```sh
skills/bloodshot/scripts/shot cue f90 --fps 60 --deg 180 --taps 8 --step 18
```

**What reaches MetalRT?** [Camera3D.roll_deg](../../../src/scene/scene3d.blood) banks the camera body clockwise looking at the subject. Give it **degrees**. The [camera packet](../../../src/scene/scene3d_abi.blood) carries open and close roll in `bank.xy`. The [lens](../../../src/mac/shaders/pathtrace_msl_common.metal.inc) takes the short turn and converts to radians. For a full barrel roll, animate the intermediate poses.

- **2D layer 1 — adaptive outer shutter (default):** `BlurConfig` and 2D CLI renders default to `ShutterMode.Auto` at 180° with `ShutterKernel.Hann` and motion-masked dither (`--shutter-samples auto`, or fixed `1..=16`; `--shutter-deg` accepts `0..=360`; `--shutter-kernel` takes `box`, `trap` or `hann`). [AdaptiveProbe](../../../src/host/capture/shutter.blood) measures visible motion (including layer-transformed images and triangles, plus isolated-group `outer` transforms) across three frames inside the [ShotWindow](../../../src/core/shot_window.blood) and chooses `1, 2, 4, 8` or `16` linear-light taps. Static 2D frames, `--draft`, `--previs`, bare `--still` (without `--match-render`, `--shutter-samples`, `--shutter-deg`, `--shutter-kernel`, `--no-dither`, or a covering `--shutter-range`), `shutter_deg == 0` and any frame with an active `Scene3D` stay at **1** outer tap. An explicit `CanvasSpec.shutter_samples > 1` or `--shutter-samples 1` keeps that fixed count.
- **2D layer 2 — continuous directional blur (no ghost copies):** discrete taps separate into visible copies whenever a layer travels more than **~1.5–2 px per tap** (`> ~24–32 px` across a 16-tap shutter). On fast whip-pans, slams and rolling counters, attach [LayerEffect.directional_blur](../../../src/stage/effects/directional_blur.blood) (up to 336 taps of exact bilinear premultiplied linear RGBA, `0..160 px`, zero temporal jitter):
  - `DirectionalBlur.bridge_taps(dx_px, dy_px, taps)` takes the layer's displacement across one shutter exposure and the active outer tap count (`stage.output.shutter_samples`); it stays `0` when `hypot(dx, dy) / taps <= 1.5` and otherwise emits `clamp(step * 1.15, 0.0, 160.0)` along the motion angle with `edge: .Transparent`.
  - `DirectionalBlur.from_velocity(vx_px_per_s, vy_px_per_s, shutter_s)` produces the full single-tap streak (`0` below `0.5 px` or on non-finite input, clamped to `160 px`, `90°` = down, `edge: .Transparent`).
- **Declare whips and holds:** put intentional fast slide or whip-pan ranges in `Scene.whips` (`Vec<Span>`) so `verify` accepts the speed without clamping shutter taps the way `Scene.cuts` does. Put intentional still ranges (benchmark cards, code blocks, end cards) in `Scene.holds` (or `qa --hold FROM..TO`) to exempt them from `frozen_spans` while keeping all other picture-health checks active.
- **One outer tap (3D `Scene3D`):** because `ShutterMode.Auto` keeps `Scene3D` frames at one outer tap, [Stage.shutter_s](../../../src/stage/eval.blood) stays live in **seconds**, `angle / (360 × fps)`, shortened at an approaching cut. Evaluate the open camera at the frame time and the close camera that many seconds later. Pass both to `Scene3D.begin_shutter` and pair the transforms with `moving_instance` (or `moving_instance_trs`). With an explicit multi-tap override (`--shutter-samples N`), `shutter_s` is zero; recompute the pose at each tap.
- **Inside a path:** the [kernel](../../../src/mac/shaders/pathtrace_kernel.metal.inc) samples a **unitless fraction** of the interval between the supplied poses. The angle alone cannot move a static camera. The field called `cam.shutter.x` in the [Metal layout](../../../src/gpu/pathtrace_camera_abi.h) holds the close pupil radius in scene units.
- **Fast spin or deformation:** linear `moving_instance` pinches fast rotations; use `Scene3D.moving_instance_trs(mesh, open, close, mat)` for 9-keyframe quaternion-SLERP motion blur (orthogonal shear-free poses, up to 180°/shutter, zero radial pinching) and a [shutter mesh](geometry.md#place-and-deform) for bending. For cameras mounted on tumbling rigs, use `Camera3D.with_up(up)` or `Camera3D.from_basis(pose, fov_y_deg, focus_distance)` (`+y` up, `-z` forward).

Compare a [frozen pose, a matching exposure and a short clip](iteration.md). A jump in every landmark points to placement or time. A jump confined to a highlight suggests a surface, reflection or sampling issue.
