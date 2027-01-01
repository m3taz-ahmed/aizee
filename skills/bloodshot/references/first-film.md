# Two shots you can change

Use the repository root after [setup]](https://github.com/anomalyco/bloodshot/blob/dev/docs/setup.md). The [launcher](../../../scripts/bloodshot) finds films by short name. Both **Copper Relay** and **Celadon** ship in the film list, and both lessons generate all their inputs.

## Lesson 1: hear the contact

[Read the film](../examples/copper_relay.blood) or [trace frame 90]](https://github.com/anomalyco/bloodshot/blob/dev/skills/bloodshot/SKILL.md#trace-frame-90-without-rendering) on the CPU first.

```sh
./scripts/bloodshot verify copper_relay
./target/copper_relay --stills target/hit --at f30,f60,f89,f90,f91,f94 --json
```

| Frame | Look for |
|---|---|
| 30 | The pin still touches the sender. The next frame opens the gap. |
| 60 | Half the travel time has elapsed; the pin has covered a quarter of the distance. |
| 89 → 90 | The last 17.85 pt close the gap. At contact the centers are 52 pt apart: 16 + 36. |
| 91 → 94 | The rim catches the light. The lamp takes 64 ms to reach full brightness. |

The eight shutter samples at f90 straddle contact. Compare `./target/copper_relay --still target/pose.png --at f90` with `target/hit/f90.png` to separate placement from blur. Once the sequence reads, play the landing:

```sh
./scripts/bloodshot render copper_relay target/hit.mp4 --from f60 --to f120
./scripts/bloodshot frames target/hit.mp4 --around f30 --out target/landing.png --json
```

The clip covers `[60,120)`. Contact is **clip frame 30**. Check the tick there and listen through the decay. Try doubling `PIN` in a copy: because the motion stops at the sum of the radii, both circles still meet edge to edge.

## Lesson 2: turn a rim into a volume · Scene3D

Use a MetalRT-capable Mac or Linux. [Celadon](../../../src/examples/flagship/celadon.blood) already ships in `src/examples/flagship/` (a reference copy also lives at [examples/celadon.blood](../examples/celadon.blood)).

```sh
./scripts/bloodshot params celadon
./scripts/bloodshot verify celadon
./scripts/bloodshot scout celadon
BLOODSHOT_SPP=8 ./target/celadon --size 640x360 --scale 1 \
  --stills target/cup --at f0,f46,f57,f92,f119 --json
```

The silent move lasts 120 frames. `scout` picks the fastest and tightest views of the rim. Frame 57 adds a common view for lighting tests. One scene unit is 100 mm. Follow `cup()` from the recessed foot up the outside, over the rolled lip and back down inside. The camera aims below the lip and focuses on its near edge. As it rises, the far wall opens up. Check the ellipse, contact shadow and stripe in the glaze.

**Make the stripe wider two ways.** Keep the seed, frame and resolution fixed. Each invocation uses the same binary.

```sh
./target/celadon --lint --set key_width=4.8
./target/celadon --lint --set glaze=0.4
BLOODSHOT_SPP=8 ./target/celadon --size 640x360 --scale 1 \
  --stills target/wide --at f57 --set key_width=4.8
BLOODSHOT_SPP=8 ./target/celadon --size 640x360 --scale 1 \
  --stills target/rough --at f57 --set glaze=0.4
```

Compare all three `f57.png` files. A wider key spreads the same flux across more area and softens the shadow along that axis. A rougher coat spreads the reflection while the light stays put. Choose by the **shadow**. [Move the light across the cup](rendering.md#measure-two-pictures) to check the result. Recheck the chosen look at delivery size and samples before judging fine detail.

## Start your own film

Copy one lesson to `src/examples/flagship/<name>.blood`. Use a unique short name, `namespace bloodshot.<name>`, a leading `///` sentence, a new title and distinct `target/` output names (including the relay WAV). The [leaf batch](../../../src/package.blood) uses `src/examples/**/*.blood`, so `src/examples/studies/` and multi-file films need no manifest edits. For a larger film, put the entry point in `src/examples/<group>/<name>/main.blood` (`namespace bloodshot.<name>`, starting with `a`–`z`) with `*.blood` helper files in the same folder or nested subdirectories (`main.blood` belongs only at the film root). `src/sim/` holds reusable simulation solvers.

Follow the example's Blood syntax (pinned in [scripts/install-toolchain.sh](../../../scripts/install-toolchain.sh) and [scripts/BLOOD_SHA](../../../scripts/BLOOD_SHA)): `let` bindings, `mut` at a mutable argument, `move` when handing over an owner, an explicit trailing `?` on tail-return `fails` expressions (even inside a function that already declares `fails { ... }`), and `provide { bloodshot.FilmHost }` ([run_film](../../../src/host/commands/run_film.blood)) in `main`. Closures use braces (`{ x => ... }`), not Rust-style `|x| ...`; write helpers as `priv fn`, or bind a capture-free code pointer with `let f: fn(T) -> R = { x => ... }` (capturing closures cannot be stored in local bindings; `A -> B` is for borrowed, non-escaping callbacks). Build measurements, assets, geometry, simulation and audio once. Hand the rig to `Scene` and evaluate it from `sample.t_ns` in `Painter.draw`. Keep generated files under `target/`. [Expose the decisions you expect to revisit](iteration.md#give-a-film-controls).
