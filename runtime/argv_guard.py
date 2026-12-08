"""Fail-closed argv analysis for shell command inspection.

Adopted from ARTEX's argv grammar discipline: instead of regex-matching a
raw command line, we decompose it into *simple commands* — walking inside
``env``/``sudo``/``xargs``/``bash -c``-style wrappers to a bounded depth —
and evaluate the basename of every executable against a policy.

The golden rule: a pipeline, redirection, or wrapper does NOT inherit the
outer command's classification. ``env FOO=1 rm -rf /`` is ``rm -rf /``,
not ``env``.

Fail-closed: any parse anomaly, depth-limit, or count-limit hit yields
``possible_match=True`` — callers must treat it as risky, never as clean.
A parser that silently gives up re-opens the exact wrapper-bypass hole.

Stdlib-only (``shlex`` is POSIX-mode tokenization, not a full bash grammar;
the residual gap — command substitution ``$( )`` and backticks — is handled
by flagging them as ``possible_match`` rather than pretending to parse).
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass, field

MAX_DEPTH: int = 3  # wrapper nesting (bash -c "bash -c ...") we still unwind
MAX_SIMPLE_COMMANDS: int = 32  # bounded branching per command line

# Wrapper programs whose real target is deeper argv. Each entry lists the
# number of leading *literal* tokens to skip before the wrapped command
# (``-1`` = scan for the first non-flag token that isn't KEY=VALUE).
_WRAPPERS: dict[str, str] = {
    "env": "assignments",   # env A=1 B=2 cmd ...
    "sudo": "flags",        # sudo -u root cmd ...
    "doas": "flags",
    "nice": "flags",        # nice -n 10 cmd
    "nohup": "flags",
    "timeout": "1",         # timeout 30 cmd (duration arg)
    "xargs": "exec_hint",   # xargs cmd (runs cmd per input)
    "command": "flags",     # POSIX 'command' builtin prefix
    "exec": "flags",        # bash exec builtin
    "stdbuf": "flags",      # stdbuf -o0 cmd
    "time": "flags",
    "watch": "flags",
}

# Interpreters whose ``-c STRING`` payload is itself a command line to parse.
_SHELL_C: frozenset[str] = frozenset({
    "sh", "bash", "zsh", "dash", "ksh", "fish",
    "python", "python3", "python2", "pwsh", "powershell",
    "perl", "ruby", "node",
})

# Control operators that split a line into independent simple commands.
_SPLIT_TOKENS: frozenset[str] = frozenset({"|", "||", "&&", ";"})

# Dash-flags that consume one argument — without arity modeling, ``nice -n
# 10 rm -rf /`` would unwrap to the literal ``10``. Unknown flags are
# skipped alone (they are options, not commands).
_FLAG_ARGS: dict[str, frozenset[str]] = {
    "sudo": frozenset({"-u", "-g", "-h", "-p", "-C", "-T"}),
    "doas": frozenset({"-u"}),
    "nice": frozenset({"-n"}),
    "stdbuf": frozenset({"-o", "-e", "-i"}),
    "env": frozenset({"-u", "-S", "-C"}),
    "watch": frozenset({"-n", "-d"}),
    "xargs": frozenset({"-I", "-n", "-P", "-s", "-d", "-L"}),
}


@dataclass(frozen=True)
class SimpleCommand:
    """One executable with its argv, after wrapper unwinding."""

    argv: tuple[str, ...]
    depth: int  # wrapper nesting level the command was found at
    via: tuple[str, ...] = ()  # wrapper chain, e.g. ("env", "bash -c")

    @property
    def name(self) -> str:
        """Executable basename (last path component), lowercased."""
        if not self.argv:
            return ""
        return self.argv[0].replace("\\", "/").rsplit("/", 1)[-1].lower()


@dataclass
class ArgvReport:
    """Result of decomposing one shell command line."""

    commands: list[SimpleCommand] = field(default_factory=list)
    possible_match: bool = False  # fail-closed: analysis hit a limit/anomaly
    notes: list[str] = field(default_factory=list)

    @property
    def names(self) -> list[str]:
        return [c.name for c in self.commands if c.name]

    def names_matching(self, wanted: set[str]) -> list[str]:
        """Command names present that appear in ``wanted`` (case-folded)."""
        lowered = {w.lower() for w in wanted}
        return [n for n in self.names if n in lowered]


def analyze(command_line: str) -> ArgvReport:
    """Decompose ``command_line`` into simple commands (fail-closed).

    Never raises on malformed input — a parse failure sets
    ``possible_match`` so callers treat the line as suspicious.
    """
    report = ArgvReport()
    _walk(str(command_line), (), 0, report)
    if len(report.commands) > MAX_SIMPLE_COMMANDS:
        report.possible_match = True
        report.notes.append(
            f"simple-command count {len(report.commands)} exceeds {MAX_SIMPLE_COMMANDS}"
        )
        report.commands = report.commands[:MAX_SIMPLE_COMMANDS]
    return report


def _split_on_operators(line: str) -> tuple[list[str], list[str]]:
    """Split a raw command line on shell control operators, quote-aware.

    ``shlex`` alone cannot do this — it leaves ``ls|sh`` as one token. We
    scan the RAW line tracking single/double quote state and split on
    ``|``, ``||``, ``&&``, ``;`` outside quotes. Returns (segments, flags):
    flags notes unmodeled constructs (substitution, redirection,
    background) — each is a ``possible_match`` note, never silent.
    """
    segments: list[str] = []
    flags: list[str] = []
    buf: list[str] = []
    i, n = 0, len(line)
    quote: str | None = None
    while i < n:
        ch = line[i]
        if quote == "'":
            if ch == "'":
                quote = None
            buf.append(ch)
            i += 1
            continue
        if ch == "\\" and quote is None and i + 1 < n:
            buf.append(ch)
            buf.append(line[i + 1])
            i += 2
            continue
        if quote == '"':
            if ch == '"':
                quote = None
            elif ch in ("`",) or (ch == "$" and i + 1 < n and line[i + 1] == "("):
                flags.append("command substitution inside double quotes")
            buf.append(ch)
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        two = line[i : i + 2]
        if two in ("||", "&&"):
            segments.append("".join(buf))
            buf = []
            i += 2
            continue
        if ch in ("|", ";"):
            segments.append("".join(buf))
            buf = []
            i += 1
            continue
        if two in ("<(", ">("):
            flags.append("process substitution")
            buf.append(ch)
            i += 1
            continue
        if ch in (">", "<"):
            flags.append("redirection")
            # skip a doubled operator (>> <<) — the operand stays in argv
            i += 2 if two in (">>", "<<") else 1
            continue
        if ch == "&":
            flags.append("background job")
            segments.append("".join(buf))
            buf = []
            i += 1
            continue
        if ch == "`" or (ch == "$" and i + 1 < n and line[i + 1] == "("):
            flags.append("command substitution")
            buf.append(ch)
            i += 1
            continue
        buf.append(ch)
        i += 1
    if quote is not None:
        flags.append("unbalanced quoting")
    segments.append("".join(buf))
    return [s for s in segments if s.strip()], flags


def _walk(line: str, via: tuple[str, ...], depth: int, report: ArgvReport) -> None:
    if depth > MAX_DEPTH:
        report.possible_match = True
        report.notes.append(f"wrapper depth exceeds {MAX_DEPTH} under {'/'.join(via)}")
        return
    segments, flags = _split_on_operators(line)
    for flag in dict.fromkeys(flags):
        report.possible_match = True
        report.notes.append(f"unmodeled construct: {flag}")
    for seg in segments:
        try:
            argv = shlex.split(seg, posix=True)
        except ValueError:
            report.possible_match = True
            report.notes.append("unbalanced quoting — cannot safely tokenize")
            continue
        if argv:  # pragma: no branch - non-empty segments always tokenize to >=1 token
            _walk_segment(argv, via, depth, report)


def _walk_segment(
    argv: list[str], via: tuple[str, ...], depth: int, report: ArgvReport
) -> None:
    if not argv:  # pragma: no cover - callers only pass non-empty argv
        return

    name = argv[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    wrapper = _WRAPPERS.get(name)
    if wrapper is not None:
        inner = _unwrap(wrapper, name, argv[1:])
        if inner:
            _walk_segment(inner, (*via, name), depth + 1, report)
            return

    if name in _SHELL_C:
        payload = _unwrap_shell_c(argv)
        if payload is not None:
            if not payload:
                report.possible_match = True
                report.notes.append(f"{name} invocation carries no parseable -c payload")
            else:
                _walk(payload, (*via, f"{name} -c"), depth + 1, report)
                return

    report.commands.append(
        SimpleCommand(argv=tuple(argv), depth=depth, via=via)
    )


def _skip_flags(args: list[str], wrapper_name: str) -> int:
    """Skip leading dash-flags; known arity flags also consume their arg."""
    arity = _FLAG_ARGS.get(wrapper_name, frozenset())
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in arity and i + 1 < len(args) else 1
    return i


def _unwrap(kind: str, wrapper_name: str, args: list[str]) -> list[str]:
    """Skip a wrapper's own args and return the wrapped argv (may be [])."""
    if kind == "1":
        return args[1:] if len(args) > 1 else []
    if kind == "assignments":
        i = _skip_flags(args, wrapper_name)
        while i < len(args) and "=" in args[i]:
            i += 1
        return args[i:]
    # "flags" / "exec_hint": options end at the first non-flag token.
    i = _skip_flags(args, wrapper_name)
    return args[i:]


