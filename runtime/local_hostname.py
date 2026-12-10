#!/usr/bin/env python3
"""Local hostname governance for the aiZee dashboard.

Maps the local hostname ``aizee`` to loopback (``127.0.0.1``) in the OS
hosts file so the dashboard is reachable at ``http://aizee:29265/``.
Port 29265 is uncommon, outside the Windows/Linux default ephemeral
ranges, unassigned in the IANA service-name registry, and not on any
browser restricted-port list.

Design contract:

- Managed entries live **only** inside paired exact marker lines
  (``BEGIN_MARKER`` / ``END_MARKER``). The installer owns the content of
  valid paired blocks and may canonicalize or replace them.
- Unmanaged user entries are never altered. An unmanaged ``aizee`` alias
  pointing at anything other than ``127.0.0.1`` is a ``conflict`` and
  install refuses without writing. An unmanaged alias already pointing
  at ``127.0.0.1`` (with no managed block) is ``external-loopback``:
  the hostname already resolves, so install does not claim ownership and
  removal never touches it.
- Malformed/orphaned markers (orphan END, unterminated BEGIN, nested
  BEGIN) are ambiguous: install refuses with ``malformed`` rather than
  deleting unknown trailing content. Removal may remove valid paired
  blocks but never touches malformed content.
- Hostname matching is case-insensitive (DNS is case-insensitive) but
  exact: only the literal alias ``aizee`` counts, not ``aizee.`` or
  longer names. The loopback check is intentionally strict: only the
  exact IPv4 address ``127.0.0.1`` qualifies — ``127.0.0.2`` or ``::1``
  are treated as conflicts because the resolver behavior the installer
  guarantees is tied to the exact IPv4 loopback.
- Writes happen **in place** (open + truncate) rather than atomic
  replace so the hosts file keeps its existing permissions/ACLs/inode.
  Bytes are decoded/encoded as UTF-8 with ``surrogateescape`` so legacy
  non-UTF-8 bytes round-trip byte-exactly.
- Line splitting recognizes only ``\\r\\n`` and ``\\n`` terminators and
  preserves every untouched line byte-exactly, including its original
  terminator.

The pure text functions (``inspect_hosts_text``, ``render_install_text``,
``render_remove_text``) are side-effect free and fully testable; the
file-level wrappers add IO, permission handling, and state reporting.
"""

from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from runtime.schemas import AizeeError, ErrorSeverity

HOSTNAME = "aizee"
LOOPBACK_IP = "127.0.0.1"
DASHBOARD_PORT = 29265
BEGIN_MARKER = "# >>> aizee local dashboard >>>"
END_MARKER = "# <<< aizee local dashboard <<<"

HostsState = Literal[
    "managed",
    "absent",
    "conflict",
    "malformed",
    "external-loopback",
    "permission-denied",
    "error",
]

_COMMENT_LINE = f"# aiZee local dashboard - http://{HOSTNAME}:{DASHBOARD_PORT}/"
_ENTRY_LINE = f"{LOOPBACK_IP} {HOSTNAME}"


class HostsStateError(AizeeError):
    """Raised when a pure render operation hits a refused hosts state."""

    def __init__(self, state: str, message: str) -> None:
        super().__init__("HOSTS_STATE_ERROR", message, ErrorSeverity.HIGH, {"state": state})
        self.state: str = state


