# Upgrading Blood

Pre-alpha; no back-compat before 1.0. Order: compiler, notes, lock, rewrites, checks.

## 1. Compiler and pin

```sh
blood update --check # 0 current/no rollout, 1 avail, 2 err
blood update # install + set default (POSIX)
blood toolchain use X.Y.Z # pin (pass --from in step 4)
```

- `blood update`: `--check`, `--offline`, `--json` (`--offline`/`BLOOD_OFFLINE=1` exits 2). `--check` exits 0 if newer/paused/outside rollout. POSIX updates `~/.blood/toolchains/` only, prints `UPGRADE.md` if present, keeps `toolchain:`; Windows prints `install.ps1` steps.
- `blood toolchain`: `install|default|use <X.Y.Z>` (no `v`), `list`. Windows lacks `install`/auto-download/`default`. Env: `blood guide packages`.

## 2. Notes, API diff, skill

Release archives/assets ship:

| Platform | Default root | Migrations | Skill |
|---|---|---|---|
| POSIX | `~/.blood/toolchains/v<X.Y.Z>/` | `share/migrations/` | `share/skill/` |
| Windows | `%LOCALAPPDATA%\Programs\Blood\` | `share/blood/migrations/` | `share/blood/skill/` |

Holds `UPGRADE.md`, `api-diff.txt`, `to-*.blood`; read notes first, refresh skill copies. POSIX refuses group/world-writable (`0775`) extracts: `chmod -R go-w <dir>`.

## 3. Packages

```sh
blood pkg update [NAME] # package.lock only
blood pkg fetch # fetch/verify package.lock
```

- `source: .Blood` locks to `refs/tags/v<X.Y.Z>` (no `@ref`/`--tag`/`--branch`/`--rev`). Run `pkg update` (`--dry-run`, `--offline`; no `--frozen`) before `rewrite --to` (stale locks fail preview); older pins: prefix `BLOOD_TOOLCHAIN=local` (or `X.Y.Z`). With `batches:`, run `rewrite --pass drop-batches --apply` before `toolchain use`/`pkg update`.
- `pkg fetch` (`--offline`) keeps `package.lock`; `--frozen` checks cache offline.

## 4. `blood rewrite`

```sh
blood rewrite --list # list passes (--json ok)
blood rewrite --to X.Y.Z [--from A.B.C] [--apply] # cumulative (from, to]
blood rewrite --pass NAME [--apply] [--in DIR]... # preview
blood rewrite RULES.blood [--from A.B.C] [--apply] # Migration file
```

- `--to`/`--pass`/`RULES.blood`: POSIX live fs (Windows exits 2); repeatable rel `--in DIR`; `--json` ok. `--list` runs alone.
- `--to` composes bundled `to-*.blood` in `(from, to]`, stops at `bridge`, bumps root `toolchain:` unless `--in`. Reads only `toolchain:`; pass `--from` if unpinned/pre-bumped (or `RULES.blood` with `from_before`). Trusted pins `<0.0.30`: `BLOOD_TOOLCHAIN=local`.
- Syntax-only runs commit per file; planned (`leading-dot`, manifest passes) and `--to` commit as one batch.
- `--apply` needs a clean Git tree (incl. `package.lock`, untracked; else `--allow-dirty`; 1 untracked `RULES.blood` ok).

Idempotent passes:

| Pass | Rewrites |
|---|---|
| `namespace-semicolon` | Strips trailing `;` on `namespace` |
| `explicit-visibility` | Adds `pub` to bare top-level items (not `test`/`impl`) and struct fields |
| `bare-match-variant` | Drops empty `{}`/`{ .. }` on `.V` in `match`, `is`, `let ... else` |
| `leading-dot` | `E.V` to `.V` where type-check stays clean (batch) |
| `callable-type` | Pipe closure types to `A -> R`; drops extra 1-param parens |
| `attribute-syntax` | `=`-keyed attr args to `:`; drops empty `@attr()` parens |
| `drop-batches` | Drops default-equivalent `batches:` + `.Leaf`-only on canonical test files (to `.Test`, notes `blood build`); else refuses (batch) |
| `ffi-links` | `Ffi` OS keys to `links` (batch) |

`strip-priv`: disabled (reserved, idempotent; not in `--list`, exits 2).

`Migration` (`schema_version: 1`; opt `to`, `bridge`, `from_before`, `old_sig`; `origin`: `.Std`/`.Blood`/`.Workspace`/`.Git`, req in `to-*`):

```text
Migration { rules: [
  .Rename { from: "cache.Old", to: "cache.New", origin: .Blood }
  .Replace { pattern: r#"cache.old($x)"#, to: r#"cache.new($x)"#, origin: .Blood }
  .Note { symbol: "cache.gone", message: "use cache.New", origin: .Blood }
  .Pass { name: "namespace-semicolon" }
] }
```

- Order: manifest `.Pass`, `.Rename`/`.Note`, `.Replace` (exact `pub`; `old_sig`: reshaped `fn`, absent `fn`/`const`/`.Note` type), `leading-dot`, syntax `.Pass`. `--to` overlays removed externals, isolates `.Replace`, holds pin if deferred, skipped, colliding, or unbound (`std`, present pkg, bare).
- `.Rename` re-stages (blocked: exit 1); skips `x.method()` (blocks unpaired local moves; notes external/merge; paired ok).

## 5. `blood lint --fix` and verify

```sh
blood lint --fix --dry-run # preview (needs --fix)
blood lint --fix # writes after overlay re-check
```

- Writes directly (no clean-tree check); aborts on overlay error. `--frozen` needs `--dry-run`.
- Autofixable (4): `redundant_self_copy`, `needless_clone` (not read-borrow advice), `dead_provide_arena`, `needless_get_cloned` (not `unmarked_copy`).
- Finish: `blood test`, `blood check`, `blood lint`; `blood build` for binaries.
