#!/usr/bin/env python3
"""Human-in-the-loop approval gate for high-impact tool calls.

Ported from the bittersecurity/decepticon study (``middleware/hitl.py``).
"""
from __future__ import annotations

from runtime.hitl.core import (
    DEFAULT_TIMEOUT_SECONDS,
    REDACTED,
    ApprovalDecision,
    ApprovalPolicyRule,
    ApprovalRequest,
    ApprovalTransport,
    FileApprovalTransport,
    GateVerdict,
    HITLError,
    HITLGate,
    InProcessApprovalTransport,
    redact_args,
)

__all__ = [
    "DEFAULT_TIMEOUT_SECONDS",
    "REDACTED",
    "ApprovalDecision",
    "ApprovalPolicyRule",
    "ApprovalRequest",
    "ApprovalTransport",
    "FileApprovalTransport",
    "GateVerdict",
    "HITLError",
    "HITLGate",
    "InProcessApprovalTransport",
    "redact_args",
]
