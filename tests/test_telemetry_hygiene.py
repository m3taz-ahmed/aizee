"""Tests for telemetry hygiene (e2b adoption): redaction everywhere, bounded values.

The rules under test:
1. Credentials never reach any event sink in plaintext - audit AND telemetry.
2. Denied-action audit entries carry metadata only, never the request args
   (a rejected payload is hostile input by definition and must not be archived).
3. Bulk strings are length-bounded so one event cannot swamp the trail.
"""

from __future__ import annotations

import json

from runtime.audit import MAX_VALUE_CHARS, redact_sensitive
from runtime.telemetry import TelemetryCollector

# -- redact_sensitive unit matrix -----------------------------------------------


def test_sensitive_key_redacts_entire_value() -> None:
    out = redact_sensitive({"api_token": "abc123"}, key_name="")
    assert out["api_token"] == "[REDACTED]"


def test_nested_dict_and_list_recursion() -> None:
    payload = {"outer": {"password": "hunter2"}, "items": [{"secret_key": "x"}]}
    out = redact_sensitive(payload)
    assert out["outer"]["password"] == "[REDACTED]"
    assert out["items"][0]["secret_key"] == "[REDACTED]"


def test_secret_value_in_plain_string_redacted() -> None:
    out = redact_sensitive({"note": "use token=abc123xyz here"}, key_name="note")
    assert out["note"] == "[REDACTED]"


def test_innocent_words_not_redacted() -> None:
    out = redact_sensitive({"note": "the monkey eats bananas"}, key_name="note")
    assert out["note"] == "the monkey eats bananas"


def test_long_string_clipped_with_marker() -> None:
    big = "x" * (MAX_VALUE_CHARS + 500)
    out = redact_sensitive({"note": big}, key_name="note")
    assert len(out["note"]) < MAX_VALUE_CHARS + 100
    assert "truncated 500 chars" in out["note"]
    assert out["note"].startswith("x" * 100)


def test_short_string_not_clipped() -> None:
    exact = "y" * MAX_VALUE_CHARS
    out = redact_sensitive({"note": exact}, key_name="note")
    assert out["note"] == exact


def test_non_string_passthrough() -> None:
    assert redact_sensitive({"n": 42}, key_name="n") == {"n": 42}
    assert redact_sensitive(None) is None


# -- telemetry sink redaction -----------------------------------------------------


def test_telemetry_metadata_redacted(tmp_path) -> None:
    collector = TelemetryCollector(tmp_path)
    collector.record(
        "test", "action", "ok",
        metadata={"api_key": "sk-live-secret", "safe": "value"},
    )
    lines = (tmp_path / "state" / "telemetry.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    event = json.loads(lines[0])
    assert event["metadata"]["api_key"] == "[REDACTED]"
    assert event["metadata"]["safe"] == "value"
    assert "sk-live-secret" not in lines[0]


def test_telemetry_bulk_metadata_bounded(tmp_path) -> None:
    collector = TelemetryCollector(tmp_path)
    collector.record("test", "action", "ok", metadata={"blob": "z" * 5000})
    event = json.loads((tmp_path / "state" / "telemetry.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert len(event["metadata"]["blob"]) < MAX_VALUE_CHARS + 100


# -- audit sink clipping end-to-end -------------------------------------------------


def test_audit_entry_values_bounded(tmp_path) -> None:
    from runtime.audit import AuditLogger

    audit = AuditLogger(tmp_path)
    audit.log("test.event", {"payload": "q" * 5000})
    entry = json.loads((tmp_path / "state" / "audit.log").read_text(encoding="utf-8").splitlines()[0])
    assert len(entry["details"]["payload"]) < MAX_VALUE_CHARS + 100
    assert "truncated" in entry["details"]["payload"]


# -- denied-action invariant ----------------------------------------------------------


def test_denied_actions_never_log_args() -> None:
    # e2b's core rejected-request rule for the enforcement path: the audit
    # entry built by _deny must carry identifying metadata only. A payload
    # that was denied is precisely the content an attacker controls most.
    from runtime.enforcement import _deny

    class FakeAudit:
        def __init__(self) -> None:
            self.entries = []

        def log(self, event_type, details):
            self.entries.append((event_type, details))

    class FakeKernel:
        def __init__(self) -> None:
            self.audit = FakeAudit()

    kernel = FakeKernel()
    decision = _deny(kernel, "request", "srv", "tool", "rule-x", "bad", "gate")
    assert decision["ok"] is False
    assert len(kernel.audit.entries) == 1
    _, details = kernel.audit.entries[0]
    assert set(details.keys()) == {"server", "tool", "rule", "reason", "gate"}
    assert "args" not in details
    assert "payload" not in details