@dataclass(frozen=True)
class HostsInspection:
    """Result of analyzing hosts-file content.

    Attributes:
        state: Classification of the ``aizee`` hostname situation.
            Precedence: ``malformed`` > ``conflict`` > ``managed`` >
            ``external-loopback`` > ``absent``.
        exists: False only when ``inspect_hosts_file`` found no file.
        resolves: True when at least one ``aizee`` -> ``127.0.0.1``
            mapping exists (managed or unmanaged). Informational only —
            resolver first-match ordering is not modelled.
        managed_blocks: Number of valid paired marker blocks.
        malformed: True when orphaned/unbalanced marker lines exist.
        unmanaged_loopback: True when an unmanaged entry maps ``aizee``
            to ``127.0.0.1``.
        managed_canonical: True when exactly one managed block exists and
            its lines are byte-identical to the canonical block the
            installer would write (given the file's newline style).
        conflicts: Sorted-in-file-order unique IPs of unmanaged ``aizee``
            aliases that do not point at ``127.0.0.1``.
        detail: Human-readable summary.
    """

    state: HostsState
    exists: bool = True
    resolves: bool = False
    managed_blocks: int = 0
    malformed: bool = False
    unmanaged_loopback: bool = False
    managed_canonical: bool = False
    conflicts: tuple[str, ...] = ()
    detail: str = ""


@dataclass(frozen=True)
class HostsWriteResult:
    """Outcome of an install/remove operation on a hosts file.

    Attributes:
        state: Post-operation state, or the refusal state when the
            operation did not write.
        changed: True when the hosts file was actually written.
        path: The hosts file path the operation targeted.
        detail: Human-readable explanation of the outcome.
    """

    state: HostsState
    changed: bool
    path: Path
    detail: str = ""


# ---------------------------------------------------------------------------
# Pure text machinery
# ---------------------------------------------------------------------------


def _split_lines(text: str) -> list[str]:
    """Split ``text`` into lines keeping terminators.

    Only ``\\r\\n`` and ``\\n`` count as line terminators (unlike
    ``str.splitlines``, which also splits on lone ``\\r`` and unicode
    line boundaries that could corrupt legacy hosts content).
    """
    lines: list[str] = []
    start = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\n":
            lines.append(text[start : i + 1])
            start = i + 1
        elif ch == "\r" and i + 1 < n and text[i + 1] == "\n":
            lines.append(text[start : i + 2])
            start = i + 2
            i += 1
        i += 1
    if start < n:
        lines.append(text[start:])
    return lines


def _strip_terminator(line: str) -> str:
    """Return line content without its ``\\r\\n``/``\\n`` terminator."""
    if line.endswith("\r\n"):
        return line[:-2]
    if line.endswith("\n"):
        return line[:-1]
    return line


def _canonical_block_lines(newline: str = "\n") -> list[str]:
    """Return the canonical managed block lines, each terminated."""
    return [
        BEGIN_MARKER + newline,
        _COMMENT_LINE + newline,
        _ENTRY_LINE + newline,
        END_MARKER + newline,
    ]


def _detect_newline(text: str, default: str = "\n") -> str:
    """Detect the dominant newline convention of ``text``."""
    return "\r\n" if "\r\n" in text else default


