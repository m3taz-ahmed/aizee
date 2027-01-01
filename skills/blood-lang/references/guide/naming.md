# Naming (The Blood Lexicon)

Reuse the standard library's words so each name tells callers what a call does.

With `["Ada", "Bo", "Cam", "Dee"]` and `i = 1`, `remove` keeps order:

```blood
let gone = names.remove(i)?
```

That leaves Ada, Cam, Dee. With the same four names:

```blood
let gone = names.swap_remove(i)?
```

Now you have Ada, Dee, Cam. Both return Bo. `remove` shifts later names up;
`swap_remove` fills the gap with the last. The longer name signals lost order.

## What goes in a name

Name it `parse_row`, not `parse_csv_row` (callers write `csv.parse_row`). The verb
says whether a call reads, copies, changes, or takes the receiver. Omit `_exn`,
`io_`, and `_async`; `fails` and `needs` show them.

Use snake_case for files, functions, and fields, UpperCamel for types and
variants, kebab-case for app folders and app package names, and `*_tests.blood`
for tests.

## Ownership and conversion

`as_*` reads the same data another way: a view, or an `Option` from a tagged value
(`json.as_i64()`). Target: `as_*` borrows only with no `to_*` twin (chain `.to_owned()` to copy);
copying `as_str` and `as_str_view` are retiring. `to_*` borrows and returns an owned value,
`into_*` consumes the receiver, and `from_*` constructs or validates. On `Vec<u8>`,
`buf.to_str()?` copies bytes; `buf.into_str()?` takes the buffer
and reuses storage.

`to_*`, `into_*`, and `from_*` may declare `fails`; never add `try_from_*` for
validation. A failed consuming conversion must dispose of ownership or return a
`Result` holding the input.

## Mutation, removal, and lifecycle

`xs.sort()` edits in place; to keep the original, run `let ranked = xs.clone()`,
then `ranked.sort()`. Exception today: `s.trim()` returns an owned copy.

`with_*` borrows a `Copy` receiver and consumes an owning one. `Vec.with_capacity` is a constructor. Getters are bare nouns like
`timeout()`.

`take()` empties a slot, `pop()` shortens, and `remove(k)` removes an element.
Builders end with `finish`.

Most `close` calls consume the handle (`grpc.Channel.close(move ch)`);
`std.sync.Channel.close(ch)` borrows so live sinks get `Closed` while the owner
drains buffered items.

## Lookup, failure, and predicates

`m.get(k)` fails `NotFound` and clones on hit; `m.get_view(k)` (borrows) and
`m.get_cloned(k)` (clones) return `Option`. `m.get(k) ?? fallback` defaults a miss. Reserve `try_*` for immediate non-blocking/non-growing calls (`try_with`, `try_send`, `Vec.try_push`). `contains(x)`, `has_body()`,
`is_open()`, and `is_empty()` ask questions; `len()` counts elements; `capacity()` (target) replaces `cap()` (e.g. `Vec`/`Bytes.cap()` remain).

## Nouns, companions, and services

`Error` is a typed recoverable failure, `Options` defaulted per-call choices,
`Config` long-lived settings, and `Context` request-scoped data (not hidden
services). Spell them out, not `Opts`, `Cfg`, or `Ctx`. Put ambient capabilities
in `needs`. When a package is one service, keep the exact noun (`tls.Tls`,
`gpu.Gpu`, `blas.Blas`), like `image.Image`, not `*.Provider`/`*.Backend`/`*Service`
(`service Fs`, not `FsService`); use a role noun only when more specific
(`http.Client`, `sql.Db`, `lua.Host`).

Use `Owner.Companion` for one type's helpers (`Record.Kind`, `Client.Request`).
Package errors stay bare (`sql.Error`, never `*Err`); shared-field errors use `kind: Error.Kind`.

Name layers `Service.Impl`: `std.sys.Net.Live` (production), `std.sys.Dns.Memory`
(in-memory), or behavior (`std.sys.Clock.Fixed`). Single-primary-service and
dedicated backend packages may use flat `Impl` (`tls.Unaudited`, `blas.cblas.Live`).

## Modifiers and order

Put representation before encoding. `std.bytes.load_u32_le` is `load` (verb),
`u32` (representation), and `_le` (little-endian encoding). `into_*` consumes
the receiver and reuses storage; `_into` writes into a destination you pass.

To check public names on non-test paths, set `{"lexicon": true}` in `blood-lint.json` (`blood lint --help`).

See: `blood guide style`, `blood guide language`, `blood guide ownership`,
`blood map --sig std.Map.get_view`
