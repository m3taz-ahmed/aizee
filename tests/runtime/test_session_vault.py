"""Tests for runtime.session_vault — encrypted, blind-access session store."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from runtime.schemas import ValidationError
from runtime.session_vault import SessionVault

pytestmark = pytest.mark.mcp

CANARY = "secret-canary-value-9f8e7d6c"


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AIZEE_ROOT", str(tmp_path))
    monkeypatch.delenv("AIOS_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("AIOS_ENCRYPTION_KEY_FILE", raising=False)


@pytest.fixture
def vault(tmp_path: Path) -> SessionVault:
    return SessionVault(tmp_path)


def _put(vault: SessionVault, label: str = "account-a", host: str = "app.example.com") -> None:
    vault.put_session(
        label, host,
        cookies={"sessionid": CANARY, "csrftoken": "csrf-abc"},
        headers={"Authorization": f"Bearer {CANARY}"},
        note="test account",
    )


class TestGates:
    def test_disabled_vault_refuses_writes(self, tmp_path: Path) -> None:
        vault = SessionVault(tmp_path, enabled=False)
        with pytest.raises(ValidationError, match="disabled"):
            vault.put_session("a", "app.example.com", cookies={"x": "y"})

    def test_disabled_vault_refuses_reads(self, tmp_path: Path) -> None:
        vault = SessionVault(tmp_path, enabled=False)
        with pytest.raises(ValidationError, match="disabled"):
            vault.list_sessions()
        with pytest.raises(ValidationError, match="disabled"):
            vault.hosts()
        with pytest.raises(ValidationError, match="disabled"):
            vault.injection_material("a", "app.example.com")
        with pytest.raises(ValidationError, match="disabled"):
            vault.delete_session("a")

    def test_plaintext_mode_refuses_storage(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("AIOS_ENCRYPTION_KEY", "plaintext")
        vault = SessionVault(tmp_path)
        with pytest.raises(ValidationError, match="plaintext"):
            vault.put_session("a", "app.example.com", cookies={"x": "y"})
        assert not (tmp_path / "state" / "session_vault.enc").exists()


class TestEncryptionAtRest:
    def test_vault_file_is_encrypted(self, vault: SessionVault, tmp_path: Path) -> None:
        _put(vault)
        raw = (tmp_path / "state" / "session_vault.enc").read_bytes()
        assert raw.startswith(b"AIOS_ENC:")
        assert CANARY.encode() not in raw
        assert b"sessionid" not in raw

    def test_roundtrip_across_instances(self, vault: SessionVault, tmp_path: Path) -> None:
        _put(vault)
        fresh = SessionVault(tmp_path)
        material = fresh.injection_material("account-a", "app.example.com")
        assert material["cookies"]["sessionid"] == CANARY


class TestBlindness:
    def test_list_sessions_never_contains_values(self, vault: SessionVault) -> None:
        _put(vault)
        rendered = json.dumps(vault.list_sessions())
        assert CANARY not in rendered
        assert "csrf-abc" not in rendered
        assert "sessionid" in rendered  # names are metadata, values are not

    def test_list_sessions_shape(self, vault: SessionVault) -> None:
        _put(vault)
        sessions = vault.list_sessions()
        assert len(sessions) == 1
        entry = sessions[0]
        assert entry["label"] == "account-a"
        assert entry["note"] == "test account"
        assert entry["cookie_count"] == 2
        assert entry["header_names"] == ["Authorization"]
        host = entry["hosts"][0]
        assert host["host"] == "app.example.com"
        assert sorted(host["cookie_names"]) == ["csrftoken", "sessionid"]
        assert host["updated"]

    def test_hosts_listing(self, vault: SessionVault) -> None:
        _put(vault)
        vault.put_session("account-b", "other.example.com", cookies={"x": "y"})
        assert vault.hosts() == ["app.example.com", "other.example.com"]


class TestValidation:
    def test_invalid_label_rejected(self, vault: SessionVault) -> None:
        with pytest.raises(ValidationError, match="label"):
            vault.put_session("bad label!", "app.example.com", cookies={"x": "y"})

    def test_invalid_host_rejected(self, vault: SessionVault) -> None:
        with pytest.raises(ValidationError, match="hostname"):
            vault.put_session("a", "not a host!!", cookies={"x": "y"})

    def test_empty_material_rejected(self, vault: SessionVault) -> None:
        with pytest.raises(ValidationError, match="at least one"):
            vault.put_session("a", "app.example.com")

    def test_oversized_value_rejected(self, vault: SessionVault) -> None:
        with pytest.raises(ValidationError, match="oversized"):
            vault.put_session("a", "app.example.com", cookies={"x": "v" * 9000})

    def test_invalid_cookie_name_rejected(self, vault: SessionVault) -> None:
        with pytest.raises(ValidationError, match="cookie name"):
            vault.put_session("a", "app.example.com", cookies={"bad name": "y"})

    def test_host_cap_enforced(self, vault: SessionVault) -> None:
        for i in range(16):
            vault.put_session("a", f"h{i}.example.com", cookies={"x": "y"})
        with pytest.raises(ValidationError, match="too many hosts"):
            vault.put_session("a", "h17.example.com", cookies={"x": "y"})

    def test_session_cap_enforced(self, vault: SessionVault) -> None:
        for i in range(32):
            vault.put_session(f"s{i}", "app.example.com", cookies={"x": "y"})
        with pytest.raises(ValidationError, match="too many sessions"):
            vault.put_session("s32", "app.example.com", cookies={"x": "y"})

    def test_entry_cap_enforced(self, vault: SessionVault) -> None:
        cookies = {f"c{i}": "v" for i in range(65)}
        with pytest.raises(ValidationError, match="too many cookie"):
            vault.put_session("a", "app.example.com", cookies=cookies)


class TestImport:
    def test_import_groups_by_host(self, vault: SessionVault) -> None:
        document = json.dumps([
            {"name": "sid", "value": CANARY, "domain": ".example.com"},
            {"name": "prefs", "value": "p1", "domain": "example.com"},
            {"name": "other", "value": "o1", "domain": "api.example.com"},
        ])
        counts = vault.import_cookie_json("account-a", document)
        assert counts == {"api.example.com": 1, "example.com": 2}

    def test_import_rejects_invalid_json(self, vault: SessionVault) -> None:
        with pytest.raises(ValidationError, match="not valid JSON"):
            vault.import_cookie_json("a", "{broken")

    def test_import_rejects_non_array(self, vault: SessionVault) -> None:
        with pytest.raises(ValidationError, match="non-empty JSON array"):
            vault.import_cookie_json("a", "{}")
        with pytest.raises(ValidationError, match="non-empty JSON array"):
            vault.import_cookie_json("a", "[]")

    def test_import_rejects_bad_rows(self, vault: SessionVault) -> None:
        with pytest.raises(ValidationError, match="objects"):
            vault.import_cookie_json("a", '["not-an-object"]')
        with pytest.raises(ValidationError, match="name, value, and domain"):
            vault.import_cookie_json("a", '[{"name": "x"}]')


class TestDelete:
    def test_delete_session(self, vault: SessionVault) -> None:
        _put(vault)
        assert vault.delete_session("account-a") is True
        assert vault.list_sessions() == []
        assert vault.delete_session("account-a") is False

    def test_delete_host_within_session(self, vault: SessionVault) -> None:
        _put(vault)
        vault.put_session("account-a", "api.example.com", cookies={"x": "y"})
        assert vault.delete_session("account-a", host="api.example.com") is True
        sessions = vault.list_sessions()
        assert len(sessions) == 1
        assert [h["host"] for h in sessions[0]["hosts"]] == ["app.example.com"]

    def test_delete_last_host_removes_session(self, vault: SessionVault) -> None:
        _put(vault)
        assert vault.delete_session("account-a", host="app.example.com") is True
        assert vault.list_sessions() == []

    def test_delete_missing_host_is_false(self, vault: SessionVault) -> None:
        _put(vault)
        assert vault.delete_session("account-a", host="nope.example.com") is False


class TestInjectionMaterial:
    def test_returns_exact_values(self, vault: SessionVault) -> None:
        _put(vault)
        material = vault.injection_material("account-a", "app.example.com")
        assert material["cookies"] == {"sessionid": CANARY, "csrftoken": "csrf-abc"}
        assert material["headers"] == {"Authorization": f"Bearer {CANARY}"}

    def test_unknown_label_rejected(self, vault: SessionVault) -> None:
        with pytest.raises(ValidationError, match="unknown session"):
            vault.injection_material("ghost", "app.example.com")

    def test_unknown_host_rejected(self, vault: SessionVault) -> None:
        _put(vault)
        with pytest.raises(ValidationError, match="no material for host"):
            vault.injection_material("account-a", "other.example.com")

    def test_merge_preserves_existing_entries(self, vault: SessionVault) -> None:
        _put(vault)
        vault.put_session("account-a", "app.example.com", cookies={"extra": "e1"})
        material = vault.injection_material("account-a", "app.example.com")
        assert material["cookies"]["sessionid"] == CANARY
        assert material["cookies"]["extra"] == "e1"


class TestCorruption:
    def test_corrupt_vault_refuses(self, vault: SessionVault, tmp_path: Path) -> None:
        path = tmp_path / "state" / "session_vault.enc"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"AIOS_ENC:not-a-valid-token")
        with pytest.raises(ValidationError, match="unreadable or corrupt"):
            vault.list_sessions()


class TestCoverageGaps:
    def _write_vault_doc(self, tmp_path: Path, doc: object) -> None:
        from runtime import crypto

        path = tmp_path / "state" / "session_vault.enc"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(crypto.encrypt_bytes(json.dumps(doc).encode()))

    def test_wrong_schema_rejected(self, vault: SessionVault, tmp_path: Path) -> None:
        self._write_vault_doc(tmp_path, {"schema": "other", "sessions": {}})
        with pytest.raises(ValidationError, match="unsupported schema"):
            vault.list_sessions()

    def test_sessions_not_dict_rejected(self, vault: SessionVault, tmp_path: Path) -> None:
        self._write_vault_doc(tmp_path, {"schema": "aizee.session-vault.v1", "sessions": []})
        with pytest.raises(ValidationError, match="corrupt"):
            vault.list_sessions()

    def test_plaintext_write_refused_even_if_encryption_degrades(
        self, vault: SessionVault, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("runtime.session_vault.crypto.encrypt_bytes", lambda b: b)
        with pytest.raises(ValidationError, match="encryption did not engage"):
            vault.put_session("a", "app.example.com", cookies={"x": "y"})

    def test_atomic_write_failure_cleans_tmp(
        self, vault: SessionVault, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def broken_replace(src: str, dst: str) -> None:
            raise OSError("disk full simulation")

        monkeypatch.setattr("runtime.session_vault.os.replace", broken_replace)
        with pytest.raises(OSError, match="disk full"):
            vault.put_session("a", "app.example.com", cookies={"x": "y"})
        leftovers = list((tmp_path / "state").glob("vault-*.tmp"))
        assert leftovers == []


def test_cleanup_failure_still_raises_original(vault, tmp_path, monkeypatch):
    """When both the write and the tmp cleanup fail, the write error wins."""

    def broken_replace(src: str, dst: str) -> None:
        raise OSError("disk full simulation")

    def broken_unlink(path: str) -> None:
        raise OSError("file locked")

    monkeypatch.setattr("runtime.session_vault.os.replace", broken_replace)
    monkeypatch.setattr("runtime.session_vault.os.unlink", broken_unlink)
    with pytest.raises(OSError, match="disk full"):
        vault.put_session("a", "app.example.com", cookies={"x": "y"})
