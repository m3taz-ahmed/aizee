"""Tests for the secrets broker and scoped MCP spawn env (microsandbox/gocker adoption)."""

from __future__ import annotations

from pathlib import Path

import pytest

from runtime.secrets_broker import SecretsBroker, default_broker, reset_default_broker

# -- SecretsBroker unit ------------------------------------------------------------


def _broker() -> SecretsBroker:
    return SecretsBroker(environ={"GITHUB_TOKEN": "ghp_x", "OPENAI_API_KEY": "sk-x", "PATH": "/bin"})


def test_resolve_returns_only_requested() -> None:
    broker = _broker()
    out = broker.resolve(["GITHUB_TOKEN"])
    assert out == {"GITHUB_TOKEN": "ghp_x"}


def test_resolve_missing_key_skipped_and_logged(caplog: pytest.LogCaptureFixture) -> None:
    broker = _broker()
    with caplog.at_level("WARNING"):
        out = broker.resolve(["NOPE_MISSING"])
    assert out == {}
    assert "NOPE_MISSING" in caplog.text


def test_repr_never_exposes_values() -> None:
    broker = _broker()
    text = repr(broker) + str(broker)
    assert "ghp_x" not in text
    assert "sk-x" not in text


def test_has_without_exposure() -> None:
    broker = _broker()
    assert broker.has("GITHUB_TOKEN") is True
    assert broker.has("NOPE") is False


def test_scoped_env_grants_and_audits(caplog: pytest.LogCaptureFixture) -> None:
    broker = _broker()
    with caplog.at_level("INFO"):
        out = broker.scoped_env(["GITHUB_TOKEN", "MISSING_KEY"], "test-server")
    assert out == {"GITHUB_TOKEN": "ghp_x"}
    assert "test-server" in caplog.text
    assert "ghp_x" not in caplog.text  # values never logged


def test_dotenv_loading_with_allowlist(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "GITHUB_TOKEN=from_file\nEVIL_INJECTED=nope\n# comment\n\nQUOTED=\"qv\"\n",
        encoding="utf-8",
    )
    broker = SecretsBroker(
        environ={}, env_file=env_file, dotenv_allowlist=frozenset({"GITHUB_TOKEN", "QUOTED"})
    )
    assert broker.has("GITHUB_TOKEN") is True
    assert broker.has("EVIL_INJECTED") is False
    assert broker.resolve(["QUOTED"])["QUOTED"] == "qv"


def test_dotenv_missing_file_ok(tmp_path: Path) -> None:
    broker = SecretsBroker(environ={"A": "1"}, env_file=tmp_path / "nonexistent")
    assert broker.has("A") is True


