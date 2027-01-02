"""Strict JSON object-key handling for security-sensitive surfaces.

Python's standard ``json`` decoder silently keeps the last value when an
object contains duplicate keys, and it treats keys differing only by case as
unrelated. External JSON therefore does not necessarily mean what the final
Python dict appears to mean. This module rejects those ambiguous documents
before policy, MCP, gateway, or evidence-verification code consumes them.
"""

from __future__ import annotations

import json
from typing import Any

from runtime.schemas import AizeeError, ErrorSeverity


class StrictJsonError(AizeeError, ValueError):
    """Raised when a JSON object has duplicate or case-colliding keys.

    It is also a ``ValueError`` so existing invalid-JSON fail-closed paths
    treat key ambiguity exactly like malformed input.
    """

    def __init__(
        self,
        message: str,
        *,
        key: str,
        collision: str,
        variants: list[str] | None = None,
    ) -> None:
        context: dict[str, object] = {"key": key, "collision": collision}
        if variants:
            context["variants"] = variants
        super().__init__(
            "JSON_KEY_COLLISION",
            message,
            ErrorSeverity.HIGH,
            context,
        )


def _checked_object_pairs(
    pairs: list[tuple[str, Any]],
    *,
    reject_case_collisions: bool,
) -> dict[str, Any]:
    """Build a dict only when the input object was unambiguous."""
    exact: set[str] = set()
    folded: dict[str, set[str]] = {}
    for key, _value in pairs:
        if key in exact:
            raise StrictJsonError(
                f"duplicate JSON object key {key!r}",
                key=key,
                collision="duplicate",
                variants=[key],
            )
        exact.add(key)
        if not reject_case_collisions:
            continue
        normalized = key.casefold()
        variants = folded.setdefault(normalized, set())
        variants.add(key)
        if len(variants) > 1:
            ordered = sorted(variants)
            raise StrictJsonError(
                f"case-colliding JSON object keys {ordered!r}",
                key=normalized,
                collision="case-collision",
                variants=ordered,
            )
    return dict(pairs)


def strict_json_loads(
    raw: str | bytes | bytearray,
    *,
    reject_case_collisions: bool = True,
) -> Any:
    """Parse JSON while rejecting duplicate/case-colliding object keys.

    Exact duplicates are always rejected. Case-colliding keys (for example
    ``"Host"`` and ``"host"``) are rejected by default because downstream
    consumers often normalize case differently. Error messages include key
    names only — never object values — so sensitive payloads are not echoed.
    """

    def hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        return _checked_object_pairs(
            pairs,
            reject_case_collisions=reject_case_collisions,
        )

    return json.loads(raw, object_pairs_hook=hook)