def _unwrap_shell_c(argv: list[str]) -> str | None:
    """Extract a ``-c`` payload string from an interpreter invocation.

    Returns the payload, or None when no ``-c`` is present (e.g. ``bash
    script.sh`` — a script file is opaque to argv analysis and falls back
    to being recorded as a plain command).
    """
    for i, tok in enumerate(argv[1:], start=1):
        if tok == "-c":
            return argv[i + 1] if i + 1 < len(argv) else ""
        if tok.startswith("-c") and len(tok) > 2:
            return tok[2:]
        if not tok.startswith("-"):
            return None  # positional arg (script path) — not -c mode
    return None


def contains_forbidden(command_line: str, forbidden_names: set[str]) -> ArgvReport:
    """Convenience: analyze + check names against a forbidden set.

    ``possible_match`` is set additionally when a forbidden name is found —
    callers can enforce on a single flag.
    """
    report = analyze(command_line)
    hits = report.names_matching(forbidden_names)
    if hits:
        report.possible_match = True
        report.notes.append(f"forbidden executables: {', '.join(sorted(set(hits)))}")
    return report


__all__ = [
    "MAX_DEPTH",
    "MAX_SIMPLE_COMMANDS",
    "ArgvReport",
    "SimpleCommand",
    "analyze",
    "contains_forbidden",
]
