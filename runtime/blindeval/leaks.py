#!/usr/bin/env python3
"""Leak scan — a judge folder must not say which arm is which.

Ported from 100x ``scanForLeaks``. The scan reads what a file holds, not
what its name says — but names are scanned too, because a file CALLED
``skill-on-notes.txt`` leaks before anyone opens it. A file with a zero
byte in its first 8 KB is binary: it is searched byte by byte, except
that short words inside compressed pictures match by chance and are left
out. Links and files too big to read whole are listed as unscanned, never
silently passed.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

MAX_SCAN_BYTES = 25 * 1024 * 1024
SNIFF_BYTES = 8192
SHORT_WORD = 6
PICTURE_MAGICS = (
    b"\x89PNG",
    b"\xff\xd8\xff",
    b"GIF8",
    b"RIFF",
)

# Files an arm writes about itself. They differ by arm and they are not
# the product, so a judge is not given them.
SKIP_DIRS = frozenset({".git", ".task", ".100x", "node_modules", ".DS_Store", "__pycache__"})
SKIP_FILES = frozenset({"RUN.md", "STATE.md", "TASK.md", "MOCKUP.md", ".DS_Store"})


def not_product(name: str, is_directory: bool) -> bool:
    if is_directory:
        return name in SKIP_DIRS
    return name in SKIP_FILES or name.endswith(".log")


def is_picture(data: bytes) -> bool:
    return any(data[: len(magic)] == magic for magic in PICTURE_MAGICS)


def leak_patterns(words: list[str]) -> list[dict[str, Any]]:
    """Names that do not turn up in ordinary prose, so the scan can tell
    a page that names its arm from a page that says "plain"."""
    return [
        {"word": word, "pattern": re.compile(re.escape(word), re.IGNORECASE)}
        for word in words
    ]


def scan_for_leaks(folder: Path, patterns: list[dict[str, Any]], product: bool = False) -> dict[str, Any]:
    """Scan *folder* for arm-name leaks in names, text, and binary bytes."""
    hits: list[dict[str, Any]] = []
    unscanned: list[dict[str, str]] = []
    scanned = 0
    binary = 0

    def walk(current: Path) -> None:
        nonlocal scanned, binary
        for entry in sorted(current.iterdir()):
            if product and not_product(entry.name, entry.is_dir()):
                continue
            relative = entry.relative_to(folder).as_posix()
            for item in patterns:
                if item["pattern"].search(relative):
                    hits.append({"file": relative, "line": 0, "text": f"the file name holds \"{item['word']}\""})
            if entry.is_symlink():
                unscanned.append({"file": relative, "why": "it is a symbolic link, and the judge would follow it out of this folder"})
                continue
            if entry.is_dir():
                walk(entry)
                continue
            _scan_file(entry, relative, patterns, hits, unscanned)
            if entry.stat().st_size <= MAX_SCAN_BYTES:
                data = entry.read_bytes()
                if b"\0" in data[:SNIFF_BYTES]:
                    binary += 1
                else:
                    scanned += 1

    def _scan_file(entry: Path, relative: str, pats: list[dict[str, Any]], hit_list: list[dict[str, Any]], unscan_list: list[dict[str, str]]) -> None:
        size = entry.stat().st_size
        if size > MAX_SCAN_BYTES:
            unscan_list.append({"file": relative, "why": f"it is {size // 1024 // 1024} MB, over the {MAX_SCAN_BYTES // 1024 // 1024} MB the scan reads"})
            return
        data = entry.read_bytes()
        if b"\0" in data[:SNIFF_BYTES]:
            raw = data.decode("latin-1")
            picture = is_picture(data)
            for item in pats:
                if picture and len(item["word"]) < SHORT_WORD:
                    continue  # four bytes in a row match by chance inside compressed pictures
                if item["pattern"].search(raw):
                    hit_list.append({"file": relative, "line": 0, "text": f"the binary file holds \"{item['word']}\""})
            return
        for index, text in enumerate(data.decode("utf-8", "replace").split("\n"), start=1):
            if any(item["pattern"].search(text) for item in pats):
                hit_list.append({"file": relative, "line": index, "text": text.strip()[:100]})

    walk(Path(folder))
    return {"scanned": scanned, "binary": binary, "unscanned": unscanned, "hits": hits}
