# FFI, C ABI and WebAssembly

`extern service`, `@export`/`@c_fn`, `std.os.Libc` need `ffi: Ffi { symbols: [...] }` (exact/trailing `*`; `Libc` or direct `CFn` alone: `Ffi {}`). List Obj-C selectors/classes, `"_Block_copy"` (`@objc_block`), and exact `"@indirect"` for `@indirect` ops (not matched by `*`). External FFI deps need `Dep { allow_ffi: true }` or root `Grant { via, source, allow_ffi: true }`; callbacks in `allow_callbacks`. With `allow_ffi`, `main`/tests `provide` a direct dep's service without `ffi`.

`Ffi.{common,macos,linux,windows}` `Link`s: `c_sources`, `include_dirs`, `c_flags`, `libs`, `lib_dirs`, `frameworks`, `ld_flags`. `Ffi.links` `Link` adds `exports: [str]` (root only; default-visibility `c_sources` symbols in `--emit cdylib`, not ELF static archives; missing fails link (hidden too on ELF/Mach-O); `-fvisibility=hidden` needs per-symbol default; `@export` rules minus host hooks; >=1 Blood `@export`; no header). Prebuilt: `Ffi.archives: [Archive { target, url, sha256 }]` (canonical target: short name or Linux musl triple; `https://` `.tar.gz`/`.zip`, no userinfo/query/frag/`\`/space/ctrl; lowercase 64-hex SHA-256; non-empty fails link if target missing). Fetched lazily (or `blood pkg fetch`: host only, needs `package.lock`; downloads blocked by `--offline`/`--frozen`/`BLOOD_OFFLINE=1`) into `v1/pkgs/native/<sha256>/` (`BLOOD_PKG_CACHE` replaces `v1/pkgs`), verified, no symlinks/`..`, wires `include/`, `lib/`. Native `ld_flags`: `-pthread`, `-L<dir>` (no space; in-pkg `vendor/lib`/system), `-Wl,-rpath,<dir>` (system only: `/usr/lib`, `/usr/local/lib`, `/opt/homebrew/lib`); `windows`: `-Wl,/SUBSYSTEM:WINDOWS`, `-Wl,/DELAYLOAD:<name>.dll` (bare ASCII, <=64 B; links `delayimp`). macOS: `-Wl,-rpath,@loader_path/lib` loads sibling `lib/`; Linux `$ORIGIN` refused.

## Imports: `extern service`

`extern service S { fn op(p: T) -> R = "c_symbol" }`. `shareable extern service` for workers (thread-safe C only).

- `x: [T]`/`mut x: [T]`: `(ptr, size_t)`. `@ptr` on either or `Option<[T]>`: flat `T *` (`.None`=`NULL`).
- Flat `@repr(C)` structs/tagged enums: `s: S` `const S *`, `mut s: S` `S *`, `move s: S` by value (`NSRange`); `@repr(transparent)` by value unless `mut`; returns by value (`@export` too).
- Scalar out-params: `mut x: T` passes non-null `T *` (no `std.Unsafe`) for ints, floats, `bool`, and non-generic, non-linear, non-overaligned fieldless `@repr(uN|iN)`/`@repr(C, uN|iN)` enums (`@export` too). Imports lend a stack copy (written back on success); `@export` checks `NULL`, disjointness, enum tags on entry. `Option<T>` refused for scalars/fieldless enums: `Option<MutPtr<T>>` for nullable, `MutPtr<T>` for raw/aliased/C-retained non-null `T *`. Target-width ints (`CSize`): `mut` on imports only, not `MutPtr` pointees.
- Buffers free after last use even if C holds ptr; pin: `defer keep(v)` (`fn keep<T>(_v: T) {}`).
- `std.ffi.CStr`: NUL-terminated `const char *`; `c"..."` static; `from_str`/`from_bytes` need `std.mem.Arena`, fail `std.Malformed` on NUL.
- `fails { std.os.Errno }`: `< 0` fails with errno.
- `std.ffi.{Ptr, MutPtr}`: `from_raw`/`read`/`write`/arith need `std.Unsafe` (local `ffi`); `raw`/`null`/`is_null` don't. `CSize.from_u64`/`to_u64`.
- Direct `std.ffi.CFn<fn(...) -> R>` calls: `fp(args...)`, `(vtbl.f)(args...)`, `arr[i](args...)` for a closed, non-failing C-ABI `fn` (`0` traps; wasm32 also traps if `> std.u32.MAX`). Gated by `std.Unsafe` alone (local `ffi` pkg, `std`, or compiler; never fetched deps), with no `"@indirect"` in `ffi.symbols`, matching `Ptr.read`/`MutPtr.write`/`CFn.from_raw`.
- `@indirect fn op(fp: u64, p: T) -> R`: no `= "sym"` or varargs; calls `fp` (`0` traps; wasm32 also traps if `fp > std.u32.MAX`). Still requires exact `"@indirect"` in `ffi.symbols` (not matched by `*`) alongside `std.Unsafe`. Provide beside or inside `std.Unsafe`: `provide { std.Unsafe, S } { ... }` (local `ffi`: root pkg's `main` matching manifest `entry` when set, test, or needs-free non-`signal_safe` export).
- Handles (C ptrs/`@objc`/`@objc_super`; `@objc_class` no `Option`): `@repr(transparent) struct H { priv raw: u64 }` (`priv` required; `pkg/objc`, 1-`priv`-variant `u64` enum). `NULL`/`nil` traps `assertion_failed`; use `Option<H>`.
- `@objc_block("once"|"repeatable") fn mk(f: A -> R) -> objc.ObjcBlock<fn(A) -> R>` (`OnceBlock` for `"once"`, no `fails`): closure param, `fn(...)` type arg. Linear 64-bit Darwin heap block; release: `objc.block_release`/`once_block_release` (`BlockSys`, `DarwinBlockRuntime`); `"once"` traps on reuse. Captures copyable (`"once"` also moves owned; no borrows/`mut`/`linear`/pinned/atomics/align>16); may run off-thread.

## Exports: `@export`, `@c_fn`

`@export("f") pub fn f(s: [u8], mut e: [u8]) -> i32`: non-generic, no `fails`, `needs` only non-`@indirect` `extern service`s. Needs-free (non-fetched pkg) can `provide { L }` (outer `std.Unsafe` if needed). Only same-pkg `main`/tests/needs-free exports can call it; share via plain `fn`.

- `[T]`/`mut [T]`: `(ptr, size_t)`; `(NULL, 0)` empty, `(NULL, n>0)` traps; `mut` disjoint. No slice returns: `Ptr<u8>` + `mut u32`, or pack `u64`.
- Signal handlers: `@c_fn` with `signal_safe: true`.
- `NULL` `CStr`/`Ptr`/`MutPtr`/struct traps on entry (wasm32 too); nullable: `Option<Ptr<T>>` (`MutPtr`, `CStr`). Entry traps on `bool`>1 (scalar, `mut bool`, structs/arrays/slices; wasm32 unpadded 1-leaf record: bare `i1`) or bad enum tags (padding ignored), incl. `mut bool`/`mut S`/`mut [S]`/`mut E` even if overwritten (zero-init, return `S`). Native `staticlib`/`cdylib` (not `signal_safe`) return 0 on trap under `--trap blame`/`brief`; check `blood_last_trap_code()` at once, same thread (0=ok). Release `--trap abort` traps immediately in the host (no stderr); trap-query hooks return `0`/`""`.
- No mutable globals: pass caller `mut s: S` (flat `@repr(C)`)/`mut [u8]`, or store `std.Storable` in `std.hot` behind opaque `u64` (no `std.Unsafe`): `try_box_new` (thread-pinned)/`try_box_new_shared` (`std.Portable`, cross-thread exclusive) -> `Result<u64, T>`; `try_with_box`/`try_with_box_mut`, or `try_box_take`/`try_box_put` for services (`try_box_claim` splits `Busy`/`Invalid`); free: `try_box_drop` (`try_box_into_inner` for `linear` `T`).

## `abi.C`, `bind.Pack`

ABI: `@repr(C)` structs/unions, `@repr(C, uN|iN)` payload enums. Union fields share offset 0; writing inaccessible `priv` fields/variants needs `std.Unsafe`.

```blood
@repr(C) @derive(abi.C, Copy)
pub struct Quad {
    rect: simd<f32, 4>
    color: u32
}
```

- `abi.C.c_decl(Option<Quad>.None)` -> C11; `abi.c_header("TYPES_H", [d1, d2])` joins.
- `@derive(abi.C)` on non-generic `fn`/`extern service` -> `C_for_<name>() -> str` (`@export` name).
- `@derive(bind.Pack)`: `v.pack(mut out)`, `bind.reader(b)?`, `bind.Pack.unpack(b, mut r)?`, `bind.finished(b, r)?`.

## Builds (`blood build`)

- `PKG --emit cdylib --emit-header out.h -o lib.so`: shared lib, hidden rt.
- `PKG --emit staticlib --target ios-arm64 -o lib.a`: Apple arm64/slice, Linux x86-64/arm64, Android (`android-arm64`). Bundles `lib_dirs` `.a`.
- `app.tick --dev --emit dylib --state-type app.State -o t.dylib`: hot-reload (`--export-rt` host).
- Apple: `ios`/`tvos`/`visionos`/`watchos` + `-arm64`/`-sim-arm64`, `maccatalyst-arm64`. SDKs: `BLOOD_IOS_SDK`, `BLOOD_XROS_SIMULATOR_SDK`, etc.
- `--emit-header` roots `@export`s; declares `blood_thread_enter`/`leave`, `blood_last_trap_code`/`msg`, `blood_cdylib_last_trap`. Native `--rt-prefix NAME` (unique, non-`blood`) renames, hides `staticlib` internals.

## WebAssembly

`blood build app.main --target wasm32-wasip1 -o app.wasm` (or `wasm32-unknown-unknown --emit cdylib`, adds `--export-memory`). 1 thread (`Tasks.width() == 1`, `Tasks.Live` inline). WASI: `std.sys.Stdio` only. SIMD128 on (`BLOOD_CPU=-mno-simd128` off). `ld_flags`: `--allow-undefined`, `--export-memory`, `-L<dir>` (`-pthread`/`-Wl,-rpath,<dir>` native-only); linker: `BLOOD_WASM_LD`.

- Imports: `extern service` + `ffi.symbols`; `common: Link { ld_flags: ["--allow-undefined"] }` (own pkg).
- Buffers: `[T]`/`mut [T]`, `Option<Ptr<T>>`/`MutPtr` + `CSize`. JS: `u32` `x >>> 0`, `u64` `BigInt`; refresh views on `memory.grow`.
- Scratch: `e.blood_alloc(n, 16) >>> 0` (0=fail; unzeroed on reuse), `e.blood_free(p, n)`; run `__wasm_call_ctors()` once if exported.
- Host `bool`: `0/1`; `>1` traps `assertion_failed` (scalar/mem low byte; wider int full width; unpadded 1-leaf `bool` record is bare `i1`); narrow ints/tags masked.
- Traps: after a trap, framed exports, `main`, `blood_alloc`/`blood_free` reject re-entry. Discard instance on escaping trap/exception (no Wasm EH: outer host-import throw stays unlatched).

See also: `blood guide std`, `blood map --sig 'abi.*'`.
