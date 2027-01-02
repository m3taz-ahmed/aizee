"""CLI tests for `aizee authmatrix` — gate display + end-to-end loopback replay."""

import http.server
import json
import threading

import pytest

CANARY = "cli-canary-cookie-55ab"


def _enable(root, **overrides):
    from runtime.settings import get_settings_manager

    mgr = get_settings_manager(root)
    section = mgr.get_section("security_testing")
    section["session_vault"] = True
    section["auth_matrix"] = True
    section["authorized_hosts"] = ["localhost"]
    section.update(overrides)
    mgr.update_section("security_testing", section)


@pytest.fixture()
def ready_root(tmp_path):
    (tmp_path / "state").mkdir(exist_ok=True)
    _enable(tmp_path)
    return tmp_path


class TestAuthmatrixStatusCLI:
    def test_status_json(self, ready_root, capsys) -> None:
        from aizee_cli import main

        rc = main(["--root", str(ready_root), "authmatrix", "status", "--json"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["auth_matrix"] is True
        assert data["allow_mutating"] is False
        assert data["authorized_hosts"] == ["localhost"]

    def test_status_text(self, ready_root, capsys) -> None:
        from aizee_cli import main

        rc = main(["--root", str(ready_root), "authmatrix", "status"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "authorization matrix" in out
        assert "localhost" in out

    def test_status_empty_boundary(self, tmp_path, capsys) -> None:
        from aizee_cli import main

        (tmp_path / "state").mkdir(exist_ok=True)
        _enable(tmp_path, authorized_hosts=[])
        rc = main(["--root", str(tmp_path), "authmatrix", "status"])
        assert rc == 0
        assert "(none declared)" in capsys.readouterr().out


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/me":
            cookie = self.headers.get("Cookie", "")
            if f"sid={CANARY}" in cookie:
                body = b'{"id": 7, "name": "owner"}'
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b"denied")
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture()
def loopback():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield port
    server.shutdown()


@pytest.mark.slow
class TestAuthmatrixRunCLI:
    def test_run_end_to_end_blind(self, ready_root, loopback, capsys) -> None:
        from aizee_cli import main
        from runtime.session_vault import SessionVault

        vault = SessionVault(ready_root, enabled=True)
        vault.put_session("owner", "localhost", cookies={"sid": CANARY})
        vault.put_session("userb", "localhost", cookies={"sid": "userb-cookie"})

        plan = {
            "scheme": "http", "host": "localhost", "port": loopback,
            "owner": "owner", "roles": ["userb"],
            "endpoints": [{"id": "me", "method": "GET", "path": "/api/me"}],
        }
        plan_file = ready_root / "plan.json"
        plan_file.write_text(json.dumps(plan), encoding="utf-8")

        rc = main(["--root", str(ready_root), "authmatrix", "run", "--file", str(plan_file), "--json"])
        assert rc == 0
        out = capsys.readouterr().out
        data = json.loads(out)
        assert data["requests_made"] == 3
        assert CANARY not in out
        assert "userb-cookie" not in out
        cells = {(c["endpoint"], c["role"]): c for c in data["cells"]}
        assert cells[("me", "anon")]["class"] == "denied"
        assert cells[("me", "owner")]["status"] == 200

    def test_run_text_output_blind(self, ready_root, loopback, capsys) -> None:
        from aizee_cli import main
        from runtime.session_vault import SessionVault

        vault = SessionVault(ready_root, enabled=True)
        vault.put_session("owner", "localhost", cookies={"sid": CANARY})
        plan = {
            "scheme": "http", "host": "localhost", "port": loopback,
            "owner": "owner", "roles": [],
            "endpoints": [{"id": "me", "method": "GET", "path": "/api/me"}],
        }
        plan_file = ready_root / "plan.json"
        plan_file.write_text(json.dumps(plan), encoding="utf-8")

        rc = main(["--root", str(ready_root), "authmatrix", "run", "--file", str(plan_file)])
        assert rc == 0
        out = capsys.readouterr().out
        assert "run complete" in out
        assert "never vulnerability verdicts" in out
        assert CANARY not in out

    def test_run_invalid_plan(self, ready_root, capsys) -> None:
        from aizee_cli import main

        bad = ready_root / "bad.json"
        bad.write_text("{broken", encoding="utf-8")
        rc = main(["--root", str(ready_root), "authmatrix", "run", "--file", str(bad)])
        assert rc == 2  # AizeeError contract
        assert "not valid JSON" in capsys.readouterr().out

    def test_run_disabled_gate(self, tmp_path, capsys) -> None:
        from aizee_cli import main

        (tmp_path / "state").mkdir(exist_ok=True)
        _enable(tmp_path, auth_matrix=False)
        plan = {"host": "localhost", "owner": "o", "roles": [], "endpoints": [{"method": "GET", "path": "/x"}]}
        pf = tmp_path / "p.json"
        pf.write_text(json.dumps(plan), encoding="utf-8")
        rc = main(["--root", str(tmp_path), "authmatrix", "run", "--file", str(pf)])
        assert rc == 2
        assert "disabled" in capsys.readouterr().out

    def test_run_via_stdin(self, ready_root, loopback, capsys, monkeypatch) -> None:
        import io

        from aizee_cli import main
        from runtime.session_vault import SessionVault

        vault = SessionVault(ready_root, enabled=True)
        vault.put_session("owner", "localhost", cookies={"sid": CANARY})
        plan = {
            "scheme": "http", "host": "localhost", "port": loopback,
            "owner": "owner", "roles": [],
            "endpoints": [{"id": "me", "method": "GET", "path": "/api/me"}],
        }
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(plan)))
        rc = main(["--root", str(ready_root), "authmatrix", "run", "--json"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert data["requests_made"] == 2
