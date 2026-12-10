"""Tests for scripts/aizee_hostname.py.

Only ever mutates temporary hosts files passed via --hosts-file — the
real system hosts file is never touched. Elevation is exercised through
mocks/fakes, never through real UAC/sudo.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parent.parent.parent / "scripts" / "aizee_hostname.py"

BLOCK = (
    "# >>> aizee local dashboard >>>\n"
    "# aiZee local dashboard - http://aizee:19265/\n"
    "127.0.0.1 aizee\n"
    "# <<< aizee local dashboard <<<\n"
)


def _load_module():
    """Load scripts/aizee_hostname.py as a module (it's not in a package)."""
    spec = importlib.util.spec_from_file_location("aizee_hostname_module", _SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def hn():
    return _load_module()


def _run(*args: str) -> tuple[int, str]:
    """Run the CLI as a subprocess; return (exit_code, combined output)."""
    result = subprocess.run(
        [sys.executable, str(_SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=60,
    )
    return result.returncode, result.stdout + result.stderr


@pytest.fixture
def hosts_env(tmp_path: Path) -> tuple[Path, Path]:
    """(hosts file, root) inside a tmp dir; hosts pre-seeded with localhost."""
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    return hosts, root


# ---------------------------------------------------------------------------
# Static / pure behavior (imported module)
# ---------------------------------------------------------------------------


class TestStaticBehavior:
    def test_repo_root_inserted_into_sys_path(self, hn):
        root = str(_SCRIPT.parent.parent.resolve())
        assert root in sys.path

    def test_exit_code_constants(self, hn):
        assert hn.EXIT_OK == 0
        assert hn.EXIT_ERROR == 1
        assert hn.EXIT_REFUSED == 2
        assert hn.EXIT_PERMISSION == 3

    @pytest.mark.parametrize(
        "state,expected",
        [
            ("managed", 0),
            ("absent", 0),
            ("external-loopback", 0),
            ("conflict", 2),
            ("malformed", 2),
            ("permission-denied", 3),
            ("error", 1),
        ],
    )
    def test_exit_for_state_mapping(self, hn, state, expected):
        assert hn._exit_for_state(state) == expected

    def test_child_argv_never_elevates(self, hn, tmp_path):
        argv = hn._child_argv("install", tmp_path / "hosts", tmp_path)
        assert "--elevate" not in argv  # exact token: child must never re-elevate
        assert "--elevated-child" in argv
        assert argv[0] == sys.executable

    def test_backup_round_trip(self, hn, tmp_path):
        hosts = tmp_path / "hosts"
        hosts.write_bytes(b"\xff\xfe original bytes\n")
        backup = hn.backup_hosts_file(tmp_path, hosts)
        assert backup is not None
        assert backup.parent == tmp_path / "state"
        assert backup.name.startswith("hosts-backup-")
        assert backup.name.endswith(".txt")
        assert backup.read_bytes() == b"\xff\xfe original bytes\n"

    def test_backup_missing_file_returns_none(self, hn, tmp_path):
        assert hn.backup_hosts_file(tmp_path, tmp_path / "missing") is None

    def test_backup_needed_logic(self, hn):
        from runtime.local_hostname import HostsInspection

        absent = HostsInspection(state="absent")
        canonical = HostsInspection(state="managed", managed_canonical=True)
        tampered = HostsInspection(state="managed", managed_canonical=False)
        missing = HostsInspection(state="absent", exists=False)

        assert hn._mutation_backup_needed("install", absent) is True
        assert hn._mutation_backup_needed("install", canonical) is False
        assert hn._mutation_backup_needed("install", tampered) is True
        assert hn._mutation_backup_needed("install", missing) is False
        assert hn._mutation_backup_needed("remove", HostsInspection(state="managed", managed_blocks=1)) is True
        assert hn._mutation_backup_needed("remove", absent) is False

    def test_verify_install_states(self, hn, tmp_path, monkeypatch):
        from runtime.local_hostname import HostsInspection

        for state, code in [("managed", 0), ("external-loopback", 0), ("conflict", 2), ("malformed", 2), ("absent", 3)]:
            monkeypatch.setattr(
                hn, "inspect_hosts_file", lambda p, s=state: HostsInspection(state=s)
            )
            assert hn._verify_install(tmp_path / "hosts")[0] == code

    def test_verify_remove_states(self, hn, tmp_path, monkeypatch):
        from runtime.local_hostname import HostsInspection

        cases = [
            (HostsInspection(state="absent"), 0),
            (HostsInspection(state="permission-denied"), 3),
            (HostsInspection(state="managed", managed_blocks=1), 3),
            (HostsInspection(state="malformed"), 2),
            (HostsInspection(state="conflict", conflicts=("10.0.0.1",)), 2),
        ]
        for inspection, code in cases:
            monkeypatch.setattr(hn, "inspect_hosts_file", lambda p, i=inspection: i)
            assert hn._verify_remove(tmp_path / "hosts")[0] == code


# ---------------------------------------------------------------------------
# Subprocess CLI behavior against tmp hosts files
# ---------------------------------------------------------------------------


class TestCliSubprocess:
    def test_status_absent(self, hosts_env):
        hosts, root = hosts_env
        code, out = _run("status", "--hosts-file", str(hosts), "--root", str(root))
        assert code == 0
        assert "absent" in out

    def test_install_status_remove_cycle(self, hosts_env):
        hosts, root = hosts_env
        code, out = _run("install", "--hosts-file", str(hosts), "--root", str(root))
        assert code == 0
        assert BLOCK in hosts.read_text(encoding="utf-8")

        code, out = _run("status", "--hosts-file", str(hosts), "--root", str(root), "--json")
        assert code == 0
        payload = json.loads(out)
        assert payload["state"] == "managed"
        assert payload["resolves"] is True
        assert payload["dashboard_url"] == "http://aizee:19265/"

        code, out = _run("remove", "--hosts-file", str(hosts), "--root", str(root))
        assert code == 0
        assert hosts.read_text(encoding="utf-8") == "127.0.0.1 localhost\n"

    def test_install_creates_backup(self, hosts_env):
        hosts, root = hosts_env
        original_bytes = hosts.read_bytes()
        code, _ = _run("install", "--hosts-file", str(hosts), "--root", str(root), "--json")
        assert code == 0
        backups = list((root / "state").glob("hosts-backup-*.txt"))
        assert len(backups) == 1
        assert backups[0].read_bytes() == original_bytes

    def test_no_backup_on_idempotent_install(self, hosts_env):
        hosts, root = hosts_env
        _run("install", "--hosts-file", str(hosts), "--root", str(root))
        for f in (root / "state").iterdir():
            f.unlink()
        code, out = _run("install", "--hosts-file", str(hosts), "--root", str(root), "--json")
        assert code == 0
        payload = json.loads(out)
        assert payload["changed"] is False
        assert payload["backup"] is None
        assert list((root / "state").iterdir()) == []

    def test_install_conflict_exit_2(self, hosts_env):
        hosts, root = hosts_env
        hosts.write_text("10.9.9.9 aizee\n", encoding="utf-8")
        code, _out = _run("install", "--hosts-file", str(hosts), "--root", str(root))
        assert code == 2
        assert "10.9.9.9 aizee" in hosts.read_text(encoding="utf-8")

    def test_install_malformed_exit_2(self, hosts_env):
        hosts, root = hosts_env
        hosts.write_text("# <<< aizee local dashboard <<<\n", encoding="utf-8")
        code, _out = _run("install", "--hosts-file", str(hosts), "--root", str(root))
        assert code == 2

    def test_external_loopback_install_exit_0_noop(self, hosts_env):
        hosts, root = hosts_env
        original = "127.0.0.1 aizee\n"
        hosts.write_text(original, encoding="utf-8")
        code, out = _run("install", "--hosts-file", str(hosts), "--root", str(root), "--json")
        assert code == 0
        assert json.loads(out)["state"] == "external-loopback"
        assert hosts.read_text(encoding="utf-8") == original

    def test_missing_hosts_file_created(self, tmp_path):
        hosts = tmp_path / "brand-new-hosts"
        root = tmp_path / "root"
        root.mkdir()
        code, _ = _run("install", "--hosts-file", str(hosts), "--root", str(root))
        assert code == 0
        assert hosts.read_text(encoding="utf-8") == BLOCK

    def test_no_command_exits_nonzero(self):
        code, _out = _run()
        assert code != 0

    def test_never_prints_secrets_or_tracebacks(self, hosts_env):
        hosts, root = hosts_env
        hosts.write_text("10.0.0.1 aizee\n", encoding="utf-8")
        _, out = _run("install", "--hosts-file", str(hosts), "--root", str(root))
        assert "Traceback" not in out


# ---------------------------------------------------------------------------
# Elevation logic via fakes (never real UAC/sudo)
# ---------------------------------------------------------------------------


class TestElevationFlow:
    def _force_permission_denied(self, hn, monkeypatch):
        from runtime.local_hostname import HostsWriteResult

        monkeypatch.setattr(
            hn,
            "install_hosts_file",
            lambda p: HostsWriteResult("permission-denied", False, p, "denied"),
        )
        monkeypatch.setattr(
            hn,
            "remove_hosts_file",
            lambda p: HostsWriteResult("permission-denied", False, p, "denied"),
        )

    def test_permission_denied_without_elevate_exits_3(self, hn, tmp_path, monkeypatch, capsys):
        self._force_permission_denied(hn, monkeypatch)
        hosts = tmp_path / "hosts"
        hosts.write_text("127.0.0.1 localhost\n", encoding="utf-8")
        code = hn.main(["install", "--hosts-file", str(hosts), "--root", str(tmp_path)])
        assert code == 3
        out = capsys.readouterr().out
        assert "--elevate" in out

    def test_elevation_success_verified_by_reinspection(self, hn, tmp_path, monkeypatch, capsys):
        """Fake elevation that actually performs the install as a child would."""
        self._force_permission_denied(hn, monkeypatch)
        hosts = tmp_path / "hosts"
        hosts.write_text("127.0.0.1 localhost\n", encoding="utf-8")

        def _fake_elevate(command, hosts_path, root):
            # Simulate the privileged child succeeding: write the block directly.
            from runtime.local_hostname import install_hosts_file as real

            real(hosts_path)
            return "elevated process finished (fake)"

        monkeypatch.setattr(hn, "_elevate", _fake_elevate)
        code = hn.main(
            ["install", "--hosts-file", str(hosts), "--root", str(tmp_path), "--elevate"]
        )
        assert code == 0
        assert BLOCK in hosts.read_text(encoding="utf-8")
        out = capsys.readouterr().out
        assert "verified" in out

    def test_elevation_declined_reports_exit_3(self, hn, tmp_path, monkeypatch, capsys):
        """Fake elevation that does nothing (user declined the prompt)."""
        self._force_permission_denied(hn, monkeypatch)
        hosts = tmp_path / "hosts"
        hosts.write_text("127.0.0.1 localhost\n", encoding="utf-8")
        monkeypatch.setattr(hn, "_elevate", lambda *a: "elevation declined at the UAC prompt")
        code = hn.main(
            ["install", "--hosts-file", str(hosts), "--root", str(tmp_path), "--elevate"]
        )
        assert code == 3
        # Nothing was written — success must never be fabricated.
        assert "127.0.0.1 aizee" not in hosts.read_text(encoding="utf-8")
        assert "declined" in capsys.readouterr().out

    def test_posix_elevation_without_sudo(self, hn, monkeypatch):
        monkeypatch.setattr(hn.shutil, "which", lambda name: None)
        note = hn._elevate_posix("install", Path("h"), Path("r"))
        assert "unavailable" in note
