# Bytes, Slices and Text

Take `[u8]`, build in `std.bytes.Bytes`, return `Vec<u8>` (`b.into_vec()`: no copy). `str` is UTF-8, `mut [u8]` writable. Helpers below are `std.bytes.*`.

## Views and slices
- `b"..."` is fixed `[u8; N]`, filling `Vec<u8>`/`[u8; N]`. Arrays, `str`, `Vec<T>`, `Bytes` auto-borrow to `[u8]` params (no `.view_of()`); `mut [T; N]` -> `mut [T]`.
- `d[a..b]`, `xs[..2]`, `xs[1..]`. `Bytes`: `Bytes.view_range(from, to)`, `b.slice_mut(from, to)` (`0, b.len()` = all). `[u8]` has `std.bytes` dot-calls, e.g. `d.find_byte(0, d.len(), '\n')`.

## Ownership and copies
One owner. 64-bit `buf<T>`: 24B `{ptr,len,cap}`; `str` 24B, up to 23B inline. Read params borrow; `.clone()` copies heap (inline/static is free); slices cannot outlive the lender. A value is freed after its last use, not at the end of its block, and an address that C holds isn't a use: `defer keep(v)`, with `priv fn keep<T>(_v: T) {}`, keeps `v` until the block ends.
- `d[a..b]`, `view_of()`: borrow. To write, `Vec`/`buf` have `view_of_mut()`, `Bytes` has `slice_mut(from, to)`.
- `Bytes.from_vec(move v)` / `b.into_vec()`: transfer, zero copy.
- `b.to_str()` / `to_str_range(a, b)`: validate UTF-8, owned `str`; fails `Malformed { at }`. `Bytes.into_str(move b)`: validates, transfers storage, no copy.
- `to_str(d)` / `std.text.from_utf8_slice(d)`: validate `fails { std.Malformed }`, copy. `std.text.from_utf8_lossy(d)`: owned `str`, invalid -> U+FFFD. `of_str(s)`: `str` -> bytes.

## Bytes and UTF-8
`Bytes.with_capacity(n)` has `len == 0`; `Bytes.zeroed(n)` zeroes `0..n`. `b.resize(new_len, fill)` fills new bytes; `clear()`. Append `push_byte`, `push_bytes(d[a..b])`, `push_str`, `push_u64`; read `view_of()`.
- `validate_utf8(d) fails { std.Malformed }`: no alloc, SIMD. `Fs.read_text` fails `Malformed` on non-UTF-8; use `from_utf8_lossy` or `[u8]`.

## Scan and compare
`[from, to)` needs `from <= to <= d.len()`: `find_byte(d, from, to, b)` and `find(d, from, to, needle)` return absolute `u64` or `to`.
- Lines: `let at: u64 = 0`; `while at < src.len()`; `let start = at`; `let end = next_line(src, mut at)`; read `src[start..end]` (strips LF and one CR, keeps empty lines; no alloc/needs/fails).
- `cmp(a, b) -> std.Ordering`, `common_prefix_len(a, b) -> u64`; `str` auto-borrows.

## Raw I/O
`std.os.filter(report)` needs `std.os.Libc`, fails `std.os.Errno`, and passes `fn report(d: [u8], mut out: Bytes)`. `Fs.read_into(path, mut data)?` appends a file (`data.clear()` to replace); `Stdio.write_out(out)?` / `write_err_bytes(out)?` write raw, no newline; those fail `std.sys.IoError`. `Stdio.read_all_bytes(cap: u64) -> Bytes` caps at `cap`, probing one byte over (`IoKind.Invalid` on excess).

## Reader, bind.Pack
`std.bytes.Reader.new(src)` borrows `[u8]` (zero alloc, `Copy`): `u8()`, `u{16,32,64}_{le,be}()`, `take(n) -> Option<[u8]>`, `skip(n) -> Option<()>`, `pos()`, `remaining()`. `take`/`skip` guard overflow, allow `0` at EOF, leave cursor on `.None`; copy bookmarks.
`Vec.new<u8>()`/`Vec.with_capacity<u8>(cap)`: `push`, `push_u{16,32,64}_{le,be}`, `push_bytes`,
`push_hex(x, width, std.enc.Case)`, `view_of() -> [u8]`.
- `bind.Pack`: canonical ULEB128 (`u{16,32,64}`; `80 00` fails `std.Malformed`), ZigZag
  (`i8`-`i64`: `-1` = `0x01`, vs SLEB128 `0x7F`).
- `bind.varint_len(x)`, `bind.put_u64_varint(mut dst, at, x) -> u64`.
- `bind.read_uleb128(bytes, at) -> bind.VarintStatus`: accepts `80 00` (10B max).
- `pkg/binfmt`: `binfmt.read_{u,s}leb128` (`std.bytes.Reader`),
  `binfmt.push_{u,s}leb128` (`Vec<u8>`).

## Framing
`Vec<u8>`/`Bytes`: `push_u{16,32,64}_{le,be}(x)`, `put_u{16,32,64}_{le,be}(at, x)` (only within `0..len()`, else `bounds_check`). Frame: `let at = out.len()`, `out.push_u32_be(0)`, payload, `out.put_u32_be(at, length)`. `b.consume(count)` drops a prefix and moves the tail to 0 (all of it: O(1)); subtract `count` from offsets and `Span`s you saved.

See also: `blood guide std`, `blood guide effects`, `blood map --sig std/bytes.blood`
