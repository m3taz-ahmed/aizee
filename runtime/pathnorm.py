#!/usr/bin/env python3
"""Case-aware filesystem path normalization for security-sensitive matching.

Pattern adopted from opencode's permission engine: a path comparison must
model the case semantics of the *target* filesystem, not merely the host
platform. A Windows-shaped path (drive letter or UNC) is case-insensitive
no matter where aiZee runs, because it can only ever address a Windows
volume. Conversely a POSIX path stays case-sensitive even on Windows when
it names a case-sensitive target.

Why this matters: before this module, policy/guardian/plugin matching used
raw ``fnmatch`` or plain string equality. On Windows that mixed two broken
semantics - ``fnmatch`` follows the *host* ``os.path.normcase`` while ``==``
never folds case - so a deny rule for ``src/secret/*`` could be bypassed as
``SRC\\SECRET\\x`` on NTFS (separator + case variants), and an allow rule
written with forward slashes silently stopped matching backslash input.

All functions are platform-independent: behavior depends on the *shape* of
the path plus an explicit ``insensitive`` override, so the full matrix is
testable on any CI host.
"""

from __future__ import annotations

import fnmatch
import re
import sys

# Drive-letter paths (``C:\x`` or ``C:/x``) and UNC paths (``\\server\share``,
# ``//server/share``) can only ever name Windows volumes, which are
# case-insensitive by default. The extended-length prefix ``\\?\`` is
# stripped before canonicalization because it is pure transport syntax.
_DRIVE_RE = re.compile(r"^[A-Za-z]:[/\\]")
_UNC_RE = re.compile(r"^[/\\]{2}(?!\?)")
_EXTENDED_RE = re.compile(r"^[/\\]{2}\?[/\\]")

__all__ = [
    "canonicalize_path",
    "default_case_insensitive",
    "is_windows_shaped",
    "path_match",
    "paths_equal",
    "resolve_case_insensitive",
]


def is_windows_shaped(path: str) -> bool:
    """True when *path* can only address a Windows volume.

    Covers drive-letter paths (``C:/x``, ``d:\\x``), UNC shares
    (``\\\\server\\share``, ``//server/share``) and extended-length paths
    (``\\\\?\\C:\\x``). A bare drive-relative path (``C:x``) is not shaped:
    it is relative to the per-drive working directory, not a rooted volume
    path, so we make no case claim for it.
    """
    if _EXTENDED_RE.match(path):
        return True
    if _DRIVE_RE.match(path):
        return True
    return bool(_UNC_RE.match(path))


def default_case_insensitive() -> bool:
    """Host-platform default case semantics for unshaped paths.

    Windows and macOS volumes ignore case by default; Linux does not. This
    only applies to paths that carry no shape evidence of their own; for
    rooted paths on a foreign host the target filesystem is unknowable, so
    the host default is the best available evidence.
    """
    return sys.platform in ("win32", "darwin")


def resolve_case_insensitive(path: str, insensitive: bool | None = None) -> bool:
    """Resolve the effective case semantics for *path*.

    Explicit ``insensitive`` wins (testing, caller knowledge). Otherwise a
    Windows-shaped path is always insensitive; anything else falls back to
    the host-platform default.
    """
    if insensitive is not None:
        return insensitive
    if is_windows_shaped(path):
        return True
    return default_case_insensitive()


def canonicalize_path(path: str, insensitive: bool | None = None) -> str:
    """Canonicalize *path* for comparison without touching the filesystem.

    Steps: strip the extended-length prefix, convert backslashes to forward
    slashes, collapse duplicate separators, strip trailing separators, and
    case-fold when the effective target is case-insensitive. Dot segments
    are deliberately NOT resolved: resolving ``..`` textually can
    misrepresent paths whose intermediate symlinks change the meaning, and
    a wrong answer is worse than a conservative one for security matching.
    Both sides of any comparison receive identical treatment, so equality
    and glob semantics stay consistent without it.
    """
    if not path:
        return ""
    rest = path
    if _EXTENDED_RE.match(rest):
        rest = rest[4:]
    rest = rest.replace("\\", "/")
    while "//" in rest:
        rest = rest.replace("//", "/")
    if len(rest) > 1:
        # rstrip cannot empty the string: the collapse loop above guarantees
        # no len>1 all-slash remainder, so a non-slash character survives.
        rest = rest.rstrip("/")
    if resolve_case_insensitive(path, insensitive):
        rest = rest.lower()
    return rest


def paths_equal(a: str, b: str, insensitive: bool | None = None) -> bool:
    """True when *a* and *b* name the same path under target case semantics.

    The case decision uses the more specific evidence of the two paths: if
    either is Windows-shaped the comparison is insensitive, since both must
    address the same volume kind for equality to be meaningful at all.
    """
    effective = insensitive
    if effective is None and (is_windows_shaped(a) or is_windows_shaped(b)):
        effective = True
    return canonicalize_path(a, effective) == canonicalize_path(b, effective)


def path_match(pattern: str, path: str, insensitive: bool | None = None) -> bool:
    """Glob-match *path* against *pattern* under target case semantics.

    Both sides are canonicalized first, so ``src/secret/*`` matches
    ``SRC\\secret\\x`` on Windows-shaped input and never on POSIX input.
    Semantics follow :func:`fnmatch.fnmatchcase`: ``*`` crosses separators
    (matching historical aiZee behavior), ``?`` matches one character, and
    ``[seq]`` ranges are supported. The pattern itself is canonicalized
    with the same case decision, so case inside character classes folds
    consistently with the rest of the pattern.
    """
    if not pattern or not path:
        return False
    effective = insensitive
    if effective is None and (is_windows_shaped(path) or is_windows_shaped(pattern)):
        effective = True
    canon_path = canonicalize_path(path, effective)
    canon_pattern = canonicalize_path(pattern, effective)
    # fnmatchcase (not fnmatch) is the raw matcher: fnmatch would apply
    # os.path.normcase on some platforms and double-transform input we
    # already canonicalized deliberately.
    return fnmatch.fnmatchcase(canon_path, canon_pattern)
