"""CLI tests for `aizee vault` — the blind-access session vault surface.

Invariant under test: no command output ever contains credential values —
only labels, hostnames, entry names, and counts.
"""

import io
import json

import pytest

CANARY = "canary-value-never-printed-9f3a"


def _enable_vault(root) -> None:
    from runtime.settings import get_settings_manager

    mgr = get_settings_manager(root)
    section = mgr.get_section("security_testing")
    section["session_vault"] = True
    mgr.update_section("security_testing", section)


@pytest.fixture()
def vault_root(tmp_path):
    (tmp_path / "state").mkdir(exist_ok=True)
    _enable_vault(tmp_path)
    return tmp_path


def _put_doc(tmp_path, cookies=None, headers=None, note=""):
    doc = {"cookies": cookies or {}, "headers": headers or {}, "note": note}
    path = tmp_path / "doc.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


class TestVaultStatusCLI:
    def test_status_disabled(self, tmp_path, capsys) -> None:
        from aizee_cli import main

        (tmp_path / "state").mkdir(exist_ok=True)
        rc = main(["--root", str(tmp_path), "vault", "status"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "disabled" in out
        assert "Security Testing" in out

    def test_status_enabled_counts(self, vault_root, capsys) -> None:
        from aizee_cli import main

        doc = _put_doc(vault_root, cookies={"sid": CANARY})
        main(["--root", str(vault_root), "vault", "put", "acc-a", "--host", "app.example.com", "--file", str(doc)])
        capsys.readouterr()
        rc = main(["--root", str(vault_root), "vault", "status"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "enabled" in out
        assert "1 session(s)" in out

    def test_status_json_disabled(self, tmp_path, capsys) -> None:
        from aizee_cli import main

        (tmp_path / "state").mkdir(exist_ok=True)
        rc = main(["--root", str(tmp_path), "vault", "status", "--json"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data == {"enabled": False}

    def test_status_json_enabled(self, vault_root, capsys) -> None:
        from aizee_cli import main

        rc = main(["--root", str(vault_root), "vault", "status", "--json"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["enabled"] is True
        assert data["sessions"] == 0


class TestVaultPutCLI:
    def test_put_from_file(self, vault_root, capsys) -> None:
        from aizee_cli import main

        doc = _put_doc(vault_root, cookies={"sid": CANARY}, headers={"Authorization": f"Bearer {CANARY}"})
        rc = main(["--root", str(vault_root), "vault", "put", "acc-a", "--host", "app.example.com", "--file", str(doc)])
        assert rc == 0
        out = capsys.readouterr().out
        assert "stored" in out
        assert CANARY not in out

    def test_put_from_stdin(self, vault_root, capsys, monkeypatch) -> None:
        from aizee_cli import main

        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"cookies": {"sid": CANARY}})))
        rc = main(["--root", str(vault_root), "vault", "put", "acc-a", "--host", "app.example.com"])
        assert rc == 0

    def test_put_invalid_json(self, vault_root, capsys) -> None:
        from aizee_cli import main

        bad = vault_root / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        rc = main(["--root", str(vault_root), "vault", "put", "acc-a", "--host", "app.example.com", "--file", str(bad)])
        assert rc == 1
        assert "not valid JSON" in capsys.readouterr().out

    def test_put_non_object_document(self, vault_root, capsys) -> None:
        from aizee_cli import main

        arr = vault_root / "arr.json"
        arr.write_text("[1, 2]", encoding="utf-8")
        rc = main(["--root", str(vault_root), "vault", "put", "acc-a", "--host", "app.example.com", "--file", str(arr)])
        assert rc == 1
        assert "JSON object" in capsys.readouterr().out

    def test_put_cookies_not_object(self, vault_root, capsys) -> None:
        from aizee_cli import main

        bad = vault_root / "badc.json"
        bad.write_text(json.dumps({"cookies": [1]}), encoding="utf-8")
        rc = main(["--root", str(vault_root), "vault", "put", "acc-a", "--host", "app.example.com", "--file", str(bad)])
        assert rc == 1
        assert "must be JSON objects" in capsys.readouterr().out

    def test_put_blocked_when_disabled(self, tmp_path, capsys) -> None:
        from aizee_cli import main

        (tmp_path / "state").mkdir(exist_ok=True)
        doc = _put_doc(tmp_path, cookies={"sid": CANARY})
        rc = main(["--root", str(tmp_path), "vault", "put", "acc-a", "--host", "app.example.com", "--file", str(doc)])
        assert rc == 2  # AizeeError contract: validation errors exit 2
        assert "disabled" in capsys.readouterr().out


class TestVaultImportCLI:
    EXPORT = json.dumps([
        {"name": "sid", "value": CANARY, "domain": ".example.com"},
        {"name": "pref", "value": "plain", "domain": "app.example.com"},
    ])

    def test_import_from_file(self, vault_root, capsys) -> None:
        from aizee_cli import main

        src = vault_root / "export.json"
        src.write_text(self.EXPORT, encoding="utf-8")
        rc = main(["--root", str(vault_root), "vault", "import", "acc-a", "--file", str(src)])
        assert rc == 0
        out = capsys.readouterr().out
        assert "imported" in out
        assert "example.com" in out
        assert CANARY not in out

    def test_import_stdin_with_note(self, vault_root, capsys, monkeypatch) -> None:
        from aizee_cli import main

        monkeypatch.setattr("sys.stdin", io.StringIO(self.EXPORT))
        rc = main(["--root", str(vault_root), "vault", "import", "acc-a", "--note", "january rotation"])
        assert rc == 0


class TestVaultListCLI:
    def test_list_empty(self, vault_root, capsys) -> None:
        from aizee_cli import main

        rc = main(["--root", str(vault_root), "vault", "list"])
        assert rc == 0
        assert "empty" in capsys.readouterr().out

    def test_list_populated_blind(self, vault_root, capsys) -> None:
        from aizee_cli import main

        doc = _put_doc(vault_root, cookies={"sid": CANARY}, headers={"Authorization": f"Bearer {CANARY}"})
        main(["--root", str(vault_root), "vault", "put", "acc-a", "--host", "app.example.com", "--file", str(doc)])
        capsys.readouterr()
        rc = main(["--root", str(vault_root), "vault", "list"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "acc-a" in out
        assert "app.example.com" in out
        assert "sid" in out
        assert CANARY not in out

    def test_list_json(self, vault_root, capsys) -> None:
        from aizee_cli import main

        doc = _put_doc(vault_root, cookies={"sid": CANARY})
        main(["--root", str(vault_root), "vault", "put", "acc-a", "--host", "app.example.com", "--file", str(doc)])
        capsys.readouterr()
        rc = main(["--root", str(vault_root), "vault", "list", "--json"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["sessions"][0]["label"] == "acc-a"
        assert CANARY not in json.dumps(data)


class TestVaultDeleteCLI:
    def test_delete_hit(self, vault_root, capsys) -> None:
        from aizee_cli import main

        doc = _put_doc(vault_root, cookies={"sid": CANARY})
        main(["--root", str(vault_root), "vault", "put", "acc-a", "--host", "app.example.com", "--file", str(doc)])
        capsys.readouterr()
        rc = main(["--root", str(vault_root), "vault", "delete", "acc-a"])
        assert rc == 0
        assert "deleted" in capsys.readouterr().out

    def test_delete_host_scoped(self, vault_root, capsys) -> None:
        from aizee_cli import main

        doc = _put_doc(vault_root, cookies={"sid": CANARY})
        main(["--root", str(vault_root), "vault", "put", "acc-a", "--host", "app.example.com", "--file", str(doc)])
        capsys.readouterr()
        rc = main(["--root", str(vault_root), "vault", "delete", "acc-a", "--host", "app.example.com"])
        assert rc == 0
        assert "host app.example.com" in capsys.readouterr().out

    def test_delete_miss(self, vault_root, capsys) -> None:
        from aizee_cli import main

        rc = main(["--root", str(vault_root), "vault", "delete", "ghost"])
        assert rc == 1
        assert "nothing matched" in capsys.readouterr().out
