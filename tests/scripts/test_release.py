"""Tests for scripts/release.py release-gate command construction."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
_SPEC = importlib.util.spec_from_file_location("release", ROOT / "scripts" / "release.py")
assert _SPEC is not None and _SPEC.loader is not None
_release = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_release)


def test_full_test_command_pins_source_root() -> None:
    assert _release.full_test_command() == [
        sys.executable,
        "aizee_cli.py",
        "--root",
        ".",
        "test",
        "--full",
    ]


def test_release_gate_uses_pinned_test_command() -> None:
    source = (ROOT / "scripts" / "release.py").read_text(encoding="utf-8")
    assert "_run(full_test_command(), check=False)" in source


def test_bump_changelog_promotes_unreleased_heading(tmp_path: Path) -> None:
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(
        "# Changelog\n\n## [Unreleased]\n\n- wip entry\n\n## [6.17.0] - 2026-01-01 (old)\n\n- old\n",
        encoding="utf-8",
    )
    assert _release._bump_changelog(changelog, "6.17.1", "title", "2026-11-28", dry_run=False)
    text = changelog.read_text(encoding="utf-8")
    assert "## [6.17.1] - 2026-11-28 (title)" in text
    assert "## [Unreleased]" not in text
    assert "- wip entry" in text


def test_bump_changelog_ignores_inline_unreleased_mention(tmp_path: Path) -> None:
    """A historical bullet quoting `## [Unreleased]` inline must not be rewritten."""
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(
        "# Changelog\n\n## [6.17.0] - 2026-01-01 (old)\n\n"
        "- `scripts/release.py`: `## [Unreleased]` section is promoted on bump.\n",
        encoding="utf-8",
    )
    assert _release._bump_changelog(changelog, "6.17.1", "title", "2026-11-28", dry_run=False)
    text = changelog.read_text(encoding="utf-8")
    assert "`## [Unreleased]` section is promoted" in text
    assert text.index("## [6.17.1]") < text.index("## [6.17.0]")


def test_bump_changelog_inserts_section_on_crlf_file(tmp_path: Path) -> None:
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_bytes(b"# Changelog\r\n\r\n## [6.17.0] - 2026-01-01 (old)\r\n")
    assert _release._bump_changelog(changelog, "6.17.1", "title", "2026-11-28", dry_run=False)
    text = changelog.read_text(encoding="utf-8")
    assert "## [6.17.1] - 2026-11-28 (title)" in text
    assert text.index("## [6.17.1]") < text.index("## [6.17.0]")


def test_bump_changelog_ignores_historical_unreleased_after_versions(tmp_path: Path) -> None:
    """A legacy historical `## [Unreleased]` section must not steal the new release heading."""
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(
        "# Changelog\n\n## [6.17.0] - 2026-01-01 (old)\n\n- old\n\n"
        "## [Unreleased]\n\n- historical pre-release notes\n",
        encoding="utf-8",
    )
    assert _release._bump_changelog(changelog, "6.17.1", "title", "2026-11-28", dry_run=False)
    text = changelog.read_text(encoding="utf-8")
    assert text.index("## [6.17.1]") < text.index("## [6.17.0]")
    assert "\n## [Unreleased]\n" in text
    assert "- historical pre-release notes" in text
