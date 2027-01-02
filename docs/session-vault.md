# Browser session vault

Encrypted, blind-access storage for browser session material (cookies and
authorization headers) used in **authorized security testing** — testing your
own applications or systems you are explicitly permitted to test.

**Everything is off by default.** The vault refuses every operation until the
operator enables it in Dashboard → Settings → Security Testing, behind an
authorization notice. There is no environment variable, no CLI flag, and no
config-file trick that enables it silently — enabling is an explicit operator
act in the dashboard UI.

## Blind access — the model never sees credentials

The vault's read API returns **metadata only**: labels, hostnames, cookie and
header *names*, counts, timestamps. Values exist in exactly one place — the
encrypted vault file — and there is intentionally **no API that returns a
value** to a caller. The CLI, the dashboard, and any future replay tooling
operate on names and counts. Output of every command is safe to paste into a
transcript.

This mirrors the ARTEX AuthMatrix design principle: the agent plans and
observes, but secret material never enters the model context, where it could
leak into transcripts, telemetry, or a prompt-injection payload.

## Storage model — divergence from ARTEX, documented

ARTEX keeps session material **RAM-only**: nothing touches disk, everything
dies with the process. aiZee's vault instead persists **encrypted at rest**
in `state/session_vault.enc` because aiZee is a long-running control plane
whose operator expects sessions to survive restarts — re-importing browser
cookies after every reboot is friction that would push operators toward
less safe workarounds (plaintext exports on disk). The trade-offs:

| Property | ARTEX (RAM-only) | aiZee vault (encrypted at rest) |
| --- | --- | --- |
| Survives restart | No | Yes — the point |
| At-rest exposure | None | Ciphertext only; key in `state/.encryption_key` (owner-only permissions) |
| Forensic footprint | Process memory | Encrypted file, owner-only ACL, atomic writes |
| Loss of key | N/A | Vault contents unrecoverable — delete and re-import |

Encryption uses the shared aiZee key hierarchy (`runtime/crypto.py`):
Fernet when the `cryptography` package is available, with the documented
HMAC+XOR fallback otherwise. Writes are atomic (temp file + `os.replace`)
and best-effort owner-only permissions are applied after every write. The
writer **fails closed** — if encryption did not engage, nothing is written.

## Commands

```
aizee vault status [--json]     # enablement state + counts
aizee vault list [--json]       # metadata — never values
aizee vault put <label> --host <h> [--file doc.json]   # stdin when no file
aizee vault import <label> [--file export.json] [--note "..."]
aizee vault delete <label> [--host <h>]
```

Secrets enter the vault **from files or stdin only — never from command-line
arguments**: argv is visible in process listings and shell history.

`put` accepts a JSON object:

```json
{
  "cookies": {"sessionid": "...", "csrf": "..."},
  "headers": {"Authorization": "Bearer ..."},
  "note": "free-text operator note"
}
```

`import` accepts a browser cookie-export array (the shape produced by common
cookie-export extensions):

```json
[{"name": "sessionid", "value": "...", "domain": ".example.com"}]
```

Cookies are keyed to their domain (a leading dot is stripped); a host-scoped
`put` or a domain-scoped `import` for the same label and host **replaces** the
previous material — that is how session rotation works.

## Authorization boundary

`security_testing.authorized_hosts` in settings declares the hosts the
operator asserts they are permitted to test. The vault itself is passive
encrypted storage and does not enforce the boundary — enforcement belongs to
replay tooling that acts on the stored material (see the reserved
`auth_matrix` capability). The boundary exists in the UI now so the
operator's authorization posture is declared before any replay capability
lands.

## Failure posture

- Disabled vault → every operation exits with a validation error naming the
  enablement path.
- Corrupt or truncated vault file → `SessionVaultError`, nothing is read or
  written over it. Delete `state/session_vault.enc` to start over.
- Unsupported vault schema version → explicit error, no silent downgrade.
