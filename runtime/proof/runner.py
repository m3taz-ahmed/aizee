#!/usr/bin/env python3
"""Run proof commands the way the owner would type them, with a deadline.

The command is the proof instruction itself — executing exactly what the
owner would type is the entire point of a try, so ``shell=True`` is
inherent to the design (same threat model as the operator's own terminal).
Past the deadline the whole process tree is stopped; timeouts are
recorded, never silently retried.
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
import subprocess
from pathlib import Path
from typing import Any

import psutil

_logger = logging.getLogger(__name__)

_SETTLE_GRACE_S = 2.0
_ESCAPES = re.compile("\x1b\\[[0-9;?]*[A-Za-z]")


def _kill_tree(pid: int) -> None:
    try:
        parent = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return
    children = parent.children(recursive=True)
    for child in children:
        try:
            child.kill()
        except psutil.NoSuchProcess:
            continue
    with contextlib.suppress(psutil.NoSuchProcess):
        parent.kill()
    psutil.wait_procs([*children, parent], timeout=_SETTLE_GRACE_S)


def run_command(command: str, cwd: Path, timeout_s: int) -> dict[str, Any]:
    """Run *command*, capturing combined output; kill the tree on timeout."""
    try:
        # guard-waive:shell-true proof receipts run the owner-visible command verbatim — the shell string is the artifact being proven
        proc = subprocess.Popen(
            command,
            shell=True,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        )
    except OSError as exc:
        return {"exit": 127, "timed_out": False, "output": f"spawn error: {exc}"}
    timed_out = False
    try:
        output, _ = proc.communicate(timeout=timeout_s)
        code = proc.returncode if proc.returncode is not None else 127
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_tree(proc.pid)
        try:
            output, _ = proc.communicate(timeout=_SETTLE_GRACE_S)
        except subprocess.TimeoutExpired:
            output = ""
        code = -1
    return {"exit": code, "timed_out": timed_out, "output": output or ""}


def did_not_run(result: dict[str, Any]) -> bool:
    """True when the command never started, so the try proves nothing.

    POSIX shells answer 126/127; cmd.exe answers 1 with a "not recognized"
    message — both mean the output is shell noise, not evidence.
    """
    if result["timed_out"]:
        return False
    if result["exit"] in (126, 127):
        return True
    return (
        os.name == "nt"
        and result["exit"] == 1
        and "is not recognized" in result["output"]
    )


def last_line(output: str, size: int = 160) -> str:
    """The last non-empty line of output, ANSI-stripped, one line, capped."""
    flat = _ESCAPES.sub("", output)
    lines = [line for line in flat.splitlines() if line.strip()]
    text = re.sub(r"\s+", " ", lines[-1]).strip() if lines else ""
    return text[: size - 3].rstrip() + "..." if len(text) > size else text