def test_environ_overrides_dotenv(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("KEY=from_file\n", encoding="utf-8")
    broker = SecretsBroker(environ={"KEY": "from_environ"}, env_file=env_file)
    assert broker.resolve(["KEY"])["KEY"] == "from_environ"


def test_default_broker_singleton() -> None:
    reset_default_broker()
    try:
        first = default_broker()
        assert default_broker() is first
    finally:
        reset_default_broker()


# -- scoped spawn env integration ----------------------------------------------------


def _make_client(tmp_path: Path, server_config: dict) -> object:
    """Build an McpClient with a stubbed config, without spawning anything."""
    import json

    from runtime.mcp_client import McpClient

    mcp_dir = tmp_path / "aizee_mcp"
    mcp_dir.mkdir(exist_ok=True)
    (mcp_dir / "config.json").write_text(
        json.dumps({"mcp_servers": {"testserver": server_config}}), encoding="utf-8"
    )
    client = McpClient("testserver", tmp_path, settings_manager=None, enforce=False)
    return client


def test_scoped_secrets_restrict_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    reset_default_broker()
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secret")
    monkeypatch.setenv("OPENAI_API_KEY", "sk_secret")
    monkeypatch.delenv("AIZEE_MCP_ENV_PASSTHROUGH", raising=False)
    try:
        client = _make_client(tmp_path, {
            "command": "python", "args": ["srv.py"], "secrets": ["GITHUB_TOKEN"],
        })
        env = client._build_spawn_env()
        assert env.get("GITHUB_TOKEN") == "ghp_secret"
        # The broad prefix passthrough is discarded for scoped servers:
        # OPENAI_ would normally ride along via api_key_patterns.
        assert "OPENAI_API_KEY" not in env
        assert "AIZEE_ROOT" in env
    finally:
        reset_default_broker()


def test_unscoped_server_keeps_legacy_prefix_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk_secret")
    monkeypatch.delenv("AIZEE_MCP_ENV_PASSTHROUGH", raising=False)
    client = _make_client(tmp_path, {"command": "python", "args": ["srv.py"]})
    env = client._build_spawn_env()
    assert env.get("OPENAI_API_KEY") == "sk_secret"


def test_empty_secrets_list_means_no_api_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Explicit empty declaration = fully sealed server: essential system
    # vars only, zero credentials.
    reset_default_broker()
    monkeypatch.setenv("OPENAI_API_KEY", "sk_secret")
    monkeypatch.delenv("AIZEE_MCP_ENV_PASSTHROUGH", raising=False)
    try:
        client = _make_client(tmp_path, {
            "command": "python", "args": ["srv.py"], "secrets": [],
        })
        env = client._build_spawn_env()
        assert "OPENAI_API_KEY" not in env
        assert env.get("AIZEE_ROOT") == str(tmp_path)
    finally:
        reset_default_broker()


def test_scoped_missing_key_absent_in_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reset_default_broker()
    monkeypatch.delenv("NOPE_KEY", raising=False)
    monkeypatch.delenv("AIZEE_MCP_ENV_PASSTHROUGH", raising=False)
    try:
        client = _make_client(tmp_path, {
            "command": "python", "args": ["srv.py"], "secrets": ["NOPE_KEY"],
        })
        env = client._build_spawn_env()
        assert "NOPE_KEY" not in env
    finally:
        reset_default_broker()

# -- dotenv parser edge branches --------------------------------------------------


def test_dotenv_edge_lines(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment line\n"
        "\n"
        "no-equals-sign\n"
        "=empty-key\n"
        "REAL_KEY=real-value\n"
        'QUOTED="quoted"\n',
        encoding="utf-8",
    )
    broker = SecretsBroker(environ={}, env_file=env_file)
    assert broker.resolve(["REAL_KEY"]) == {"REAL_KEY": "real-value"}
    assert broker.resolve(["QUOTED"]) == {"QUOTED": "quoted"}
    assert "" not in broker.resolve(["", "REAL_KEY"]) or broker.resolve([""]) == {}


def test_dotenv_allowlist_filters(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("ALLOWED=1\nBLOCKED=2\n", encoding="utf-8")
    broker = SecretsBroker(environ={}, env_file=env_file, dotenv_allowlist=frozenset({"ALLOWED"}))
    assert broker.resolve(["ALLOWED", "BLOCKED"]) == {"ALLOWED": "1"}


def test_default_broker_reads_existing_env_file(tmp_path: Path, monkeypatch) -> None:
    """A real .env under os_root survives the existence probe (the false edge
    of the ``not env_file.is_file()`` check) and feeds the broker store."""
    monkeypatch.delenv("AIOS_ENCRYPTION_KEY", raising=False)
    (tmp_path / ".env").write_text("AIOS_ENCRYPTION_KEY=dotenv-secret\n", encoding="utf-8")
    reset_default_broker()
    try:
        broker = default_broker(tmp_path)
        assert broker.resolve(["AIOS_ENCRYPTION_KEY"]) == {"AIOS_ENCRYPTION_KEY": "dotenv-secret"}
    finally:
        reset_default_broker()

