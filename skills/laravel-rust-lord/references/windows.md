# Windows notes for Laravel Rust

## PATH conflict

The new Laravel CLI and older Laravel installers both provide a `laravel` command.

Check:

```powershell
laravel --version
Get-Command laravel -All
```

Expected new binary:

```text
%USERPROFILE%\.laravel\bin\laravel.exe
```

If Herd or Composer wins, move `%USERPROFILE%\.laravel\bin` above them in the user `Path`, or use an explicit binary path in controlled labs.

## Installer supply chain

The documented install command executes a remote PowerShell script:

```powershell
powershell -ExecutionPolicy Bypass -c "irm https://laravel.com/install.ps1 | iex"
```

During the initial review, release assets included `.sha256` files and `sha256.sum`, but the PowerShell installer did not itself enforce checksum verification. For controlled environments:

1. Download the release asset from the official `laravel/cli-releases` release page.
2. Download its `.sha256` asset.
3. Compare with `Get-FileHash <file> -Algorithm SHA256`.
4. Record the verified version/hash in the adoption notes.

A checksum verifies integrity against the published value; it is not a complete authenticity proof if the release channel itself is compromised.

## Versions observed in the aiZee environment

- `rustc 1.99.1`
- `cargo 1.99.1`
- Node `v24.22.0`
- npm `11.19.1`
- existing first `laravel` on PATH: Herd/Composer `Laravel Installer 5.33.0`

This environment is a live example of the PATH conflict.

## `laravel dev` early-adopter issue

An early Windows issue reports `Access is denied` when the server and queue worker build/use the same executable or target artifacts. Test `laravel dev` immediately after scaffolding. If hit:

- use separate target dirs for simultaneous processes,
- run server/queue separately,
- check the upstream issue before inventing a workaround.

## Shared build cache

The skeleton may redirect Cargo build output to a shared cache. This improves repeated builds but means a bare `cargo clean` can remove artifacts for multiple Laravel Rust apps. Prefer targeted package cleaning or accept a full rebuild consciously.

## npm on Windows

`npm`/`npx` may be `.CMD` shims. Programmatic subprocesses should resolve the full executable path or use a shell deliberately; never assume POSIX executable semantics.

## Lab Evidence (laravel-rust 0.1.5, Windows MSVC)

Measured from the aiZee throwaway spike; treat these as environment observations, not benchmarks:

- Fresh scaffold plus cold dependency build took roughly four minutes in the lab. The generated `.cargo/config.toml` redirected dependency/intermediate artifacts into a shared Cargo build cache: about 1.73 GB there, while the project-local `target/` held about 134 MB of final artifacts. `node_modules/` was about 305 MB. Debug output included a roughly 56 MB `.exe` and 68 MB `.pdb`.
- Adding `rust-toolchain.toml` with `channel = "1.99"` caused rustup to auto-install a separate `1.99-x86_64-pc-windows-msvc` toolchain even though the active stable toolchain was also Rust 1.99.1. Pinning is reproducible, but expect a one-time duplicate toolchain download on Windows machines that otherwise track `stable`.
- In 0.1.5 + sqlx-sqlite 0.9.1 on Windows, Laravel's SQLite test-database isolation failed before boot with `BUG: generated un-parseable URL: InvalidPort`. Both file-backed test copies and `sqlite::memory:` hit the URL-generation problem. Do not treat SQLite feature tests as reliable on Windows for this version; use PostgreSQL for verification and keep SQLite as a compatibility experiment.
- API routes are stateless. `Authenticated<T>` on an API route returns a server error unless the route uses a request guard such as `Authenticate::via::<ApiTokens>()` or is moved to the session-backed `web` group. `acting_as` bypasses request guards in tests, so include at least one `.token(...)` test when proving bearer-token authentication.
