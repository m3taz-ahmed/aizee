# Packages and First-Party Libraries

One `package.blood` per package; `workspace.blood` groups members. `blood show`/`map` cover `std`, workspace members and added packages. Before writing any reusable helper, run `blood pkg search [QUERY...]` (offline) and preview with `blood pkg add NAME --dry-run` (`pkg info NAME` also reads the 1P catalog and installed sigs).

## Manifest (`package.blood`)

```blood
Package {
    name: "app"
    entry: "app.main" // `blood run` starts this
    deps: [
        Dep { name: "regex", source: .Blood }
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    ]
    test_deps: [Dep { name: "verify", source: .Blood }]
    grants: [
        Grant { via: ["http", "schedule"], source: .Blood, caps: [.Clock] }
        Grant { via: ["http", "tls"], source: .Blood, caps: [.Fs] }
        Grant { via: ["http", "tls.io"], source: .Blood, caps: [.Fs, .Net] }
    ]
}
```

Only `name` is required: <=128 ASCII letters, digits, `_`, `-`, `.`; each segment starts with a letter or `_` (not `_` or a Windows device name; fetched: `[a-z][a-z0-9_]*`).

- **Programs & scripts:** each `pub fn main()` is a program (`blood run app.tools.main`); `entry` is default (other `main`s can't `provide { std.Unsafe }`). `blood run script.blood -- args` runs an isolated `std`-only script (`std` needs `std-store`, no `pkg/` deps; inside a package without `src:`, give it a `namespace`, `unloaded`, or its own `package.blood`). A member in `deps` can't `provide { std.sys.Host }` in `main` or carry `needs` in a binary-entry `main` unless at `.` or its `name` equals or is the longest dot-segment prefix of root `package.blood`'s `entry` (no `-` to `_` folding); its `entry` is only a default.
- **Sources:** `.Blood` fetches at your compiler's `vX.Y.Z` tag. `.Path { path: "../shared" }` names a workspace folder relative to this package; without `source`, find the member by name. `.Git { url, tag | branch | rev, path? }` names a repository (`path` picks a subfolder). `package.lock` pins contents.
- **Capabilities:** `caps` limits host access to `.Fs .Net .Process .Env .Stdio .Tty .Clock .Random .Db .Scheduler`, or `[]` for none (omitted: all locally, none when fetched). `std.perf.now_ns()` needs no `.Clock`, and `dbg` needs no `.Stdio`. `caps` bounds what the package may `provide`, what its `main`s may need, and what you grant to deps. Tests also get `test_caps`. For a workspace dep, your `caps` and its `Dep.caps` must both cover what it declares and passes on (`test_caps` count in `test_deps`).
- **Set `caps` on every workspace member to limit it** (omitted allows all even if `Dep.caps` is `[]`). `caps` does not block caller-passed `needs { std.sys.Env }`.
- **Fetched packages:** `blood check` refuses ungranted access. Direct deps get at most `Dep { caps }`, narrowed by their own `caps`. Transitive deps need a `Grant` with `via` (from a direct dep) and `source` (`.Blood` or `.Git { url, path? }`). `blood pkg add` prints missing flags and `Grant`s without editing: add `Grant`s, then re-run (or add `Dep` + `Grant`s, then `blood pkg lock`). Direct deps can't have a `Grant`.
- **`grants`** go in `workspace.blood`, or standalone `package.blood`. Keep one `Grant` per target (last name in `via`), merge `caps`, `allow_ffi` and `allow_callbacks`, and root `via` in `deps` outside tests; `via` only covers missing `caps` on its final parent and `allow_ffi` along that chain. Fetched `grants` are ignored and their `test_deps` aren't fetched.
- **C code** needs `ffi`, `allow_ffi` or `allow_callbacks`: see `blood guide ffi`.
- **Windows:** PE `VERSIONINFO` uses `name` and SemVer `version` (parts `<= 65535`). Optional `windows: Windows { icon, product, description, company, copyright }` needs no `ffi` or `rc.exe`: strings (non-empty, `<= 512` UTF-16 units) map to `ProductName`, `FileDescription`, `CompanyName`, `LegalCopyright`; `icon` is a package-relative `.ico` (`<= 64` images, 4 MiB, group 1).
- **Other fields:** `trust`, `version`, `src`, `unloaded`, and `toolchain` (standalone). A name can't be in both `deps` and `test_deps`.

## Workspace and tests

```blood
Workspace { members: ["app", "pkg/*"] }
```

`members` is required (`pkg/*` is one level, `pkg/**` all). Optional: `grants`, `toolchain` (below). Commands cover every member unless you name what to check or test. Start: `blood new [PATH]` (`--lib`, `--workspace`), then `blood test` / `blood build app.main -o ./demo`.

Put tests in a sibling `foo_tests.blood` (`*_spec.blood`, `tests.blood` and inline `test` also work). Canonical test files automatically get their own `.Test` batch (skipped by builds); use `unloaded` to exclude files.

## `blood pkg`

```sh
blood pkg search [QUERY...] # offline catalog (omit for all)
blood pkg add csv # first-party (--dry-run previews)
blood pkg add github:owner/repo@v1.0.0 # tag or 40/64-hex SHA
blood pkg add ../local-lib # workspace member
blood pkg remove NAME [--test] [--dry-run] # prunes grants
blood pkg update [NAME] [--dry-run] [--offline]
blood pkg lock [--offline]
blood pkg fetch [--dry-run] [--offline] # --dry-run: package.lock deps only, not Ffi.archives
blood pkg why NAME
blood pkg info NAME # locked, workspace, or 1P catalog + sigs
```

`add` also takes `--name`, `--test`, `--path`, `--hash`, `--caps`, `--allow-ffi`, `--allow-callback IDENT`, `--dry-run` and `--offline`; a Git URL takes one of `--tag`, `--branch` or `--rev`.

`.Blood` pins the release tag (`csv@ref`, `--tag`/`--branch`/`--rev` refused). Between releases, pin direct deps to a full lowercase SHA via `.Git { url: "https://github.com/anomalyco/blood.git", rev: "SHA", path: "pkg/http" }` (keeping `caps`/`grants`), then `blood pkg lock`; siblings follow.

**Publishing:** no central registry. Run `blood new mylib --lib`, push to Git and tag (`git tag v0.1.0 && git push --tags`). Others add `github:owner/mylib@v0.1.0` (`--path` for a subfolder). Put programs like examples in their own workspace member. A `main` in the library package needs its access granted wherever fetched, and one providing a host layer like `std.tasks.Tasks.Live` is refused there.

## Compiler version

`toolchain: "X.Y.Z"` pins the compiler (no `v`; if too old, the error names the oldest allowed). Put it in `workspace.blood`, or standalone `package.blood`. `blood` searches upward, switches before loading, and prompts before downloading.

```sh
blood toolchain use X.Y.Z      # write the pin
blood toolchain install X.Y.Z  # download a version
blood toolchain default X.Y.Z  # point ~/.blood/bin/blood at an installed version
blood toolchain list           # * marks the version you're running
```

`BLOOD_TOOLCHAIN=X.Y.Z` overrides the pin; `BLOOD_TOOLCHAIN=local` ignores it. `BLOOD_TOOLCHAIN_AUTO=1` skips asking, even with no terminal. Otherwise it fails without a terminal, in CI, or under agents; `=0`, `BLOOD_OFFLINE=1`, `--offline` and `--frozen` always refuse. Downloads and `default` don't work on Windows yet: [install each version yourself](../releasing.md#use-a-release-in-another-repository).

Blood's own packages lock to `refs/tags/vX.Y.Z`, so run `blood pkg update` after changing `X.Y.Z`.

## Environment variables

- `BLOOD_TOOLCHAIN_REPO=owner/repo`: GitHub repo for compilers and Blood's own packages (default `anomalyco/blood`). If unset, compiler downloads try `BLOOD_RELEASE_REPO`.
- `BLOOD_PKG_OFFICIAL_REPO`: overrides the official repo URL, keeping the `.Blood` release tag. Use `https://` or a clone's full path.
- `BLOOD_PKG_CACHE`: package cache (outside checkout); default `~/.cache/blood/v1/pkgs` (`%LOCALAPPDATA%\blood\cache\v1\pkgs` on Windows).
- `BLOOD_PKG_ALLOW_LOCAL=1`: for testing, lets fetched packages depend on local `file://` repos. Your own `deps` never need it.
- `BLOOD_STD_STORE`: precompiled `std` (default: `std-store` beside `blood`). `0`, lowercase `off`/`none`, or blank disables it until unset or set to a path: with local `std/package.blood`, matching POSIX `build`/`run` stages `std/` instead; elsewhere (and for single-file `blood run`), there is no `std` fallback. Paths are ignored on version switch; off values stay set.

Keep these set for `check`/`test`/`build` too. Private GitHub repos: `gh auth login` and `gh auth setup-git`.

See also: `blood guide std`, `blood guide language`, `blood guide ui`, `blood guide tui`. Browse Blood's own packages offline with `blood pkg search`, or read [`pkg/README.md`](../../pkg/README.md).

> **Crypto and TLS:** No default backend. Provide `crypto.awslc` and `tls.awslc` (`allow_ffi: true`, backed by AWS-LC + Argon2) for real apps, `tls.Disabled` for no TLS, or our in-progress pure-Blood `*.Unaudited` for tests (unaudited, along with `std.crypto`, BLAKE3, `bls`, `kzg`, `merkle`, `secp256k1`).
