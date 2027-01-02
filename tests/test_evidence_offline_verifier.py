"""Tests for the embedded offline evidence-pack verifier."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from runtime.evidence_offline_verifier import OFFLINE_VERIFIER_FILENAME, OFFLINE_VERIFIER_SOURCE
from runtime.evidence_pack import EvidenceInput, build_pack

pytestmark = pytest.mark.mcp


@pytest.fixture(autouse=True)
def _isolated_signing_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AIZEE_ROOT", str(tmp_path))


def _pack(tmp_path: Path, **kwargs):
    src = tmp_path / "a.txt"
    src.write_text("alpha", encoding="utf-8")
    return build_pack(tmp_path, "review", [EvidenceInput("source", src)], tmp_path / "pack", **kwargs)


def _run(pack_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(pack_dir / OFFLINE_VERIFIER_FILENAME), str(pack_dir), *args],
        capture_output=True, text=True, timeout=60,
    )


def _namespace() -> dict:
    ns: dict = {"__name__": "offline_test"}
    exec(compile(OFFLINE_VERIFIER_SOURCE, "verify_pack.py", "exec"), ns)
    return ns


class TestEmbedding:
    def test_pack_contains_verifier_byte_identical(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        embedded = (pack.root / OFFLINE_VERIFIER_FILENAME).read_text(encoding="utf-8")
        assert embedded == OFFLINE_VERIFIER_SOURCE

    def test_verifier_is_valid_python(self) -> None:
        compile(OFFLINE_VERIFIER_SOURCE, "verify_pack.py", "exec")


class TestSubprocessVerdicts:
    def test_clean_signed_pack_exits_zero(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        result = _run(pack.root)
        assert result.returncode == 0
        assert "verified" in result.stdout
        assert "self-consistent" in result.stdout

    def test_tampered_evidence_exits_one(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        (pack.root / "evidence/source/01-a.txt").write_text("replaced", encoding="utf-8")
        result = _run(pack.root)
        assert result.returncode == 1
        assert "changed" in result.stdout

    def test_tampered_manifest_invalidates_signature(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        manifest = json.loads(pack.manifest.read_text(encoding="utf-8"))
        manifest["files"][0]["sha256"] = "0" * 64
        pack.manifest.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        result = _run(pack.root)
        assert result.returncode == 1
        assert "does not match" in result.stdout

    def test_missing_and_extra_reported(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        (pack.root / "evidence/source/01-a.txt").unlink()
        (pack.root / "evidence/source/99-x.txt").write_text("x", encoding="utf-8")
        result = _run(pack.root)
        assert result.returncode == 1
        assert "missing" in result.stdout
        assert "extra" in result.stdout

    def test_unsigned_pack_verifies_hashwise(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path, sign=False)
        result = _run(pack.root)
        assert result.returncode == 0
        assert "unsigned" in result.stdout

    def test_require_signed_unsigned_is_inconclusive(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path, sign=False)
        result = _run(pack.root, "--require-signed")
        assert result.returncode == 2

    def test_malformed_signature_is_inconclusive(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        (pack.root / "manifest.sig.json").write_text("{broken", encoding="utf-8")
        result = _run(pack.root)
        assert result.returncode == 2
        assert "inconclusive" in result.stdout

    def test_missing_manifest_is_inconclusive(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        pack.manifest.unlink()
        result = _run(pack.root)
        assert result.returncode == 2

    def test_pubkey_override_authenticates(self, tmp_path: Path) -> None:
        key_dir = tmp_path / "keys"
        key_dir.mkdir()
        from runtime.audit_signing import AuditSigner

        signer = AuditSigner(key_path=key_dir / "sign.pem")
        pack = _pack(tmp_path, signer=signer)
        pubkey = signer.export_public_key()
        assert pubkey is not None
        result = _run(pack.root, "--pubkey", pubkey.hex())
        assert result.returncode == 0
        assert "supplied key" in result.stdout

    def test_wrong_pubkey_is_tampered(self, tmp_path: Path) -> None:
        key_a = tmp_path / "ka"
        key_b = tmp_path / "kb"
        key_a.mkdir()
        key_b.mkdir()
        from runtime.audit_signing import AuditSigner

        signer_a = AuditSigner(key_path=key_a / "sign.pem")
        wrong = AuditSigner(key_path=key_b / "sign.pem").export_public_key()
        pack = _pack(tmp_path, signer=signer_a)
        assert wrong is not None
        result = _run(pack.root, "--pubkey", wrong.hex())
        assert result.returncode == 1


class TestInProcessBranches:
    def test_no_cryptography_is_unevaluable(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        ns = _namespace()
        ns["_HAS_CRYPTO"] = False
        state, detail = ns["_evaluate_signature"](
            pack.root, pack.manifest.read_bytes(), "",
        )
        assert state == "unevaluable"
        assert "cryptography" in detail

    def test_hmac_scheme_is_unevaluable_offline(self, tmp_path: Path) -> None:
        import hashlib

        pack = _pack(tmp_path)
        manifest_bytes = pack.manifest.read_bytes()
        doc = {
            "schema": "aizee.evidence-signature.v1",
            "scheme": "hmac_sha512",
            "signature": "ab" * 32,
            "public_key": None,
            "payload_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "signed_ts": "1700000000.0",
        }
        (pack.root / "manifest.sig.json").write_text(json.dumps(doc), encoding="utf-8")
        ns = _namespace()
        state, detail = ns["_evaluate_signature"](pack.root, manifest_bytes, "")
        assert state == "unevaluable"
        assert "hmac" in detail

    def test_unknown_scheme_is_unevaluable(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        sig_file = pack.root / "manifest.sig.json"
        doc = json.loads(sig_file.read_text(encoding="utf-8"))
        doc["scheme"] = "rsa-pss"
        sig_file.write_text(json.dumps(doc), encoding="utf-8")
        ns = _namespace()
        state, detail = ns["_evaluate_signature"](pack.root, pack.manifest.read_bytes(), "")
        assert state == "unevaluable"
        assert "unknown signature scheme" in detail

    def test_missing_pubkey_and_no_embedded(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        sig_file = pack.root / "manifest.sig.json"
        doc = json.loads(sig_file.read_text(encoding="utf-8"))
        doc["public_key"] = None
        sig_file.write_text(json.dumps(doc), encoding="utf-8")
        ns = _namespace()
        state, detail = ns["_evaluate_signature"](pack.root, pack.manifest.read_bytes(), "")
        assert state == "unevaluable"
        assert "no public key" in detail

    def test_invalid_pubkey_hex(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        ns = _namespace()
        state, detail = ns["_evaluate_signature"](pack.root, pack.manifest.read_bytes(), "zz-no")
        assert state == "unevaluable"
        assert "not valid ed25519 hex" in detail

    def test_non_hex_signature_field(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        sig_file = pack.root / "manifest.sig.json"
        doc = json.loads(sig_file.read_text(encoding="utf-8"))
        doc["signature"] = "not-hex!!"
        sig_file.write_text(json.dumps(doc), encoding="utf-8")
        ns = _namespace()
        state, _detail = ns["_evaluate_signature"](pack.root, pack.manifest.read_bytes(), "")
        assert state == "unevaluable"

    def test_missing_sig_fields(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        (pack.root / "manifest.sig.json").write_text(
            json.dumps({"schema": "aizee.evidence-signature.v1", "scheme": "ed25519"}),
            encoding="utf-8",
        )
        ns = _namespace()
        state, detail = ns["_evaluate_signature"](pack.root, pack.manifest.read_bytes(), "")
        assert state == "unevaluable"
        assert "missing signature" in detail

    def test_bad_sig_schema(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        (pack.root / "manifest.sig.json").write_text(json.dumps({"schema": "x"}), encoding="utf-8")
        ns = _namespace()
        state, detail = ns["_evaluate_signature"](pack.root, pack.manifest.read_bytes(), "")
        assert state == "unevaluable"
        assert "unsupported schema" in detail

    def test_unsigned_detail(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path, sign=False)
        ns = _namespace()
        state, detail = ns["_evaluate_signature"](pack.root, pack.manifest.read_bytes(), "")
        assert state == "unsigned"
        assert "unsigned" in detail

    def test_strict_loads_rejects_duplicates(self) -> None:
        ns = _namespace()
        with pytest.raises(ValueError, match="duplicate key"):
            ns["_strict_loads"]('{"a": 1, "a": 2}')

    def test_safe_rel_rules(self) -> None:
        ns = _namespace()
        safe = ns["_safe_rel"]
        assert safe("evidence/source/01-a.txt") == "evidence/source/01-a.txt"
        assert safe("evidence/../escape") is None
        assert safe("evidence\\win") is None
        assert safe("/abs/path") is None
        assert safe("other/file.txt") is None
        assert safe("") is None
        assert safe("evidence") is None

    def test_check_hashes_malformed_rows(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        ns = _namespace()
        problems, missing, changed, _extra = ns["_check_hashes"](
            pack.root, {"mission": {"path": "WRONG"}, "files": ["not-a-dict", {"path": "..\\evil"}]}
        )
        assert any("mission" in p for p in problems)
        assert any("not an object" in p for p in problems)
        assert any("unsafe" in p for p in problems)
        assert missing == []
        assert changed == []

    def test_check_hashes_files_not_list(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        ns = _namespace()
        problems, _m, _c, _e = ns["_check_hashes"](pack.root, {"mission": {}, "files": "nope"})
        assert any("must be a list" in p for p in problems)

    def test_check_hashes_mission_changed_and_missing(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        ns = _namespace()
        manifest = json.loads(pack.manifest.read_text(encoding="utf-8"))
        mission = dict(manifest["mission"])
        mission["bytes"] = 999999
        _problems, missing, changed, _e = ns["_check_hashes"](pack.root, {"mission": mission, "files": []})
        assert "MISSION.md" in changed
        assert missing == []
        (pack.root / "MISSION.md").unlink()
        _p, missing2, _c2, _e2 = ns["_check_hashes"](pack.root, {"mission": manifest["mission"], "files": []})
        assert "MISSION.md" in missing2

    def test_main_pubkey_needs_argument(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        ns = _namespace()
        rc = ns["main"](["verify_pack.py", str(pack.root), "--pubkey"])
        assert rc == 2

    def test_main_bad_manifest_schema(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        pack.manifest.write_text(json.dumps({"schema": "nope"}), encoding="utf-8")
        ns = _namespace()
        rc = ns["main"](["verify_pack.py", str(pack.root)])
        assert rc == 2

    def test_main_unreadable_manifest(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        pack.manifest.write_text("{broken json", encoding="utf-8")
        ns = _namespace()
        rc = ns["main"](["verify_pack.py", str(pack.root)])
        assert rc == 2

    def test_main_missing_manifest(self, tmp_path: Path) -> None:
        pack = _pack(tmp_path)
        pack.manifest.unlink()
        ns = _namespace()
        rc = ns["main"](["verify_pack.py", str(pack.root)])
        assert rc == 2

    def test_main_clean_pack_zero(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        pack = _pack(tmp_path)
        ns = _namespace()
        rc = ns["main"](["verify_pack.py", str(pack.root)])
        assert rc == 0
