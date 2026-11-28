"""Gitignore-aware filtering for shipped/discovered artifacts.

Content that git ignores is local-only by definition: it cannot exist on a
fresh clone, so versioned artifacts (``skill-index.json``,
``skills-lock.json``, ``runtime/_osroot.tar.gz``) must cover exactly what
git covers. Ignored content stays fully usable by live discovery
(``aizee find`` scans the working tree) — it just never leaks into
committed outputs or release bundles.

``ignored_paths`` batch-queries ``git check-ignore --stdin``, the same
mechanism ``scripts/build_media_packs.py`` uses for the media-light policy.
It fails OPEN: outside a work tree, without a git binary, or on any git
error it returns an empty set, preserving include-everything behavior.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterable
from pathlib import Path


def ignored_paths(root: Path, paths: Iterable[Path]) -> set[Path]:
    """Return the subset of ``paths`` that git ignores.

    ``root`` is the repository/work-tree root the paths are relative to.
    Only paths inside ``root`` can be checked — anything else is treated
    as not ignored. Returned paths are the original inputs (not resolved),
    so callers can compare with ``in`` against what they passed in.
    """
    root = Path(root)
    candidates: list[tuple[Path, str]] = []
    for p in paths:
        orig = Path(p)
        p_abs = orig if orig.is_absolute() else root / orig
        try:
            rel = p_abs.relative_to(root).as_posix()
        except ValueError:
            continue
        candidates.append((orig, rel))
    if not candidates or shutil.which("git") is None:
        return set()
    proc = subprocess.run(
        ["git", "check-ignore", "--stdin"],
        input=("\n".join(rel for _, rel in candidates) + "\n").encode("utf-8"),
        capture_output=True,
        cwd=root,
    )
    # exit 0 = at least one path ignored, 1 = none ignored; anything else
    # (128 = not a repo, git missing mid-flight) means "cannot determine".
    if proc.returncode not in (0, 1):
        return set()
    ignored_rels = {
        line.strip()
        for line in proc.stdout.decode("utf-8", errors="replace").splitlines()
        if line.strip()
    }
    return {p for p, rel in candidates if rel in ignored_rels}
