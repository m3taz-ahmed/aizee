# Traps, Gotchas and Current Gaps

## CLI and refusals
- `blood --json check` prints a JSON report (`ok`, `diagnostics`, ...). Outside a `package.blood`/`workspace.blood` tree, `check`/`test`/`build` exit 2 (JSON: `no_project`).
- `--read-only-store needs an accepted head`: run `blood check` first.

| Refusal | Fix |
|---|---|
| `untyped_literal` | Annotate/suffix: `let x: u64 = 5`, `5u64`. |
| `unbound_name`, `dot_call` | Check spelling. Use `.Some(x)`/`.None` for values. |
| `syntax_error` | No `/* */`; use `//`/`///`. `region`/`recur`/`test` are keywords: use `r#region`. Parenthesize `{ .. }` values and closures in `if`/`while`/`for`/`match` headers. |
| `loop_arity_mismatch`, `infinite_loop_without_type` | `continue(..)` passes all state; `loop` needs `break`/`return`, or use `while true { .. }`. |
| `moved_read_param`, `region_escape_return` | Read params need `move`/clone; views cannot outlive `provide { std.mem.Arena }`. |
| `totality_violation` | `requires a < b` on `K: Ord`: `check` reads the trait's signature; `build`/`run`/`test` prove that the concrete method ends and has no effects. |
| `service_wiring` | Declare `fn f() needs { std.os.Libc }`. Use `provide` at the root or in a helper with the service. |

## Runtime traps
Native `blood test` prints `blood trap: <code>`, exits 1. Built programs exit 101 on traps (`--trap abort` traps at once), 1 on uncaught failures.
- Checked: `+ - *` and unary `-` (`integer_overflow`), shift counts (`shift_out_of_bounds`), division (`division_by_zero`). `@overflow(wrap)` wraps arithmetic and masks shift counts; `/ 0` and signed `MIN / -1` still trap.
- Int conversions wrap (`(-4i64).to_u64()` is `std.u64.MAX - 3`); clamp first (`std.num.max`/`clamp`). Float-to-int saturates; NaN gives 0.
- `utf8_boundary`: `s[a..b]` splits a UTF-8 char. `s.push_byte(b)` is ASCII-only (`requires_violation`). For external text, collect into `std.bytes.Bytes`, then `bytes.to_str()?`.
- `bounds_check` (`v[i]`, `std.buf.get`; `Vec.get` fails `NotFound`); `requires_violation`/`ensures_violation`; `assertion_failed`; `use_after_free`, `double_free`.
- `step_budget_exceeded`/`heap_budget_exceeded`/`buffer_copy_budget_exceeded` hit `max_steps`/`max_heap_allocs`/`max_buffer_copies`; put `@budget(max_heap_allocs: 0)` on a test wrapper, not a hot leaf.
- No guaranteed tail calls; use `loop` + `continue(...)`. Unseeded `Map`/`Set`/`std.OrderedMap`: use `std.SecureMap<K, V>` for untrusted keys.

## Clone and ownership traps
| Clones | Prefer |
|---|---|
| `Vec.append_cloned(mut v, more)` | `append_move(mut v, move more)` / `append_copy` |
| `Vec.slice(v, a, b)` | `v.view_of()[a..b]` / `v.slice_mut(a, b)` |
| `v.get(i)`, `find(p)`, `filter(k)` | `v.get_view(i)` / `v[i]`; `find_index(p)`; `retain(k)` |
| `Map.get`, `get_str`, `lookup*`; `std.OrderedMap.get`, `*_at` | `get_view(k)`, `get_view_str(key)`, `key_view_at(i)`, `value_view_at(i)` |
| `Map.keys/values/entries` | `keys_view()`, `values_view()`, `for_each`, `into_entries()` |

- `std.buf.get<T>` borrows/traps; `Vec.get`, `std.json.Value.get`/`at` clone: use `get_view`/`at_view`. `to_str()` is owned; drop `.clone()`.
- Slice without alloc: `let tail: view str = s[a..b]`. `match move` on implicitly recursive enums deep-clones tails (`O(N^2)` pop): use `Box<T>` (`.take()`) or a `Vec` index arena. Generic `.clone()` through `get_view` can hit `view_escapes`: use `Vec.get_cloned(i)`.
- `for x in vec` borrows; `for x in move v` owns/drains FIFO (queue: `std.VecDeque`). After `v[last]`, `v.truncate(last)`. No `move v[i]`: `std.Vec.replace(mut v, i, move x)` / `std.Vec.take(mut v, i)`.

## Not here yet
- No imports: only `@prelude` items are bare; use full paths for `std`, `bind`, `cli`, `abi`, `ws`.
- No `dyn`, associated types or generic trait methods. Use an `enum`, `<T: Trait>`, or a `service` with a `layer` per case (`blood guide effects`).
- No implicit sharing (`Box<T>` owns one value), arithmetic overloads or `as`: write `x.to_u8()`, `x.to_u64()`.
- No `Map.iter()` or `Vec.iter()`: use `for_each`, `Vec.map`/`filter`/`fold`.
- Second-class closures cannot name failures. Pass literals directly. Inline `Shared.with_mutex` callbacks may `fail`/`?` via `fails E`.
- No `String`/`Substring`: use `str` or `std.bytes.Bytes`.

See also: `blood guide effects`, `blood guide language`, `blood guide std`
