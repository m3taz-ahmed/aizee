"""Tests for runtime/local_hostname.py — managed aizee hosts-file governance.

Covers the pure text machinery (marker scanning, entry parsing, render
functions) and the file-level wrappers (in-place writes, permission
paths) targeting 100% branch coverage of the module.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

import runtime.local_hostname as lh
from runtime.local_hostname import (
    BEGIN_MARKER,
    DASHBOARD_PORT,
    END_MARKER,
    HOSTNAME,
    LOOPBACK_IP,
    HostsInspection,
    HostsStateError,
    HostsWriteResult,
    default_hosts_path,
    inspect_hosts_file,
    inspect_hosts_text,
    install_hosts_file,
    remove_hosts_file,
    render_install_text,
    render_remove_text,
)

BLOCK_LF = (
    f"{BEGIN_MARKER}\n"
    "# aiZee local dashboard - http://aizee:19265/\n"
    f"{LOOPBACK_IP} {HOSTNAME}\n"
    f"{END_MARKER}\n"
)


def _crlf(text: str) -> str:
    return text.replace("\n", "\r\n")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


class TestConstants:
    def test_exact_values(self):
        assert HOSTNAME == "aizee"
        assert LOOPBACK_IP == "127.0.0.1"
        assert DASHBOARD_PORT == 19265
        assert BEGIN_MARKER == "# >>> aizee local dashboard >>>"
        assert END_MARKER == "# <<< aizee local dashboard <<<"


# ---------------------------------------------------------------------------
# default_hosts_path
# ---------------------------------------------------------------------------


class TestDefaultHostsPath:
    def test_nt_with_systemroot(self, monkeypatch):
        monkeypatch.setenv("SYSTEMROOT", r"D:\WinNT")
        assert default_hosts_path("nt") == Path(r"D:\WinNT") / "System32" / "drivers" / "etc" / "hosts"

    def test_nt_without_systemroot(self, monkeypatch):
        monkeypatch.delenv("SYSTEMROOT", raising=False)
        assert default_hosts_path("nt") == Path(r"C:\Windows") / "System32" / "drivers" / "etc" / "hosts"

    def test_posix(self):
        assert default_hosts_path("posix") == Path("/etc/hosts")

    def test_none_uses_os_name(self):
        expected = "nt" if os.name == "nt" else "posix"
        assert default_hosts_path(None) == default_hosts_path(expected)

    def test_unsupported_system_raises(self):
        with pytest.raises(ValueError, match="unsupported system"):
            default_hosts_path("java")


# ---------------------------------------------------------------------------
# Line splitting internals
# ---------------------------------------------------------------------------


class TestSplitLines:
    def test_lf(self):
        assert lh._split_lines("a\nb\n") == ["a\n", "b\n"]

    def test_crlf(self):
        assert lh._split_lines("a\r\nb\r\n") == ["a\r\n", "b\r\n"]

    def test_trailing_segment_without_terminator(self):
        assert lh._split_lines("a\nb") == ["a\n", "b"]

    def test_empty(self):
        assert lh._split_lines("") == []

    def test_lone_cr_is_not_a_line_break(self):
        assert lh._split_lines("a\rb\n") == ["a\rb\n"]

    def test_cr_at_end_of_text(self):
        assert lh._split_lines("ab\r") == ["ab\r"]

    def test_strip_terminator_variants(self):
        assert lh._strip_terminator("x\r\n") == "x"
        assert lh._strip_terminator("x\n") == "x"
        assert lh._strip_terminator("x") == "x"


# ---------------------------------------------------------------------------
# Marker scanning
# ---------------------------------------------------------------------------


class TestScanMarkers:
    def test_valid_pair(self):
        lines = [f"{BEGIN_MARKER}\n", "x\n", f"{END_MARKER}\n"]
        blocks, ambiguous = lh._scan_markers(lines)
        assert blocks == [(0, 2)]
        assert ambiguous == []

    def test_orphan_end(self):
        blocks, ambiguous = lh._scan_markers([f"{END_MARKER}\n"])
        assert blocks == []
        assert ambiguous == [(0, 0)]

    def test_unterminated_begin(self):
        lines = [f"{BEGIN_MARKER}\n", "content\n", "more\n"]
        blocks, ambiguous = lh._scan_markers(lines)
        assert blocks == []
        assert ambiguous == [(0, 2)]

    def test_nested_begin_marks_everything_to_eof(self):
        lines = [f"{BEGIN_MARKER}\n", f"{BEGIN_MARKER}\n", f"{END_MARKER}\n", "tail\n"]
        blocks, ambiguous = lh._scan_markers(lines)
        assert blocks == []
        assert ambiguous == [(0, 3)]

    def test_markers_with_surrounding_whitespace(self):
        lines = [f"  {BEGIN_MARKER}  \n", "x\n", f"\t{END_MARKER}\t\n"]
        blocks, _ambiguous = lh._scan_markers(lines)
        assert blocks == [(0, 2)]

    def test_similar_but_inexact_lines_are_not_markers(self):
        lines = ["# >>> aizee local dashboard >>\n", f"# {END_MARKER}\n"]
        blocks, ambiguous = lh._scan_markers(lines)
        assert blocks == []
        assert ambiguous == []


# ---------------------------------------------------------------------------
# Entry parsing
# ---------------------------------------------------------------------------


class TestParseEntry:
    def test_valid_entry(self):
        assert lh._parse_entry("127.0.0.1 localhost aizee") == ("127.0.0.1", ["localhost", "aizee"])

    def test_inline_comment_cut(self):
        assert lh._parse_entry("127.0.0.1 aizee # mine") == ("127.0.0.1", ["aizee"])

    def test_comment_glued_to_alias(self):
        assert lh._parse_entry("127.0.0.1 aizee#x") == ("127.0.0.1", ["aizee"])

    def test_comment_only_line(self):
        assert lh._parse_entry("# just a comment") is None

    def test_blank_line(self):
        assert lh._parse_entry("   ") is None

    def test_single_token(self):
        assert lh._parse_entry("127.0.0.1") is None

    def test_non_ip_first_token(self):
        assert lh._parse_entry("hello aizee world") is None

    def test_leading_whitespace_entry(self):
        assert lh._parse_entry("   127.0.0.1\taizee") == ("127.0.0.1", ["aizee"])

    def test_ipv6_entry(self):
        assert lh._parse_entry("::1 aizee") == ("::1", ["aizee"])


# ---------------------------------------------------------------------------
# inspect_hosts_text — state classification
# ---------------------------------------------------------------------------


class TestInspectStates:
    def test_empty_is_absent(self):
        i = inspect_hosts_text("")
        assert i.state == "absent"
        assert i.resolves is False
        assert i.managed_blocks == 0
        assert i.conflicts == ()
        assert "no aizee" in i.detail

    def test_typical_default_hosts_is_absent(self):
        i = inspect_hosts_text("127.0.0.1 localhost\n::1 localhost\n")
        assert i.state == "absent"

    def test_canonical_block_is_managed(self):
        i = inspect_hosts_text(BLOCK_LF)
        assert i.state == "managed"
        assert i.managed_blocks == 1
        assert i.managed_canonical is True
        assert i.resolves is True
        assert "managed" in i.detail

    def test_tampered_block_not_canonical(self):
        text = f"{BEGIN_MARKER}\n127.0.0.1 aizee\n{END_MARKER}\n"
        i = inspect_hosts_text(text)
        assert i.state == "managed"
        assert i.managed_canonical is False
        assert i.resolves is True  # still maps aizee to loopback

    def test_block_with_non_loopback_entry_not_resolving(self):
        text = f"{BEGIN_MARKER}\n10.1.2.3 aizee\n{END_MARKER}\n"
        i = inspect_hosts_text(text)
        assert i.state == "managed"
        assert i.resolves is False

    def test_multiple_blocks_counted(self):
        i = inspect_hosts_text(BLOCK_LF + "x\n" + BLOCK_LF)
        assert i.state == "managed"
        assert i.managed_blocks == 2
        assert i.managed_canonical is False

    def test_external_loopback_single_alias(self):
        i = inspect_hosts_text("127.0.0.1 aizee\n")
        assert i.state == "external-loopback"
        assert i.unmanaged_loopback is True
        assert i.resolves is True
        assert "unmanaged" in i.detail

    def test_external_loopback_multi_alias(self):
        i = inspect_hosts_text("127.0.0.1 localhost aizee other\n")
        assert i.state == "external-loopback"

    def test_case_insensitive_matching(self):
        assert inspect_hosts_text("127.0.0.1 AIZEE\n").state == "external-loopback"
        assert inspect_hosts_text("10.0.0.1 Aizee\n").state == "conflict"

    def test_conflict(self):
        i = inspect_hosts_text("192.168.1.10 aizee\n")
        assert i.state == "conflict"
        assert i.conflicts == ("192.168.1.10",)
        assert "192.168.1.10" in i.detail

    def test_conflict_dedupes_repeat_ips(self):
        i = inspect_hosts_text("10.0.0.1 aizee\n10.0.0.1 aizee\n10.0.0.2 aizee\n")
        assert i.conflicts == ("10.0.0.1", "10.0.0.2")

    def test_ipv6_loopback_is_conflict_per_strict_spec(self):
        assert inspect_hosts_text("::1 aizee\n").state == "conflict"

    def test_non_exact_ipv4_loopback_is_conflict(self):
        assert inspect_hosts_text("127.0.0.2 aizee\n").state == "conflict"

    def test_trailing_dot_alias_ignored(self):
        assert inspect_hosts_text("10.0.0.1 aizee.\n").state == "absent"

    def test_conflict_beats_managed(self):
        i = inspect_hosts_text("10.0.0.1 aizee\n" + BLOCK_LF)
        assert i.state == "conflict"
        assert i.managed_blocks == 1

    def test_loopback_plus_managed_is_managed(self):
        i = inspect_hosts_text("127.0.0.1 aizee\n" + BLOCK_LF)
        assert i.state == "managed"
        assert i.unmanaged_loopback is True

    def test_orphan_end_is_malformed(self):
        i = inspect_hosts_text(f"{END_MARKER}\n127.0.0.1 localhost\n")
        assert i.state == "malformed"
        assert i.malformed is True
        assert "malformed" in i.detail

    def test_unterminated_begin_is_malformed(self):
        i = inspect_hosts_text(f"{BEGIN_MARKER}\n127.0.0.1 aizee\n")
        assert i.state == "malformed"
        assert i.managed_blocks == 0

    def test_nested_begin_is_malformed(self):
        text = f"{BEGIN_MARKER}\n{BEGIN_MARKER}\n{END_MARKER}\n"
        assert inspect_hosts_text(text).state == "malformed"

    def test_malformed_beats_conflict(self):
        text = f"{END_MARKER}\n10.0.0.1 aizee\n"
        assert inspect_hosts_text(text).state == "malformed"

    def test_entries_in_ambiguous_region_not_classified(self):
        # The aizee entry after an unterminated BEGIN must not count as a
        # conflict or as loopback evidence — the region is untrustworthy.
        text = f"{BEGIN_MARKER}\n10.0.0.1 aizee\n127.0.0.1 aizee\n"
        i = inspect_hosts_text(text)
        assert i.state == "malformed"
        assert i.conflicts == ()
        assert i.resolves is False

    def test_malformed_with_valid_block_counts_block(self):
        text = f"{END_MARKER}\n" + BLOCK_LF
        i = inspect_hosts_text(text)
        assert i.state == "malformed"
        assert i.managed_blocks == 1

    def test_crlf_canonical_detection(self):
        i = inspect_hosts_text(_crlf(BLOCK_LF))
        assert i.state == "managed"
        assert i.managed_canonical is True

    def test_mixed_newlines_not_canonical(self):
        # LF block in a CRLF file is managed but not canonical — the
        # installer will rewrite it with the file's newline style.
        text = "127.0.0.1 localhost\r\n" + BLOCK_LF
        i = inspect_hosts_text(text)
        assert i.state == "managed"
        assert i.managed_canonical is False

    def test_garbage_lines_ignored(self):
        i = inspect_hosts_text("this is not a hosts entry aizee\n")
        assert i.state == "absent"


# ---------------------------------------------------------------------------
# render_install_text
# ---------------------------------------------------------------------------


class TestRenderInstall:
    def test_empty_text_appends_block(self):
        new, changed = render_install_text("")
        assert changed is True
        assert new == BLOCK_LF

    def test_idempotent(self):
        first, _ = render_install_text("")
        second, changed = render_install_text(first)
        assert changed is False
        assert second == first

    def test_preserves_existing_content(self):
        base = "# comment\n127.0.0.1 localhost\n"
        new, changed = render_install_text(base)
        assert changed is True
        assert new.startswith(base)
        assert inspect_hosts_text(new).state == "managed"

    def test_unterminated_last_line_gets_newline(self):
        new, _ = render_install_text("127.0.0.1 localhost")
        assert new.startswith("127.0.0.1 localhost\n" + BEGIN_MARKER)

    def test_terminated_last_line_not_doubled(self):
        new, _ = render_install_text("127.0.0.1 localhost\n")
        assert "localhost\n\n" not in new
        assert new.startswith("127.0.0.1 localhost\n" + BEGIN_MARKER)

    def test_crlf_file_uses_crlf_block(self):
        new, _ = render_install_text("127.0.0.1 localhost\r\n")
        assert "\r\n" + BEGIN_MARKER + "\r\n" in new or new.endswith(END_MARKER + "\r\n")
        assert END_MARKER + "\r\n" in new
        # And idempotent in CRLF too.
        again, changed = render_install_text(new)
        assert changed is False
        assert again == new

    def test_default_newline_param_used_for_empty_text(self):
        new, _ = render_install_text("", default_newline="\r\n")
        assert new == _crlf(BLOCK_LF)

    def test_canonicalizes_tampered_block(self):
        tampered = f"{BEGIN_MARKER}\n999.999.999.999 nothing\n{END_MARKER}\n"
        new, changed = render_install_text(tampered)
        assert changed is True
        assert new == BLOCK_LF
        assert inspect_hosts_text(new).managed_canonical is True

    def test_collapses_multiple_blocks_at_first_position(self):
        text = "8.8.8.8 dns\n" + BLOCK_LF + "1.1.1.1 one\n" + BLOCK_LF + "9.9.9.9 tail\n"
        new, changed = render_install_text(text)
        assert changed is True
        i = inspect_hosts_text(new)
        assert i.managed_blocks == 1
        assert i.managed_canonical is True
        assert "8.8.8.8 dns" in new and "1.1.1.1 one" in new and "9.9.9.9 tail" in new
        # Canonical block sits where the first block was: after dns, before one.
        assert new.index("8.8.8.8") < new.index(BEGIN_MARKER) < new.index("1.1.1.1")

    def test_block_replacement_keeps_trailing_content(self):
        text = BLOCK_LF + "7.7.7.7 seven\n"
        new, changed = render_install_text(text)
        # Block already canonical and single — no change.
        assert changed is False
        assert new == text

    def test_raises_on_conflict(self):
        with pytest.raises(HostsStateError) as excinfo:
            render_install_text("10.0.0.1 aizee\n")
        assert excinfo.value.state == "conflict"
        assert excinfo.value.error_code == "HOSTS_STATE_ERROR"

    def test_raises_on_malformed(self):
        with pytest.raises(HostsStateError) as excinfo:
            render_install_text(f"{END_MARKER}\n")
        assert excinfo.value.state == "malformed"

    def test_raises_on_external_loopback(self):
        with pytest.raises(HostsStateError) as excinfo:
            render_install_text("127.0.0.1 aizee\n")
        assert excinfo.value.state == "external-loopback"

    def test_no_raise_when_managed_block_plus_user_loopback(self):
        # Canonicalizing an existing block never claims new ownership.
        text = "127.0.0.1 aizee\n" + BLOCK_LF
        new, changed = render_install_text(text)
        assert changed is False
        assert "127.0.0.1 aizee\n" in new


# ---------------------------------------------------------------------------
# render_remove_text
# ---------------------------------------------------------------------------


class TestRenderRemove:
    def test_removes_block(self):
        text = "127.0.0.1 localhost\n" + BLOCK_LF + "8.8.8.8 dns\n"
        new, changed = render_remove_text(text)
        assert changed is True
        assert new == "127.0.0.1 localhost\n8.8.8.8 dns\n"

    def test_no_blocks_unchanged(self):
        text = "127.0.0.1 localhost\n"
        new, changed = render_remove_text(text)
        assert changed is False
        assert new == text

    def test_removes_multiple_blocks(self):
        text = BLOCK_LF + "x\n" + BLOCK_LF
        new, changed = render_remove_text(text)
        assert changed is True
        assert new == "x\n"

    def test_preserves_malformed_content(self):
        text = f"{END_MARKER}\n" + BLOCK_LF
        new, changed = render_remove_text(text)
        assert changed is True
        assert new == f"{END_MARKER}\n"

    def test_preserves_unterminated_begin_region(self):
        text = BLOCK_LF + f"{BEGIN_MARKER}\nunknown trailing content\n"
        new, changed = render_remove_text(text)
        assert changed is True
        assert new == f"{BEGIN_MARKER}\nunknown trailing content\n"

    def test_preserves_unmanaged_aizee_entries(self):
        text = "127.0.0.1 aizee\n" + BLOCK_LF
        new, _ = render_remove_text(text)
        assert new == "127.0.0.1 aizee\n"

    def test_crlf_lines_preserved(self):
        text = _crlf("127.0.0.1 localhost\n") + _crlf(BLOCK_LF)
        new, _ = render_remove_text(text)
        assert new == "127.0.0.1 localhost\r\n"


# ---------------------------------------------------------------------------
# inspect_hosts_file
# ---------------------------------------------------------------------------


class TestInspectHostsFile:
    def test_missing_file(self, tmp_path):
        i = inspect_hosts_file(tmp_path / "nope")
        assert i.state == "absent"
        assert i.exists is False
        assert "not present" in i.detail

    def test_existing_file(self, tmp_path):
        p = tmp_path / "hosts"
        p.write_text(BLOCK_LF, encoding="utf-8")
        i = inspect_hosts_file(p)
        assert i.state == "managed"
        assert i.exists is True

    def test_non_utf8_bytes_do_not_crash(self, tmp_path):
        p = tmp_path / "hosts"
        p.write_bytes(b"\xff\xfe legacy\n" + BLOCK_LF.encode("utf-8"))
        i = inspect_hosts_file(p)
        assert i.state == "managed"

    def test_permission_error_maps_to_state(self, tmp_path, monkeypatch):
        def _denied(self, *a, **k):
            raise PermissionError("denied")

        monkeypatch.setattr(Path, "read_bytes", _denied)
        i = inspect_hosts_file(tmp_path / "hosts")
        assert i.state == "permission-denied"

    def test_generic_oserror_maps_to_error(self, tmp_path, monkeypatch):
        def _boom(self, *a, **k):
            raise OSError("io weirdness")

        monkeypatch.setattr(Path, "read_bytes", _boom)
        i = inspect_hosts_file(tmp_path / "hosts")
        assert i.state == "error"
        assert "io weirdness" in i.detail


# ---------------------------------------------------------------------------
# install_hosts_file
# ---------------------------------------------------------------------------


class TestInstallHostsFile:
    def test_installs_into_existing_file(self, tmp_path):
        p = tmp_path / "hosts"
        p.write_text("127.0.0.1 localhost\n", encoding="utf-8")
        r = install_hosts_file(p)
        assert r.state == "managed"
        assert r.changed is True
        assert r.path == p
        assert "installed" in r.detail
        assert inspect_hosts_file(p).managed_canonical is True

    def test_creates_missing_file(self, tmp_path):
        p = tmp_path / "hosts"
        r = install_hosts_file(p)
        assert r.state == "managed"
        assert r.changed is True
        assert p.read_text(encoding="utf-8") == BLOCK_LF

    def test_idempotent_no_write(self, tmp_path):
        p = tmp_path / "hosts"
        install_hosts_file(p)
        before = p.read_bytes()
        r = install_hosts_file(p)
        assert r.state == "managed"
        assert r.changed is False
        assert "already installed" in r.detail
        assert p.read_bytes() == before

    def test_conflict_refused_no_write(self, tmp_path):
        p = tmp_path / "hosts"
        original = "10.0.0.1 aizee\n"
        p.write_text(original, encoding="utf-8")
        r = install_hosts_file(p)
        assert r.state == "conflict"
        assert r.changed is False
        assert p.read_text(encoding="utf-8") == original

    def test_malformed_refused_no_write(self, tmp_path):
        p = tmp_path / "hosts"
        original = f"{END_MARKER}\n127.0.0.1 localhost\n"
        p.write_text(original, encoding="utf-8")
        r = install_hosts_file(p)
        assert r.state == "malformed"
        assert r.changed is False
        assert p.read_text(encoding="utf-8") == original

    def test_external_loopback_no_write_no_ownership(self, tmp_path):
        p = tmp_path / "hosts"
        original = "127.0.0.1 aizee\n"
        p.write_text(original, encoding="utf-8")
        r = install_hosts_file(p)
        assert r.state == "external-loopback"
        assert r.changed is False
        assert "not claimed" in r.detail
        assert p.read_text(encoding="utf-8") == original

    def test_read_permission_denied(self, tmp_path, monkeypatch):
        def _denied(self, *a, **k):
            raise PermissionError("denied")

        monkeypatch.setattr(Path, "read_bytes", _denied)
        r = install_hosts_file(tmp_path / "hosts")
        assert r.state == "permission-denied"
        assert r.changed is False

    def test_read_generic_error(self, tmp_path, monkeypatch):
        def _boom(self, *a, **k):
            raise OSError("weird")

        monkeypatch.setattr(Path, "read_bytes", _boom)
        r = install_hosts_file(tmp_path / "hosts")
        assert r.state == "error"

    def test_write_permission_denied(self, tmp_path, monkeypatch):
        p = tmp_path / "hosts"
        p.write_text("127.0.0.1 localhost\n", encoding="utf-8")

        def _denied(*a, **k):
            raise PermissionError("denied")

        monkeypatch.setattr(lh, "open", _denied, raising=False)
        r = install_hosts_file(p)
        assert r.state == "permission-denied"
        assert r.changed is False
        assert "failed to write" in r.detail

    def test_write_create_permission_denied(self, tmp_path, monkeypatch):
        p = tmp_path / "missing-hosts"  # does not exist -> create branch

        def _denied(*a, **k):
            raise PermissionError("denied")

        monkeypatch.setattr(lh, "open", _denied, raising=False)
        r = install_hosts_file(p)
        assert r.state == "permission-denied"

    def test_write_generic_error(self, tmp_path, monkeypatch):
        p = tmp_path / "hosts"
        p.write_text("127.0.0.1 localhost\n", encoding="utf-8")

        def _boom(*a, **k):
            raise OSError("disk gone")

        monkeypatch.setattr(lh, "open", _boom, raising=False)
        r = install_hosts_file(p)
        assert r.state == "error"

    def test_preserves_legacy_non_utf8_bytes(self, tmp_path):
        p = tmp_path / "hosts"
        p.write_bytes(b"\xff\xfe legacy comment\n127.0.0.1 localhost\n")
        r = install_hosts_file(p)
        assert r.state == "managed"
        raw = p.read_bytes()
        assert raw.startswith(b"\xff\xfe legacy comment\n")

    def test_in_place_write_preserves_file_identity(self, tmp_path):
        p = tmp_path / "hosts"
        p.write_text("127.0.0.1 localhost\n", encoding="utf-8")
        inode_before = os.stat(p).st_ino
        install_hosts_file(p)
        assert os.stat(p).st_ino == inode_before

    def test_result_types(self, tmp_path):
        r = install_hosts_file(tmp_path / "hosts")
        assert isinstance(r, HostsWriteResult)
        i = inspect_hosts_file(tmp_path / "hosts")
        assert isinstance(i, HostsInspection)


# ---------------------------------------------------------------------------
# remove_hosts_file
# ---------------------------------------------------------------------------


class TestRemoveHostsFile:
    def test_removes_installed_block(self, tmp_path):
        p = tmp_path / "hosts"
        p.write_text("127.0.0.1 localhost\n", encoding="utf-8")
        install_hosts_file(p)
        r = remove_hosts_file(p)
        assert r.state == "absent"
        assert r.changed is True
        assert "removed" in r.detail
        assert p.read_text(encoding="utf-8") == "127.0.0.1 localhost\n"

    def test_missing_file_is_absent_noop(self, tmp_path):
        r = remove_hosts_file(tmp_path / "nope")
        assert r.state == "absent"
        assert r.changed is False
        assert "nothing to remove" in r.detail

    def test_external_loopback_passthrough(self, tmp_path):
        p = tmp_path / "hosts"
        original = "127.0.0.1 aizee\n"
        p.write_text(original, encoding="utf-8")
        r = remove_hosts_file(p)
        assert r.state == "external-loopback"
        assert r.changed is False
        assert p.read_text(encoding="utf-8") == original

    def test_conflict_entries_never_touched(self, tmp_path):
        p = tmp_path / "hosts"
        original = "10.0.0.1 aizee\n"
        p.write_text(original + BLOCK_LF, encoding="utf-8")
        r = remove_hosts_file(p)
        assert r.changed is True
        assert r.state == "conflict"  # user's conflict entry remains, untouched
        assert p.read_text(encoding="utf-8") == original

    def test_malformed_only_noop(self, tmp_path):
        p = tmp_path / "hosts"
        original = f"{END_MARKER}\n127.0.0.1 localhost\n"
        p.write_text(original, encoding="utf-8")
        r = remove_hosts_file(p)
        assert r.state == "malformed"
        assert r.changed is False
        assert "left untouched" in r.detail
        assert p.read_text(encoding="utf-8") == original

    def test_removes_valid_block_but_keeps_malformed(self, tmp_path):
        p = tmp_path / "hosts"
        malformed_tail = f"{BEGIN_MARKER}\nambiguous user content\n"
        p.write_text(BLOCK_LF + malformed_tail, encoding="utf-8")
        r = remove_hosts_file(p)
        assert r.changed is True
        assert r.state == "malformed"
        assert "malformed marker content remains" in r.detail
        assert p.read_text(encoding="utf-8") == malformed_tail

    def test_post_state_external_loopback(self, tmp_path):
        p = tmp_path / "hosts"
        p.write_text("127.0.0.1 aizee\n" + BLOCK_LF, encoding="utf-8")
        r = remove_hosts_file(p)
        assert r.state == "external-loopback"
        assert r.changed is True
        assert p.read_text(encoding="utf-8") == "127.0.0.1 aizee\n"

    def test_read_permission_denied(self, tmp_path, monkeypatch):
        def _denied(self, *a, **k):
            raise PermissionError("denied")

        monkeypatch.setattr(Path, "read_bytes", _denied)
        r = remove_hosts_file(tmp_path / "hosts")
        assert r.state == "permission-denied"

    def test_read_generic_error(self, tmp_path, monkeypatch):
        def _boom(self, *a, **k):
            raise OSError("weird")

        monkeypatch.setattr(Path, "read_bytes", _boom)
        r = remove_hosts_file(tmp_path / "hosts")
        assert r.state == "error"

    def test_write_permission_denied(self, tmp_path, monkeypatch):
        p = tmp_path / "hosts"
        p.write_text(BLOCK_LF, encoding="utf-8")

        def _denied(*a, **k):
            raise PermissionError("denied")

        monkeypatch.setattr(lh, "open", _denied, raising=False)
        r = remove_hosts_file(p)
        assert r.state == "permission-denied"
        assert r.changed is False

    def test_write_generic_error(self, tmp_path, monkeypatch):
        p = tmp_path / "hosts"
        p.write_text(BLOCK_LF, encoding="utf-8")

        def _boom(*a, **k):
            raise OSError("disk gone")

        monkeypatch.setattr(lh, "open", _boom, raising=False)
        r = remove_hosts_file(p)
        assert r.state == "error"


# ---------------------------------------------------------------------------
# Internal write helper edge branches
# ---------------------------------------------------------------------------


class TestWriteHostsBytes:
    def test_truncate_shrinks_existing_file(self, tmp_path):
        p = tmp_path / "hosts"
        p.write_bytes(b"x" * 100)
        err = lh._write_hosts_bytes(p, b"ab")
        assert err is None
        assert p.read_bytes() == b"ab"

    def test_creates_missing_file(self, tmp_path):
        p = tmp_path / "new-hosts"
        err = lh._write_hosts_bytes(p, b"abc")
        assert err is None
        assert p.read_bytes() == b"abc"

    def test_exists_but_vanishes_is_error_not_crash(self, tmp_path):
        # Missing parent directory makes even the create branch fail with
        # FileNotFoundError (an OSError) — reported, never raised.
        p = tmp_path / "no-such-dir" / "hosts"
        err = lh._write_hosts_bytes(p, b"abc")
        assert err == "error"


# ---------------------------------------------------------------------------
# HostsStateError surface
# ---------------------------------------------------------------------------


class TestHostsStateError:
    def test_attributes(self):
        err = HostsStateError("conflict", "msg")
        assert err.state == "conflict"
        assert err.error_code == "HOSTS_STATE_ERROR"
        assert err.context["state"] == "conflict"
        assert "msg" in str(err)


@pytest.mark.skipif(sys.platform != "win32", reason="windows-only newline default")
class TestWindowsNewlineDefault:
    def test_install_uses_crlf_on_windows_for_new_file(self, tmp_path):
        p = tmp_path / "hosts"
        install_hosts_file(p)
        assert b"\r\n" in p.read_bytes()
