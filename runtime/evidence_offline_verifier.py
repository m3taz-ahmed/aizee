"""The self-contained offline evidence-pack verifier, embedded in every pack.

``OFFLINE_VERIFIER_SOURCE`` is written verbatim into each evidence pack as
``verify_pack.py`` at build time. It is stdlib-only Python so a pack can be
re-checked anywhere — air-gapped review machines, CI runners, court exhibits —
without installing aiZee. The same bytes are executable directly, which is why
tests run it as a subprocess against real packs.

Trust model, honestly:

* Hash verification detects corruption and naive tampering, always.
* A signature verified against the embedded public key proves only
  self-consistency — an adversary can re-sign a fully rewritten pack.
  Provenance requires ``--pubkey`` with the signer's key obtained through a
  trusted channel.
* The embedded verifier travels with the evidence and can itself be replaced
  by an adversary; the governed anchor is ``aizee evidence verify`` from a
  trusted aiZee installation. The offline verifier exists for environments
  where that installation is unavailable, not as a replacement for it.
"""

from __future__ import annotations

OFFLINE_VERIFIER_FILENAME = "verify_pack.py"

OFFLINE_VERIFIER_SOURCE = '''#!/usr/bin/env python3
"""Offline evidence-pack verifier — self-contained, stdlib-only.

Verifies an aiZee evidence pack without the aiZee runtime:

* recomputes sha256/size for MISSION.md and every manifested evidence file
* reports missing / changed / extra files
* evaluates the detached manifest signature (manifest.sig.json) when present

Exit codes:
  0  verified     — no evidence of tampering
  1  tampered     — positive evidence: missing/changed/extra files or an
                    invalid signature under the key used
  2  inconclusive — a signature is present but cannot be evaluated at all
                    (malformed, or cryptography unavailable), so integrity
                    can be neither established nor refuted

TRUST MODEL — read before relying on this output:
  Hash verification detects corruption and naive tampering. A signature that
  verifies against the public key embedded in the pack proves only
  self-consistency: an adversary rewriting the pack can re-sign it. Provenance
  requires --pubkey <hex> with the signer's Ed25519 public key obtained
  through a trusted channel. This script travels with the evidence and can be
  replaced along with it; the governed anchor is `aizee evidence verify` from
  a trusted aiZee installation.

Usage: python3 verify_pack.py [pack-dir] [--pubkey HEX] [--require-signed]
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path, PurePosixPath

SCHEMA = "aizee.evidence-pack.v1"
SIG_SCHEMA = "aizee.evidence-signature.v1"
SIG_FILENAME = "manifest.sig.json"

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    _HAS_CRYPTO = True
except ImportError:  # pragma: cover - depends on environment
    _HAS_CRYPTO = False


def _strict_loads(text: str) -> object:
    """json.loads that refuses duplicate object keys (case-sensitive)."""

    def no_dupes(pairs: list) -> dict:
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError(f"duplicate key: {key}")
            out[key] = value
        return out

    return json.loads(text, object_pairs_hook=no_dupes)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_rel(raw: object) -> str | None:
    rel = str(raw)
    posix = PurePosixPath(rel)
    if (
        not rel
        or "\\\\" in rel
        or posix.is_absolute()
        or ".." in posix.parts
        or len(posix.parts) < 2
        or posix.parts[0] != "evidence"
    ):
        return None
    return rel


def _check_hashes(root: Path, doc: dict) -> tuple[list[str], list[str], list[str], list[str]]:
    problems: list[str] = []
    missing: list[str] = []
    changed: list[str] = []
    mission = doc.get("mission")
    if not isinstance(mission, dict) or mission.get("path") != "MISSION.md":
        problems.append("manifest mission metadata is missing or wrong")
    else:
        target = root / "MISSION.md"
        if not target.is_file():
            missing.append("MISSION.md")
        else:
            data = target.read_bytes()
            if len(data) != mission.get("bytes", -1) or _sha256(data) != mission.get("sha256", ""):
                changed.append("MISSION.md")
    rows = doc.get("files")
    if not isinstance(rows, list):
        problems.append("manifest files must be a list")
        rows = []
    expected: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            problems.append("manifest row is not an object")
            continue
        rel = _safe_rel(row.get("path", ""))
        if rel is None:
            problems.append(f"unsafe manifest path: {row.get('path', '')}")
            continue
        expected.add(rel)
        target = root / rel
        if not target.is_file():
            missing.append(rel)
            continue
        data = target.read_bytes()
        if len(data) != row.get("bytes", -1) or _sha256(data) != row.get("sha256", ""):
            changed.append(rel)
    extra: list[str] = []
    evidence_dir = root / "evidence"
    if evidence_dir.is_dir():
        for path in evidence_dir.rglob("*"):
            if path.is_file():
                rel = str(path.relative_to(root)).replace("\\\\", "/")
                if rel not in expected:
                    extra.append(rel)
    return problems, sorted(missing), sorted(changed), sorted(extra)


def _evaluate_signature(root: Path, manifest_bytes: bytes, pubkey_hex: str) -> tuple[str, str]:
    """Returns (state, detail): state in valid/invalid/unevaluable/unsigned."""
    sig_path = root / SIG_FILENAME
    if not sig_path.is_file():
        return "unsigned", "pack is unsigned"
    try:
        doc = _strict_loads(sig_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return "unevaluable", f"signature file unreadable: {exc}"
    if not isinstance(doc, dict) or doc.get("schema") != SIG_SCHEMA:
        return "unevaluable", "signature file has an unsupported schema"
    scheme = doc.get("scheme")
    signature = doc.get("signature")
    signed_ts = doc.get("signed_ts")
    if not isinstance(signature, str) or not isinstance(signed_ts, str):
        return "unevaluable", "signature file is missing signature or signed_ts"
    try:
        sig_bytes = bytes.fromhex(signature)
    except ValueError:
        return "unevaluable", "signature is not valid hex"
    signed_data = manifest_bytes + b"|" + str(signed_ts).encode("utf-8")
    if scheme == "hmac_sha512":
        return "unevaluable", (
            "hmac-signed packs verify only with the signer's symmetric key — "
            "re-verify on the signing machine with aizee evidence verify"
        )
    if scheme != "ed25519":
        return "unevaluable", f"unknown signature scheme: {scheme}"
    if not _HAS_CRYPTO:
        return "unevaluable", "cryptography package unavailable — cannot evaluate ed25519"
    key_hex = pubkey_hex or (doc.get("public_key") if isinstance(doc.get("public_key"), str) else "")
    if not key_hex:
        return "unevaluable", "no public key embedded and none supplied"
    try:
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(key_hex))
    except (ValueError, TypeError):
        return "unevaluable", "public key is not valid ed25519 hex"
    try:
        key.verify(sig_bytes, signed_data)
    except Exception:
        return "invalid", "ed25519 signature does not match the manifest"
    if pubkey_hex:
        return "valid", "ed25519 signature verified against the supplied key"
    return "valid", (
        "ed25519 signature self-consistent under the embedded key — "
        "provenance NOT authenticated; pass --pubkey from a trusted channel"
    )


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    flags = set(argv[1:]) - set(args)
    pubkey = ""
    if "--pubkey" in argv:
        index = argv.index("--pubkey")
        if index + 1 >= len(argv):
            print("tampered-or-error: --pubkey needs a hex argument")
            return 2
        pubkey = argv[index + 1]
        args = [a for a in args if a != pubkey]
    root = Path(args[0]).resolve() if args else Path(__file__).resolve().parent
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        print(f"inconclusive: no manifest.json in {root}")
        return 2
    try:
        doc = _strict_loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"inconclusive: manifest unreadable: {exc}")
        return 2
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        print("inconclusive: unsupported manifest schema")
        return 2
    manifest_bytes = manifest_path.read_bytes()
    problems, missing, changed, extra = _check_hashes(root, doc)
    sig_state, sig_detail = _evaluate_signature(root, manifest_bytes, pubkey)
    if "--require-signed" in flags and sig_state == "unsigned":
        sig_state, sig_detail = "unevaluable", "pack is unsigned and --require-signed was passed"
    tampered = bool(problems or missing or changed or extra) or sig_state == "invalid"
    for problem in problems:
        print(f"  malformed: {problem}")
    for rel in missing:
        print(f"  missing: {rel}")
    for rel in changed:
        print(f"  changed: {rel}")
    for rel in extra:
        print(f"  extra: {rel}")
    print(f"  signature: {sig_detail}")
    if tampered:
        print(f"tampered: {root}")
        return 1
    if sig_state == "unevaluable":
        print(f"inconclusive: {root}")
        return 2
    print(f"verified: {root}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
'''
