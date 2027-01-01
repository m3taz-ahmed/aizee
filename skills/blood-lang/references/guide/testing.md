# Testing and Verification

## Tests and assertions

```blood
test "greets" { assert greet("blood") == "hello, blood" }
test "rt" (seed: u64) { provide { std.sys.MemFs } { assert round_trip()? == "hi" } }
```

- Tests in `*_tests.blood` allow `provide` and `?`.
- Attributes: `@tag("slow")`, `@skip("why")`, `@timeout(ms: 500)`,
  `@target(os: "macos")` (or `linux`, `windows`, `wasm`).
- `(seed: u64)` runs seeds 0-7. `(seed: u64, mut t: std.Tape)` draws from `t` (`t.pick(100)`):
  VM default (`--replay` token, shrinks failed `assert`); also `--engine native`/`--release`.
- `assert` uses the built-in check in tests or with `std.test.Asserts` (`needs`/lexical `provide`);
  else traps. `==` can show both values; `Asserts.check` calls its layer.
- Helpers: `std.test.assert_eq(label, got, want)`, `fail_msg(label)`.
- `dbg(expr)` returns `expr`, prints stderr (silent: Wasm, release, `--emit ir` even with `--dev`,
  `blood build` without `--dev`). Deps use `std.Log`.

## Test layers

- `std.r#test.TempDir` (linear): `new()`, `with_prefix(p)`, `new_in(base, p)`,
  `t.path()`, `t.join(rel)`, `close(move t)`, `keep(move t) -> str`.
- `provide { std.sys.MemFs }`: in-memory `std.sys.Fs`; owned `std.r#test.MemFs.new()` has `write`,
  `read_text`, `list`, `remove_tree`.
- Crash sweeps: `provide { std.sim.SimDisk, std.sys.SimFs, Target }` (`std.sim.CutSweepTarget`
  layer: `setup`, `run`, `verify`, `needs { std.sys.Fs }`), call `std.sim.sim_fs_cut_sweep()?`.
  Replays power loss after `run` and before/after each mutating `Fs` edge (cuts fail with
  `IoError`). `CutSweep`: `baseline()`, `passed()`, `edges()`, `checks()`, `first_bad()`
  (`(0, true)` = post-`run`). See `blood show --docs std.sim.sim_fs_cut_sweep`.
- Fresh per `provide`: `std.sys.Clock.Test`, `Env.Test`, `Stdio.Capture`, via
  `Clock.TestControl`, `Env.TestControl`, `Stdio.CaptureControl`. Stateless: `Clock.Fixed`,
  `Stdio.{Null,BrokenPipe,Full}`, `Random.Fixed`, `Fs.Empty`.

## `blood test` flags

| Flag | Effect |
|---|---|
| `TARGET...` | Non-test: sibling `*_tests.blood` + 1-hop callers (`--all-reaching` widens). |
| `-k TEXT`, `--list` | Name filter; list only. |
| `--tag A,B`, `--skip-tag A` | Tagged A or B (repeat for both); exclude A. |
| `--seeds START:COUNT`, `--seed S` | Sweep (`COUNT`=`0:COUNT`); no `--fuzz`/`--replay`. |
| `--fuzz N\|Ns` | VM candidate (N) or timed (Ns) search. |
| `--replay TOKEN` | Runner `bt1_` token alone (no targets/`-k`/tags). |
| `--engine vm\|native` | Fibers, extra-param tapes, taped `--replay`, `--fuzz`, `--trace` need `vm`. |
| `--dev`, `--release` | -O0 (default)/-O3; `--guard` (no `--fuzz`) or `--asan`/`--tsan`/`--ubsan` (`--ubsan`: C/Obj-C only; Blood checks arithmetic/bounds). |
| `--trace TEST\|TOKEN` | One VM case (seeded TEST: `--seed S`): verdict, frames, last 256 events. |
| `--show-output`, `--slowest N`, `--last`, `--failed`, `--update` | Output; N slowest; report; rerun fails; may edit sources. |

No match exits `2`.

## `pkg/verify`

Add via `blood pkg add verify --test` (`test_deps`).

```blood
test "zigzag" {
    verify.property(seed: 494, trials: 200) { mut t =>
        let bits = t.draw<u64>()
        zigzag_decode(zigzag_encode(bits)) == bits
    }
}
```

- `verify.property(seed:, trials:) { mut t => ... }`/`verify.check` run tape properties
  (shrinking, `replay:`, `regress:`); `verify.compare` shrinks differential failures.
  `t.draw<T>()`, `pick(n)`, `uint_span(lo, hi)`, `vec(max, elem)`.
- `verify.ReachTracker.new()` catches vacuous passes: declare `rt.expect(.Sometimes, name)`
  (`.Always`, `.Reachable`), record `always`, `always_or_unreachable`, `sometimes`, `reachable`,
  `unreachable`, then `rt.assert_all()`.
- `Model<S, A>`: `init`, `actions`, `step` (`Option<S>`), `check`. Bind:
  `let sp = verify.spec<M, S, A>(model)`; drivers `explore`, `liveness`,
  `conform` (`Sut<S, A>`), `linearizable`, plus `try_*`.
  `verify.simulate`/`simulate_with` need no model.
- Model drivers assert `.Proved` (`linearizable` with `replay` also takes `.Sampled`); `property`,
  `compare`, `sp.campaign` take either. `try_*`, `simulate`, `verify.campaign` assert nothing:
  call `proof.assert_ok()`/`explored.verdict.assert_proved()`. Mutation:
  `verify.breaks(mutant, proof, .{}).assert_caught()`, `verify.assert_all_break(checks)`.
- `Proof<A>`: `.Proved`, `.Bounded`, `.Sampled`, `.Violated`, `.Unknown` (inconclusive).
- `--replay` needs a valid `bt1_` token (<=1,048,576 draws) naming an exact seeded root (no
  normalization); draws must fit and be read in full. Pass `pkg/verify` tokens to
  `replay:`/`regress:`, `verify.replay_simulate`, or `Spec.replay_trace`.

See also: `blood guide std`, `blood map --sig 'verify.*'`.
