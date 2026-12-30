"""Tests for runtime.pathnorm - case-aware path normalization."""

from __future__ import annotations

import sys

from runtime.pathnorm import (
    canonicalize_path,
    default_case_insensitive,
    is_windows_shaped,
    path_match,
    paths_equal,
    resolve_case_insensitive,
)

# -- is_windows_shaped -----------------------------------------------------


def test_shaped_extended_length() -> None:
    assert is_windows_shaped("\\\\?\\C:\\x") is True


def test_shaped_drive_backslash() -> None:
    assert is_windows_shaped("C:\\x") is True


def test_shaped_drive_forward_slash() -> None:
    assert is_windows_shaped("d:/x") is True


def test_shaped_unc_backslash() -> None:
    assert is_windows_shaped("\\\\server\\share") is True


def test_shaped_unc_forward() -> None:
    assert is_windows_shaped("//server/share") is True


def test_drive_relative_not_shaped() -> None:
    # "C:x" is relative to the per-drive cwd, not a rooted volume path.
    assert is_windows_shaped("C:x") is False


def test_posix_rooted_not_shaped() -> None:
    assert is_windows_shaped("/etc/passwd") is False


def test_relative_not_shaped() -> None:
    assert is_windows_shaped("src/main.py") is False


def test_unc_extended_not_double_counted() -> None:
    # \\?\ must hit the extended branch, never the plain UNC branch.
    assert is_windows_shaped("\\\\?\\UNC\\server\\share") is True


# -- default_case_insensitive ----------------------------------------------


def test_platform_default_win32(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    assert default_case_insensitive() is True


def test_platform_default_darwin(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    assert default_case_insensitive() is True


def test_platform_default_linux(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert default_case_insensitive() is False


# -- resolve_case_insensitive ----------------------------------------------


def test_resolve_explicit_true_wins_on_posix() -> None:
    assert resolve_case_insensitive("/etc/x", insensitive=True) is True


def test_resolve_explicit_false_wins_on_windows_shape() -> None:
    assert resolve_case_insensitive("C:\\x", insensitive=False) is False


def test_resolve_shaped_defaults_true() -> None:
    assert resolve_case_insensitive("//server/share") is True


def test_resolve_unshaped_falls_to_host(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert resolve_case_insensitive("rel/path") is False


# -- canonicalize_path ------------------------------------------------------


def test_canonicalize_empty() -> None:
    assert canonicalize_path("") == ""


def test_canonicalize_strips_extended_prefix() -> None:
    assert canonicalize_path("\\\\?\\C:\\X", insensitive=False) == "C:/X"


def test_canonicalize_backslashes_to_forward() -> None:
    assert canonicalize_path("a\\b\\c", insensitive=False) == "a/b/c"


def test_canonicalize_collapses_duplicate_separators() -> None:
    assert canonicalize_path("a//b///c", insensitive=False) == "a/b/c"


def test_canonicalize_strips_trailing_separator() -> None:
    assert canonicalize_path("a/b/", insensitive=False) == "a/b"


def test_canonicalize_preserves_root() -> None:
    assert canonicalize_path("/", insensitive=False) == "/"


def test_canonicalize_folds_case_when_insensitive() -> None:
    assert canonicalize_path("SRC/Secret/X", insensitive=True) == "src/secret/x"


def test_canonicalize_preserves_case_when_sensitive() -> None:
    assert canonicalize_path("SRC/Secret/X", insensitive=False) == "SRC/Secret/X"


def test_canonicalize_windows_shape_auto_folds(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert canonicalize_path("C:\\Foo\\BAR") == "c:/foo/bar"


def test_canonicalize_posix_shape_auto_preserves(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert canonicalize_path("/Etc/Passwd") == "/Etc/Passwd"


# -- paths_equal ------------------------------------------------------------


def test_equal_windows_mixed_case_and_separators() -> None:
    assert paths_equal("C:\\A\\b", "c:/a/B") is True


def test_unequal_paths() -> None:
    assert paths_equal("C:\\a", "C:\\b") is False


def test_equal_posix_case_sensitive(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert paths_equal("/etc/X", "/etc/x") is False


def test_equal_explicit_override_true() -> None:
    assert paths_equal("/A", "/a", insensitive=True) is True


def test_equal_explicit_override_false_on_windows_shape() -> None:
    assert paths_equal("C:\\A", "c:\\a", insensitive=False) is False


def test_equal_unc_both_shapes() -> None:
    assert paths_equal("//Server/Share", "//server/share") is True


def test_equal_one_shaped_triggers_insensitive(monkeypatch) -> None:
    # Only one side shaped is enough: equality across volume kinds is
    # meaningless unless case folds for both.
    monkeypatch.setattr(sys, "platform", "linux")
    assert paths_equal("C:\\Foo", "c:/foo") is True


def test_equal_trailing_separator_normalized() -> None:
    assert paths_equal("C:\\a\\", "C:/a") is True


# -- path_match -------------------------------------------------------------


def test_match_empty_pattern() -> None:
    assert path_match("", "x") is False


def test_match_empty_path() -> None:
    assert path_match("x", "") is False


def test_match_windows_case_and_separator() -> None:
    assert path_match("src/secret/*", "SRC\\secret\\x", insensitive=True) is True


def test_match_posix_case_sensitive() -> None:
    assert path_match("src/*", "SRC/x", insensitive=False) is False


def test_match_posix_exact_case() -> None:
    assert path_match("src/*", "src/x", insensitive=False) is True


def test_match_windows_shaped_auto(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert path_match("C:/secret/*", "c:\\secret\\x") is True


def test_match_shaped_pattern_triggers_insensitive(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert path_match("C:\\secret\\*", "c:/secret/x") is True


def test_match_unshaped_uses_host_default_linux(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert path_match("src/*", "SRC/x") is False


def test_match_unshaped_uses_host_default_win32(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    assert path_match("src/*", "SRC/x") is True


def test_match_question_mark() -> None:
    assert path_match("src/?.py", "src/x.py", insensitive=False) is True


def test_match_char_class_folds() -> None:
    assert path_match("src/[A-Z].py", "src/b.py", insensitive=True) is True


def test_match_star_crosses_separators() -> None:
    # Historical aiZee fnmatch semantics: '*' crosses '/'.
    assert path_match("secret/*", "secret/a/b/c", insensitive=False) is True


def test_match_no_match() -> None:
    assert path_match("secret/*", "public/x", insensitive=False) is False
