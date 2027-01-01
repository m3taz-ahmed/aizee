# Effects, Errors and Diagnostics

## Signatures

`fn f(x: T) -> U needs { S } fails { E }`: return first; tests infer `fails`.

- `needs { .. }`: services/composite layers; never concrete layer/value/fn (`effect_kind_mismatch`).
- `fails { .. }`: error types (struct/enum satisfying `Discard`; else `invalid_error_type`); a `fail` the row doesn't name is `unhandled_failure`.
- `service S default L`: `main` can't build an `L` that can fail or has params, `let` or `defer`/`errdefer`; tests write `provide`.

## Services and provide

Roots (`main`, tests) wire `provide { L } { .. }`, and `main` leaves what it provides itself out of its `needs`. Helpers need authority for host services (`service_wiring`).

```blood
test "clock" {
    provide { std.sys.Clock.Fixed } { assert std.sys.Clock.now() == 0 }
}
```

- One `provide` sorts deps and drops stateful layers LIFO. Wrapping layers
  (`layer S.Wrap: S needs { S }`) stack left-to-right above the base in any base position
  (`provide { S.Live, S.Auth, S.Log }`: `S.Log` innermost).
- Services are open interfaces (pure code too): libraries ask `needs { S }`; any pkg writes a
  `layer`.
- Single-service layers are bare (`S = L` disambiguates); `layer B = { A, C }` groups layers; `provide { std.sys.Host }` is roots-only, lazy.
- Layers take `view`/`move` state (`mut`: `layer_captures_borrow`), may declare `fails`, bind `let` steps, and register `defer`/`errdefer` calls (one direct non-generic call, no nested args; `errdefer` cannot fail); ops narrow/omit the op's `fails`.

## Callbacks and traits

- Closure types (`T -> R`, `|T| -> R`) have no `needs` clause. Inline callback literals inherit the
  caller's ambient `needs` and run under the caller's `provide` stack (missing wiring is
  `service_wiring`). Two exclusions apply: non-`@inline` synchronous callbacks refuse
  `std.mem.Arena` (`service_wiring`), and parallel callbacks (`par_map`, `par_for`) forward only
  `shareable` services. A named `fn` with `needs` can also be passed to an inline `T -> R` parameter
  when the caller holds or provides its services.
- Closure types forward failures only via `fails E`; literals cannot name their own `fails` set.
  Unforwarded failures are `unhandled_failure` or `undeclared_failure`.
- Stored `fn(...)` values carry no ambient services or failures. Passing or storing a named `fn`
  with `needs` or `fails` as `fn(...)` is `second_class_closure`; calling an ambient service inside
  a stored `fn(...)` body is `service_wiring`.
- Traits and `impl` blocks are strictly pure: `needs` on an `impl` header is `syntax_error`, `needs`
  on a trait or `impl` method is `old_syntax`, and trait or service ops cannot take a `fails E`
  callback (`type_mismatch` on `impl`). Trait methods may declare concrete `fails { E }`, and each
  `impl` must match that exact row. For capability-bearing operations, use a `service` and put
  `needs` on each `layer` (not on a service op: `not_built_yet` on a signature, `unsupported_type`
  on a default method body).

```blood
fn run_with<T>(f: || -> T fails E) -> T fails E { f()? }

test "callback inherits needs" {
    provide { std.sys.Clock.Fixed } {
        let now = run_with() { std.sys.Clock.now() }
        assert now == 0
    }
}
```

## Failures, `?`, `??`, try/catch

```blood
@derive(Copy, Show) struct TooBig { n: u64 }

fn checked(n: u64) -> u64 fails { TooBig } {
    if n > 100 { fail TooBig { n } } else { n }
}

fn use(x: u64) -> u64 {
    let a = try { checked(x)? } catch { TooBig { .. } => 100 }
    a + (checked(x) ?? 100)
}

pub fn main() -> u8 needs { std.sys.Stdio } {
    try { let _ = checked(200)?; 0 } catch { e => { std.sys.Stdio.eprintln("app: $e"); 1 } }
}
```

- `fail .NotFound`, `fail .Bad { code: 42 }`, `fail .Bad(42)` infer the type from the unique `fails` variant.
- `?` propagates: on `Result<T, E>`, returns `.Err(e)` in a `Result`-returning fn (same `E`), else
  raises `e` (`fails { E }`, `try`, or test; `E` an error type, not `str`). On `Option`, returns
  `.None` (only in an `Option`-returning fn). `??` defaults a failure/`.None` (right-assoc).
  `try f()` or `try { .. }` without `catch` turns one error type into `Result<T, E>`, or (with expected `Option<T>`, e.g. `let x: Option<T> = try f()` or `-> Option<T>`) maps 1+ concrete errors to `.None` (infallible and forwarded `fails E` are rejected).
- `try { .. } catch { .. }`: name an enum error's variant; `|` joins patterns across error types;
  cover all or end `_ => ?` / `_ => v`. Postfix `expr catch { .. }` (same line) wraps the whole
  operand like `try`, so `f(g()?) catch { .. }` also catches `g()?` in arguments; bind args first
  to catch only `f`. `SilentCatch`/`EmptyCatchSwallow` warn on dropping catch-alls or `()`/`""`
  arms.
- `catch` guards must be pure read-only: no assignment, mutation, move, `defer`, `fail`, or `needs` calls (`invalid_pattern_guard`).
- `main` returns `()` or its `u8` exit status. Uncaught failures print `blood failure:` and exit 1; catch them to say more.
- A trailing `e => ..` catches remaining errors: one type prints with `"$e"` (`Show`); for several,
  `e` can only be re-raised (`fail e`), so match each: `std.sys.IoError { path, kind } => ..`.

## defer and errdefer

```blood
fn write_line(path: str, line: str) -> () needs { std.sys.Fs } fails { std.sys.IoError } {
    let fd: std.os.Fd = std.sys.Fs.open(path, std.sys.OpenHow.Truncate)?
    defer std.sys.Fs.close_quiet(move fd)
    std.sys.Fs.write_all(fd, line)?
}
```

- `defer action` runs reverse on fallthrough, `return`, `?`, `fail`, `break`, `continue`; traps skip defers. `errdefer action`/`errdefer { .. }` runs only on failure and cannot fail.
- `defer close(move fd)?` propagates on normal exit; an existing failure wins during unwinding. Handle cleanup errors locally before returning a linear value, or the transfer is cancelled (`linear_not_consumed`).
- Jumping out of an action (including `?` early return) is `jump_out_of_defer`.

## Diagnostic codes

| Code | Raised when / fix |
|---|---|
| `unhandled_failure` | `try`/fn misses a failure: catch or add to `fails` |
| `unreachable_catch_arm` | arm that can't match: delete it, or check the error's type |
| `service_wiring` | `provide` capability fn cannot hold, or no provider: add `needs` or provide at root |
| `missing_provider` | layer needs unprovided service: add to same `provide` or `needs` one level up |

See also: `blood guide language`, `blood guide ownership`, `blood guide traps`.
