#!/usr/bin/env python3
"""Scope-content hashing — verification staleness detection.

Inspired by the 100x tree-snapshot doctrine: evidence recorded against
files that have since changed is no longer evidence. The hash covers every
file inside the task's declared scope (files or directories, recursive),
plus explicit markers for files that are missing — deletion is a change.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

_HASH_CHUNK = 65536


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as f:
            while chunk := f.read(_HASH_CHUNK):
                digest.update(chunk)
    except OSError:
        return "unreadable"
    return digest.hexdigest()


def _scope_files(root: Path, declared: list[str]) -> list[Path]:
    found: list[Path] = []
    for raw in declared:
        target = root / raw.replace("\\", "/").rstrip("/")
        if target.is_file():
            found.append(target)
        elif target.is_dir():
            found.extend(p for p in sorted(target.rglob("*")) if p.is_file())
    return sorted(set(found))


def scope_hash(root: Path, declared: list[str]) -> str:
    """One sha256 over the declared scope's content; "" when no scope.

    Missing declared files enter the hash as explicit markers, so deleting
    a scoped file moves the hash exactly like editing one.
    """
    if not declared:
        return ""
    digest = hashlib.sha256()
    present = set(_scope_files(root, declared))
    for raw in sorted(declared):
        target = root / raw.replace("\\", "/").rstrip("/")
        if not target.exists():
            digest.update(f"missing:{raw}".encode())
    for path in sorted(present):
        rel = path.relative_to(root).as_posix()
        digest.update(rel.encode("utf-8"))
        digest.update(_hash_file(path).encode("utf-8"))
    return digest.hexdigest()
