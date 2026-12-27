#!/usr/bin/env python3
"""Working-tree snapshots as git tree ids — content, not commits.

Ported from 100x ``lib/proof.mjs``: the snapshot is made in a copy of the
index with an object folder of its own, so the owner's index and object
store stay as they are. Commits do not change it, only content does.
``None`` when git cannot say — callers must degrade honestly, because
without a tree there is no staleness detection.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

_logger = logging.getLogger(__name__)

GIT_TIMEOUT_S = 60
STATE_DIR = ".task"


def _git(root: Path, args: list[str], env_extra: dict[str, str] | None = None) -> str | None:
    """Best-effort git; ``None`` when git is missing or the call fails."""
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_S,
            env={**os.environ, **(env_extra or {})},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return proc.stdout if proc.returncode == 0 else None


def _tree_env(root: Path, objects: Path) -> dict[str, str] | None:
    """Object-store env: blobs and trees write to the proof's own folder."""
    real = _git(root, ["rev-parse", "--git-path", "objects"])
    if real is None:
        return None
    objects.mkdir(parents=True, exist_ok=True)
    alternates = [str((root / real.strip()).resolve())]
    existing = os.environ.get("GIT_ALTERNATE_OBJECT_DIRECTORIES", "")
    if existing:
        alternates.append(existing)
    return {
        "GIT_OBJECT_DIRECTORY": str(objects),
        "GIT_ALTERNATE_OBJECT_DIRECTORIES": os.pathsep.join(alternates),
    }


def _copy_index(root: Path, index_copy: Path) -> None:
    """Copy the index preserving its mtime — git trusts size+time, and a
    fresh copy would hide an edit made in the same second with equal size."""
    own = _git(root, ["rev-parse", "--git-path", "index"])
    if own is None:
        return
    own_path = (root / own.strip()).resolve()
    if not own_path.is_file():
        return
    shutil.copyfile(own_path, index_copy)
    second = int(own_path.stat().st_mtime)
    os.utime(index_copy, (second, second))


def snapshot(root: Path, objects: Path) -> str | None:
    """The project's files right now, as one git tree id.

    ``objects`` is the proof system's private object folder. The index copy
    lives in the system tempdir, never inside the working tree — an index
    that contains itself is noise no exclusion can remove cleanly. The proof
    state dir (``.task``) is force-excluded: proof files change on every
    try and must not move the tree.
    """
    env = _tree_env(root, objects)
    if env is None:
        return None
    fd, tmp_name = tempfile.mkstemp(prefix="proof-index-", suffix=".tmp")
    os.close(fd)
    index_copy = Path(tmp_name)
    try:
        _copy_index(root, index_copy)
        full_env = {**env, "GIT_INDEX_FILE": str(index_copy)}
        if _git(root, ["add", "-A", "--", "."], full_env) is None:
            return None
        _git(root, ["rm", "-r", "-q", "-f", "--cached", "--ignore-unmatch", "--", STATE_DIR], full_env)
        tree = _git(root, ["write-tree"], full_env)
        return tree.strip() if tree and tree.strip() else None
    finally:
        index_copy.unlink(missing_ok=True)
        Path(str(index_copy) + ".lock").unlink(missing_ok=True)


def changed_files(root: Path, objects: Path, from_tree: str | None, to_tree: str | None) -> list[str] | None:
    """Files differing between two snapshots; ``None`` when either is unknown."""
    if not from_tree or not to_tree:
        return None
    if from_tree == to_tree:
        return []
    env = _tree_env(root, objects)
    if env is None:
        return None
    out = _git(root, ["diff-tree", "-r", "--name-only", "--no-renames", "-z", from_tree, to_tree], env)
    if out is None:
        return None
    return [name for name in out.split("\0") if name]


def head_commit(root: Path) -> str:
    """Best-effort current commit; empty when unavailable."""
    out = _git(root, ["rev-parse", "HEAD"])
    return out.strip() if out else ""
