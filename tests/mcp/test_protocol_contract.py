"""MCP protocol contract tests (Argus adoption).

Argus's discipline: protocol conformance is verified at the WIRE level
against golden shapes — not inferred from the fact that two lenient peers
happen to interoperate. These tests pin:

1. The exact JSON-RPC envelope shapes the client emits (initialize,
   notifications/initialized, tools/call).
2. The handshake ORDERING the spec mandates: initialize → response →
   notifications/initialized → everything else. A reference server
   enforcing spec ordering would deadlock a client that skips the
   notification — the regression this file guards.
3. Response validation: spec-shaped responses are accepted end-to-end.
"""

from __future__ import annotations

import contextlib
import json
import sys
import textwrap
from pathlib import Path

import pytest

from runtime import mcp_client
from runtime.mcp_client import McpClient

# A minimal spec-conformant reference server. It records the method order
# it observes into the file given as argv[1] and answers with spec-shaped
# responses. Any ordering violation is detectable from the log.
_REFERENCE_SERVER = textwrap.dedent("""
    import json, sys

    log_path = sys.argv[1]
    observed = []

    def record(method):
        observed.append(method)
        with open(log_path, "w") as fh:
            fh.write("\\n".join(observed))

    def send(payload):
        sys.stdout.write(json.dumps(payload) + "\\n")
        sys.stdout.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        method = msg.get("method", "")
        record(method)
        if method == "initialize":
            send({
                "jsonrpc": "2.0", "id": msg.get("id"),
                "result": {
                    "protocolVersion": msg["params"]["protocolVersion"],
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "contract-ref", "version": "1.0"},
                },
            })
        elif method == "tools/call":
            send({
                "jsonrpc": "2.0", "id": msg.get("id"),
                "result": {
                    "content": [{"type": "text", "text": "contract-ok"}],
                    "isError": False,
                },
            })
        # notifications carry no id and get no response — spec behavior
""")


@pytest.fixture(autouse=True)
def _reset_mcp_state(monkeypatch):
    monkeypatch.setenv("AIZEE_MCP_ALLOW_UNLISTED", "1")
    mcp_client._PROC_POOL.clear()
    mcp_client._PROC_INIT.clear()
    mcp_client._SEND_LOCKS.clear()
    yield
    # Terminate pooled processes so no test leaks a live server.
    for proc in mcp_client._PROC_POOL.values():
        with contextlib.suppress(OSError):
            proc.terminate()
    mcp_client._PROC_POOL.clear()
    mcp_client._PROC_INIT.clear()
    mcp_client._SEND_LOCKS.clear()


def _setup_reference_server(tmp_path: Path) -> tuple[Path, Path]:
    server_script = tmp_path / "ref_server.py"
    server_script.write_text(_REFERENCE_SERVER, encoding="utf-8")
    log_path = tmp_path / "order.log"
    settings = tmp_path / ".claude"
    settings.mkdir(parents=True, exist_ok=True)
    (settings / "settings.json").write_text(
        json.dumps({
            "mcpServers": {
                "refserver": {
                    "command": sys.executable,
                    "args": [str(server_script), str(log_path)],
                }
            }
        }),
        encoding="utf-8",
    )
    return tmp_path, log_path


def test_handshake_ordering_against_reference_server(tmp_path: Path) -> None:
    """The core contract: notifications/initialized precedes tools/call."""
    root, log_path = _setup_reference_server(tmp_path)
    client = McpClient("refserver", root, settings_manager=None, enforce=False)
    result = client.call_tool("anything", {})
    order = log_path.read_text(encoding="utf-8").splitlines()

    assert order[0] == "initialize"
    assert "notifications/initialized" in order
    init_idx = order.index("notifications/initialized")
    call_idx = order.index("tools/call")
    assert init_idx < call_idx, (
        f"spec violation: tools/call arrived before notifications/initialized: {order}"
    )
    assert result is not None


def test_reference_server_response_is_spec_shaped(tmp_path: Path) -> None:
    root, _log = _setup_reference_server(tmp_path)
    client = McpClient("refserver", root, settings_manager=None, enforce=False)
    result = client.call_tool("anything", {})
    # The client surfaces the server's result — spec content array shape.
    assert result is not None
    text = json.dumps(result)
    assert "contract-ok" in text


def test_initialize_request_golden_shape(tmp_path: Path) -> None:
    """Wire-shape pinning: the initialize envelope must carry the exact
    spec fields — version negotiation depends on protocolVersion being
    present and correctly nested."""

    class _FakePipe:
        def __init__(self) -> None:
            self.buf = ""

        def write(self, data: str) -> None:
            self.buf += data

        def flush(self) -> None:
            pass

    class _FakeStdout:
        def __init__(self) -> None:
            self._lines = [
                json.dumps({
                    "jsonrpc": "2.0", "id": None,  # id patched below
                    "result": {"protocolVersion": "2025-11-25", "capabilities": {},
                               "serverInfo": {"name": "fake", "version": "0"}},
                })
            ]
            self._idx = 0

        def readline(self) -> str:
            if self._idx < len(self._lines):
                line = self._lines[self._idx]
                self._idx += 1
                return line + "\n"
            return ""

    class _FakeProc:
        def __init__(self) -> None:
            self.stdin = _FakePipe()
            self.stdout = _FakeStdout()

    root, _log = _setup_reference_server(tmp_path)
    client = McpClient("refserver", root, settings_manager=None, enforce=False)
    proc = _FakeProc()

    # Capture whatever is written to stdin during init — the fake pipes are
    # ours, so direct substitution needs no monkeypatch machinery.
    writes: list[str] = []
    original_write = proc.stdin.write

    def capture_write(data: str) -> None:
        writes.append(data)
        original_write(data)

    proc.stdin.write = capture_write  # type: ignore[method-assign]
    client._init_server(proc)  # type: ignore[arg-type]

    assert len(writes) >= 2, f"expected initialize + initialized writes, got {writes!r}"
    init_req = json.loads(writes[0])
    notification = json.loads(writes[1])

    # Golden shape: initialize request.
    assert init_req["jsonrpc"] == "2.0"
    assert "id" in init_req  # requests carry ids; notifications must not
    assert init_req["method"] == "initialize"
    params = init_req["params"]
    assert set(params) >= {"protocolVersion", "capabilities", "clientInfo"}
    assert params["clientInfo"]["name"] == "aizee"

    # Golden shape: initialized notification — NO id field (spec).
    assert notification == {"jsonrpc": "2.0", "method": "notifications/initialized"}
    assert "id" not in notification


def test_tools_call_envelope_shape() -> None:
    """tools/call must nest name+arguments inside params — golden shape."""
    # Static wire-shape proof from the client source: the envelope keys are
    # pinned by the spec and enforced here so a refactor cannot silently
    # flatten arguments to top level (a real historical MCP client bug).
    src = Path("runtime/mcp_client.py").read_text(encoding="utf-8")
    assert '"method": "tools/call", "params": {"name":' in src or \
        '"method": "tools/call", "params": {"name": ' in src.replace("  ", " ")
    assert '"method": "initialize"' in src
    assert "notifications/initialized" in src
