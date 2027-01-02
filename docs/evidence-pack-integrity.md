# Evidence pack integrity: signatures, verdicts, and the offline verifier

Evidence packs (`aizee evidence build`) are hash-manifested, untrusted-data
trees. Three hardening layers govern their integrity story.

## Detached manifest signatures

Unless `--no-sign` is passed, every build signs `manifest.json` with the
machine's audit-signing identity (Ed25519) into `manifest.sig.json`:

```json
{
  "schema": "aizee.evidence-signature.v1",
  "scheme": "ed25519",
  "signature": "<hex>",
  "public_key": "<hex>",
  "payload_sha256": "<sha256 of exact manifest bytes>",
  "signed_ts": "<replay-protection timestamp>"
}
```

The embedded public key is a fingerprint convenience, **not** an authenticity
anchor: an adversary rewriting a pack can re-sign it. Provenance comes only
from a key obtained through a trusted channel.

## Tri-state verification verdicts

`aizee evidence verify` no longer collapses integrity into pass/fail:

| verdict | meaning | exit |
| --- | --- | --- |
| `verified` | no evidence of tampering | 0 |
| `tampered` | positive evidence — missing/changed/extra files, or a cryptographically invalid signature | 1 |
| `inconclusive` | integrity can be neither established nor refuted — foreign-key signature without `--pubkey`, malformed signature file, or unsigned pack under `--require-signed` | 2 |

Inconclusive is not clean. A foreign-key signature verifies with
`--pubkey <hex>` once the signer's public key arrives through a trusted
channel. Unsigned legacy packs still verify hash-wise by default;
`--require-signed` upgrades the posture when provenance matters.

## Offline verifier

Every pack embeds `verify_pack.py` — a byte-identical, stdlib-only verifier
that runs anywhere Python 3 does, with no aiZee installation:

```sh
python3 verify_pack.py /path/to/pack [--pubkey HEX] [--require-signed]
```

Same exit codes as the governed CLI. When the `cryptography` package is
unavailable, signature evaluation degrades to inconclusive rather than
pretending a verdict. A signature checked against the embedded key proves
self-consistency only — the output says so, every time.

The embedded verifier travels with the evidence and can be replaced along
with it. The governed anchor remains `aizee evidence verify` from a trusted
installation; the offline verifier exists for air-gapped review machines, CI
runners, and handoffs where that installation is unavailable.

## Inconclusive proof tries

`aizee proof try` accepts `--inconclusive "<reason>"` for runs that cannot
produce a verdict — the environment flaked, a dependency was down, the
harness itself broke. An inconclusive try:

- never counts as passing proof, wired evidence, or bug reproduction;
- is never misread as failure evidence — the finish gate and the receipt
  say `inconclusive (<reason>)`, not "still fails";
- blocks `proof finish` honestly: no verdict, no proof. Re-run with
  `proof again` when the environment can decide — re-runs record fresh,
  conclusive tries.