def _scan_markers(lines: list[str]) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Scan lines for marker structure.

    Returns ``(blocks, ambiguous)`` where both are lists of inclusive
    ``(start, end)`` line-index ranges. ``blocks`` are valid paired
    BEGIN..END regions; ``ambiguous`` ranges are malformed content that
    must never be modified or deleted:

    - an orphan END marker outside any block (the single line);
    - an unterminated BEGIN marker (from the BEGIN line to EOF);
    - a nested BEGIN marker (from the outer BEGIN line to EOF — scanning
      stops there because pairing can no longer be trusted).
    """
    blocks: list[tuple[int, int]] = []
    ambiguous: list[tuple[int, int]] = []
    open_begin: int | None = None
    last = len(lines) - 1
    for i, line in enumerate(lines):
        content = _strip_terminator(line).strip()
        is_begin = content == BEGIN_MARKER
        is_end = content == END_MARKER
        if open_begin is None:
            if is_begin:
                open_begin = i
            elif is_end:
                ambiguous.append((i, i))
        else:
            if is_end:
                blocks.append((open_begin, i))
                open_begin = None
            elif is_begin:
                # Nested BEGIN: pairing can no longer be trusted — mark
                # everything from the outer BEGIN to EOF ambiguous and
                # stop scanning.
                ambiguous.append((open_begin, last))
                return blocks, ambiguous
    if open_begin is not None:
        ambiguous.append((open_begin, last))
    return blocks, ambiguous


def _in_ranges(ranges: list[tuple[int, int]], idx: int) -> bool:
    """True when ``idx`` falls inside any inclusive range."""
    return any(start <= idx <= end for start, end in ranges)


def _parse_entry(content: str) -> tuple[str, list[str]] | None:
    """Parse one hosts line into ``(ip, aliases)`` or return None.

    Everything after the first ``#`` is a comment. The first token must
    parse as an IP address for the line to count as a hosts entry, and
    at least one alias must follow it.
    """
    hash_idx = content.find("#")
    if hash_idx != -1:
        content = content[:hash_idx]
    tokens = content.split()
    if len(tokens) < 2:
        return None
    ip = tokens[0]
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        return None
    return ip, tokens[1:]


def _aliases_match(aliases: list[str]) -> bool:
    """True when any alias is exactly ``aizee`` (case-insensitive)."""
    return any(alias.lower() == HOSTNAME for alias in aliases)


def inspect_hosts_text(text: str) -> HostsInspection:
    """Analyze hosts-file content and classify the ``aizee`` situation."""
    lines = _split_lines(text)
    blocks, ambiguous = _scan_markers(lines)
    malformed = bool(ambiguous)

    conflicts: list[str] = []
    unmanaged_loopback = False
    managed_loopback = False

    for idx, line in enumerate(lines):
        content = _strip_terminator(line)
        entry = _parse_entry(content)
        if entry is None or not _aliases_match(entry[1]):
            continue
        ip = entry[0]
        if _in_ranges(blocks, idx):
            if ip == LOOPBACK_IP:
                managed_loopback = True
        elif not _in_ranges(ambiguous, idx):
            # Entries in ambiguous (malformed) regions are unclassifiable
            # and ignored; state will be 'malformed' regardless.
            if ip == LOOPBACK_IP:
                unmanaged_loopback = True
            elif ip not in conflicts:
                conflicts.append(ip)

    newline = _detect_newline(text)
    canonical = _canonical_block_lines(newline)
    managed_canonical = len(blocks) == 1 and lines[blocks[0][0] : blocks[0][1] + 1] == canonical

    state: HostsState
    if malformed:
        state = "malformed"
    elif conflicts:
        state = "conflict"
    elif blocks:
        state = "managed"
    elif unmanaged_loopback:
        state = "external-loopback"
    else:
        state = "absent"

    return HostsInspection(
        state=state,
        exists=True,
        resolves=managed_loopback or unmanaged_loopback,
        managed_blocks=len(blocks),
        malformed=malformed,
        unmanaged_loopback=unmanaged_loopback,
        managed_canonical=managed_canonical,
        conflicts=tuple(conflicts),
        detail=_describe(state, conflicts),
    )


def _describe(state: HostsState, conflicts: list[str]) -> str:
    """Compose a human-readable summary for an inspection state."""
    if state == "malformed":
        return "malformed/orphaned aizee marker lines present; manual cleanup required"
    if state == "conflict":
        return f"unmanaged aizee alias points at non-loopback address(es): {', '.join(conflicts)}"
    if state == "managed":
        return "aizee hostname is managed by the aiZee marker block"
    if state == "external-loopback":
        return "aizee already resolves to 127.0.0.1 via an unmanaged user entry"
    return "no aizee hosts entry present"


def render_install_text(text: str, *, default_newline: str | None = None) -> tuple[str, bool]:
    """Render ``text`` with a canonical managed aizee block installed.

    Returns ``(new_text, changed)``. Never alters unmanaged lines.
    Idempotent: when exactly one canonical block already exists the input
    is returned unchanged with ``changed=False``. Multiple valid blocks
    are collapsed into one canonical block at the first block's position.

    Raises:
        HostsStateError: when inspection classifies the text as
            ``malformed``, ``conflict``, or ``external-loopback`` (the
            latter only when no managed block exists, since canonicalizing
            an existing block never claims new ownership).
    """
    inspection = inspect_hosts_text(text)
    if inspection.state == "malformed":
        raise HostsStateError(
            "malformed", "refusing to install: malformed/orphaned aizee markers present"
        )
    if inspection.state == "conflict":
        raise HostsStateError(
            "conflict",
            f"refusing to install: unmanaged aizee alias points at {', '.join(inspection.conflicts)}",
        )
    if inspection.state == "external-loopback":
        raise HostsStateError(
            "external-loopback",
            "refusing to install: aizee already resolves via an unmanaged loopback entry",
        )

    newline = _detect_newline(text, default_newline or "\n")
    lines = _split_lines(text)
    blocks, _ambiguous = _scan_markers(lines)
    block_lines = _canonical_block_lines(newline)

    if not blocks:
        out = list(lines)
        if out and not out[-1].endswith("\n"):
            out[-1] = out[-1] + newline
        out.extend(block_lines)
        new_text = "".join(out)
        return new_text, new_text != text

    first_begin, first_end = blocks[0]
    skip: set[int] = set()
    for start, end in blocks[1:]:
        skip.update(range(start, end + 1))

    out = []
    i = 0
    n = len(lines)
    while i < n:
        if i == first_begin:
            out.extend(block_lines)
            i = first_end + 1
            continue
        if i in skip:
            i += 1
            continue
        out.append(lines[i])
        i += 1
    new_text = "".join(out)
    return new_text, new_text != text


def render_remove_text(text: str) -> tuple[str, bool]:
    """Render ``text`` with all valid paired managed blocks removed.

    Returns ``(new_text, changed)``. Malformed/orphaned marker content
    and all unmanaged lines are preserved byte-exactly.
    """
    lines = _split_lines(text)
    blocks, _ambiguous = _scan_markers(lines)
    if not blocks:
        return text, False
    skip: set[int] = set()
    for start, end in blocks:
        skip.update(range(start, end + 1))
    new_text = "".join(line for idx, line in enumerate(lines) if idx not in skip)
    return new_text, new_text != text


# ---------------------------------------------------------------------------
# File-level operations
# ---------------------------------------------------------------------------


def default_hosts_path(system: str | None = None) -> Path:
    """Return the OS default hosts file path.

    ``system`` follows ``os.name`` semantics (``"nt"`` / ``"posix"``);
    when omitted the current ``os.name`` is used. Windows honors the
    ``SYSTEMROOT`` environment variable (case-insensitive on Windows).
    macOS and Linux both use ``/etc/hosts``.
    """
    name = os.name if system is None else system
    if name == "nt":
        root = os.environ.get("SYSTEMROOT", r"C:\Windows")
        return Path(root) / "System32" / "drivers" / "etc" / "hosts"
    if name == "posix":
        return Path("/etc/hosts")
    raise ValueError(f"unsupported system for hosts path detection: {name!r}")


def inspect_hosts_file(path: Path) -> HostsInspection:
    """Inspect a hosts file, mapping IO failures to inspection states.

    A missing file is reported as ``absent`` with ``exists=False``;
    permission and other IO errors map to ``permission-denied`` and
    ``error`` rather than raising.
    """
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return HostsInspection(state="absent", exists=False, detail="hosts file not present")
    except PermissionError:
        return HostsInspection(
            state="permission-denied", detail="permission denied reading hosts file"
        )
    except OSError as exc:
        return HostsInspection(state="error", detail=f"failed to read hosts file: {exc}")
    return inspect_hosts_text(raw.decode("utf-8", errors="surrogateescape"))


def _read_hosts_text(path: Path) -> tuple[str, HostsState | None]:
    """Read hosts file as surrogateescaped text.

    Returns ``(text, None)`` on success — with empty text for a missing
    file — or ``("", state)`` when the read failed.
    """
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return "", None
    except PermissionError:
        return "", "permission-denied"
    except OSError:
        return "", "error"
    return raw.decode("utf-8", errors="surrogateescape"), None


def _write_hosts_bytes(path: Path, data: bytes) -> HostsState | None:
    """Write ``data`` to ``path`` in place, preserving ACLs/inode.

    Existing files are opened ``r+b`` and truncated rather than replaced
    so ownership, permissions, and ACLs survive. A missing file is
    created. Returns None on success or an error state string.
    """
    try:
        if path.exists():
            with open(path, "r+b") as fh:
                fh.write(data)
                fh.truncate()
        else:
            with open(path, "wb") as fh:
                fh.write(data)
    except PermissionError:
        return "permission-denied"
    except OSError:
        return "error"
    return None


def install_hosts_file(path: Path) -> HostsWriteResult:
    """Install the canonical managed aizee block into ``path``.

    Refuses (no write) on ``conflict``/``malformed``; no-ops on
    ``external-loopback`` because the hostname already resolves and
    ownership must not be claimed. Creates the file when missing and
    permissions allow. Idempotent when the canonical block is present.
    """
    text, read_error = _read_hosts_text(path)
    if read_error is not None:
        return HostsWriteResult(
            state=read_error,
            changed=False,
            path=path,
            detail="cannot read hosts file before install",
        )

    inspection = inspect_hosts_text(text)
    if inspection.state in ("conflict", "malformed"):
        return HostsWriteResult(
            state=inspection.state,
            changed=False,
            path=path,
            detail=f"install refused: {inspection.detail}",
        )
    if inspection.state == "external-loopback":
        return HostsWriteResult(
            state="external-loopback",
            changed=False,
            path=path,
            detail="aizee already resolves via unmanaged loopback entry; ownership not claimed",
        )

    default_newline = "\r\n" if os.name == "nt" else "\n"
    new_text, changed = render_install_text(text, default_newline=default_newline)
    if not changed:
        return HostsWriteResult(
            state="managed",
            changed=False,
            path=path,
            detail="canonical aizee block already installed",
        )

    write_error = _write_hosts_bytes(path, new_text.encode("utf-8", errors="surrogateescape"))
    if write_error is not None:
        return HostsWriteResult(
            state=write_error,
            changed=False,
            path=path,
            detail="failed to write hosts file during install",
        )
    return HostsWriteResult(
        state="managed",
        changed=True,
        path=path,
        detail="installed managed aizee block",
    )


def remove_hosts_file(path: Path) -> HostsWriteResult:
    """Remove valid paired managed blocks from ``path``.

    Never touches unmanaged entries or malformed marker content. When no
    valid managed block exists the inspection state is passed through
    unchanged. After a successful removal the result state reflects the
    post-removal content: ``absent``/``external-loopback``/``conflict``
    when clean, or ``malformed`` when orphaned marker content remains.
    """
    text, read_error = _read_hosts_text(path)
    if read_error is not None:
        return HostsWriteResult(
            state=read_error,
            changed=False,
            path=path,
            detail="cannot read hosts file before removal",
        )

    inspection = inspect_hosts_text(text)
    if inspection.managed_blocks == 0:
        detail = "no managed aizee block present; nothing to remove"
        if inspection.malformed:
            detail = "no valid managed block present; malformed marker content left untouched"
        return HostsWriteResult(
            state=inspection.state,
            changed=False,
            path=path,
            detail=detail,
        )

    new_text, _changed = render_remove_text(text)
    write_error = _write_hosts_bytes(path, new_text.encode("utf-8", errors="surrogateescape"))
    if write_error is not None:
        return HostsWriteResult(
            state=write_error,
            changed=False,
            path=path,
            detail="failed to write hosts file during removal",
        )

    post = inspect_hosts_text(new_text)
    detail = "removed managed aizee block(s)"
    if post.malformed:
        detail = "removed valid managed block(s); malformed marker content remains untouched"
    return HostsWriteResult(state=post.state, changed=True, path=path, detail=detail)
