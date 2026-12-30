#!/usr/bin/env python3
"""Append-only audit logging with HMAC hash chaining for aiZee.

Each log entry is cryptographically chained to the previous one via
HMAC-SHA-256, producing a tamper-evident trail. Any modification or
deletion of a past entry breaks the chain and is detectable via
``verify_chain()``.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import logging
import os
import platform
import re
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_logger = logging.getLogger(__name__)

_SENSITIVE_KEYS = re.compile(r"(token|key|secret|password|credential|auth|api[_-]?key)", re.IGNORECASE)
# Content redaction (values, not keys): only assignment-like secrets
# (`password=...`, `token: ...`) or known token prefixes - never bare
# substrings (which redacted innocent words like "monkey" via "key").
_SECRET_VALUE_RE = re.compile(
    r"(password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|bearer|credential|token)s?\s*[:=]\s*\S+"
    r"|sk-[A-Za-z0-9]{8,}|ghp_[A-Za-z0-9]{8,}|xox[bpas]-[A-Za-z0-9-]{8,}|AKIA[0-9A-Z]{16}",
    re.IGNORECASE,
)

_GENESIS_HASH = "0" * 64

# Telemetry hygiene bound (e2b discipline): single string values in audit
# details are clipped to this many characters. Audit is an evidence trail,
# not a payload store - investigative value lives in the first bytes, while
# unbounded values (command output, file contents) would let one event
# swamp the append-only log and bury neighboring evidence.
MAX_VALUE_CHARS = 2048


def _clip_value(text: str) -> str:
    """Bound a string value for the audit log, marking the truncation."""
    if len(text) <= MAX_VALUE_CHARS:
        return text
    return f"{text[:MAX_VALUE_CHARS]}…[truncated {len(text) - MAX_VALUE_CHARS} chars]"


def redact_sensitive(value: Any, key_name: str = "") -> Any:
    """Redact sensitive values using both key-name and content matching.

    Shared telemetry hygiene for every aiZee event sink (audit, telemetry,
    metrics annotations): key names that look sensitive redact the whole
    value; string values redact only on assignment-like secrets or known
    token prefixes (never bare substrings - "monkey" stays intact); all
    strings are length-bounded by :func:`_clip_value`. Recurses dicts/lists.
    """
    # Key-based redaction: if the key name looks sensitive, redact entire value
    if key_name and _SENSITIVE_KEYS.search(key_name):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {k: redact_sensitive(v, key_name=k) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_sensitive(v, key_name=key_name) for v in value]
    if isinstance(value, str):
        if _SECRET_VALUE_RE.search(value):
            return "[REDACTED]"
        return _clip_value(value)
    return value

# Module-level cache for the audit HMAC key (B6).
_audit_key_cache: bytes | None = None
_audit_key_lock = threading.Lock()


def _restrict_file_permissions(path: Path) -> None:
    """Restrict file permissions to 0o600 (owner-only), cross-platform."""
    try:
        if platform.system() == "Windows":
            import getpass
            import subprocess

            try:
                user = os.getlogin()
            except OSError:
                user = getpass.getuser()
            subprocess.run(
                ["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:(R,W)"],
                capture_output=True,
                timeout=5,
                check=False,
            )
        else:
            path.chmod(0o600)
    except Exception:
        with contextlib.suppress(OSError):
            path.chmod(0o600)


def _get_audit_key() -> bytes:
    """Return the HMAC key for audit chain integrity (B6).

    Resolution order:
    1. ``AIZEE_AUDIT_KEY`` env var (raw key bytes).
    2. ``AIZEE_AUDIT_KEY_FILE`` env var (path to a file containing the key).
    3. Auto-generated random key stored in ``state/audit.key`` (0o600).

    The key is cached in a module-level variable after first resolution.
    """
    global _audit_key_cache
    with _audit_key_lock:
        if _audit_key_cache is not None:
            return _audit_key_cache
        # 1. Env var with raw key.
        env_key = os.environ.get("AIZEE_AUDIT_KEY")
        if env_key:
            _audit_key_cache = env_key.encode("utf-8")
            return _audit_key_cache
        # 2. Env var with key file path.
        key_file_env = os.environ.get("AIZEE_AUDIT_KEY_FILE")
        if key_file_env:
            key_path = Path(key_file_env)
            if key_path.exists():
                stored = key_path.read_bytes().strip()
                if stored:
                    _audit_key_cache = stored
                    return _audit_key_cache
        # 3. Auto-generate and persist to state/audit.key.
        root = Path(os.environ.get("AIZEE_ROOT", "."))
        key_file = root / "state" / "audit.key"
        key_file.parent.mkdir(parents=True, exist_ok=True)
        if key_file.exists():
            stored = key_file.read_bytes().strip()
            if stored:
                _audit_key_cache = stored
                return _audit_key_cache
        generated = secrets.token_bytes(32)
        # strip() is applied on every read of the key file; a token whose
        # edge bytes happen to be ASCII whitespace would be truncated on
        # re-read (31 != 32) — regenerate until the edges are safe.
        while generated[:1].isspace() or generated[-1:].isspace():
            generated = secrets.token_bytes(32)
        # Atomic publish: write to a sibling tmp then rename — readers can
        # never observe a partially written key (write_bytes truncates
        # first, which races concurrent processes, e.g. xdist workers).
        tmp_file = key_file.with_name(f"{key_file.name}.{os.getpid()}.tmp")
        try:
            tmp_file.write_bytes(generated)
            os.replace(tmp_file, key_file)
        finally:
            tmp_file.unlink(missing_ok=True)
        _restrict_file_permissions(key_file)
        # Converge: a racing process may have replaced the file after us —
        # re-read so every caller on this machine shares one key.
        try:
            stored = key_file.read_bytes().strip()
            if stored:
                generated = stored
        except OSError:
            pass
        _logger.warning(
            "SECURITY: No AIZEE_AUDIT_KEY set - auto-generated audit HMAC key "
            "stored at %s. For production, set AIZEE_AUDIT_KEY env var or "
            "AIZEE_AUDIT_KEY_FILE to a path outside the OS root. "
            "Back up this file - loss means the audit chain cannot be verified.",
            key_file,
        )
        _audit_key_cache = generated
        return _audit_key_cache


def _ts_after(entry_ts: str, since_ts: str) -> bool:
    """Return True if ``entry_ts`` is at or after ``since_ts``.

    Parses both as ISO-8601 datetimes (handling ``Z`` suffix and offsets) so
    mixed timezone formats compare correctly. Falls back to string comparison
    if either value fails to parse.
    """
    try:
        from datetime import datetime as _dt

        def _parse(ts: str) -> _dt:
            # Normalize trailing Z to +00:00 for fromisoformat.
            if ts.endswith("Z"):
                ts = ts[:-1] + "+00:00"
            parsed = _dt.fromisoformat(ts)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed

        return _parse(entry_ts) >= _parse(since_ts)
    except (ValueError, TypeError):
        return entry_ts >= since_ts


class AuditLogger:
    """Append-only, HMAC hash-chained audit log for policy, budget, and workflow events.

    Every entry stores ``prev_hash`` (the hash of the preceding entry) and
    ``hash`` (HMAC-SHA-256 of its own canonical JSON excluding the ``hash``
    field, keyed via ``_get_audit_key``). The first entry's ``prev_hash``
    is the genesis hash (64 zeros).
    """

    _MAX_LOG_SIZE = 100 * 1024 * 1024  # 100 MB
    _MAX_ROTATED = 5
    _DEFAULT_RETENTION_DAYS = 183  # ~6 months (EU AI Act minimum post-deployment)

    def __init__(self, root: Path, signer: Any | None = None) -> None:
        self.root = root
        self.signer = signer
        self.log_file = root / "state" / "audit.log"
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        # Cache last hash in memory to avoid O(n) file scan on every log() call.
        # Initialized lazily on first use; carried across rotation.
        self._cached_last_hash: str | None = None
        self._cache_lock = threading.Lock()
        # Dropped-write counter: fail-open writes are counted (never silent).
        self.dropped = 0
        # Retention period. Default: 183 days (~6 months).
        # Precedence: explicit AIZEE_AUDIT_RETENTION_DAYS env var wins over
        # the settings override layer (``audit.retention_days``); settings
        # apply only when the env var is absent. Set either to 0 to disable
        # automatic purge entirely.
        self._retention_from_env = "AIZEE_AUDIT_RETENTION_DAYS" in os.environ
        try:
            self._retention_days = int(os.environ.get("AIZEE_AUDIT_RETENTION_DAYS", self._DEFAULT_RETENTION_DAYS))
        except ValueError:
            self._retention_days = self._DEFAULT_RETENTION_DAYS

    @property
    def retention_days(self) -> int:
        """Public accessor for the retention period (settings override layer)."""
        return self._retention_days

    @retention_days.setter
    def retention_days(self, days: int) -> None:
        self._retention_days = int(days)

    def _purge_expired_rotations(self) -> None:
        """Delete rotated audit logs older than the retention period.

        EU AI Act Article 19(2) requires retaining logs for at least 6 months
        post-deployment. This method purges only files OLDER than the retention
        period - never the active log or files within retention.

        Set ``AIZEE_AUDIT_RETENTION_DAYS=0`` to disable automatic purge
        (logs retained indefinitely until manually managed).
        Called on every ``log()`` call (cheap: stat-only, no read).
        """
        if self._retention_days <= 0:
            return  # Purge disabled - retain indefinitely
        try:
            cutoff = datetime.now(timezone.utc).timestamp() - (self._retention_days * 86400)
            for i in range(1, self._MAX_ROTATED + 10):
                rotated = self.log_file.with_suffix(f".log.{i}")
                if rotated.exists() and rotated.stat().st_mtime < cutoff:
                    rotated.unlink()
                    _logger.warning(
                        "Purged expired audit log %s (older than %d days). "
                        "Set AIZEE_AUDIT_RETENTION_DAYS=0 to retain indefinitely.",
                        rotated.name, self._retention_days,
                    )
        except OSError as exc:
            _logger.warning("Audit log purge failed: %s", exc)

    def _rotate_if_needed(self) -> None:
        """Rotate the audit log if it exceeds the max size.

        Chain continuity: the new file's first entry links to the last hash
        of the rotated file (cached before rename), so the HMAC chain
        survives rotation instead of restarting at genesis.
        """
        try:
            if self.log_file.exists() and self.log_file.stat().st_size > self._MAX_LOG_SIZE:
                # Capture the chain tip BEFORE rename so the new file continues it.
                with self._cache_lock:
                    tip = self._cached_last_hash or self._last_hash_nolock()
                # Rotate: audit.log -> audit.log.1, audit.log.1 -> audit.log.2, etc.
                for i in range(self._MAX_ROTATED - 1, 0, -1):
                    old = self.log_file.with_suffix(f".log.{i}")
                    new = self.log_file.with_suffix(f".log.{i + 1}")
                    if old.exists():
                        old.rename(new)
                rotated = self.log_file.with_suffix(".log.1")
                self.log_file.rename(rotated)
                _logger.info("Audit log rotated to %s (chain tip %s...)", rotated.name, tip[:12])
                # Seed the new file's chain from the rotated tip.
                with self._cache_lock:
                    self._cached_last_hash = tip
        except OSError as exc:
            # L2: log rotation failures so operators notice disk/permission
            # issues instead of silently losing the audit trail.
            _logger.warning("Audit log rotation failed: %s", exc)

    def _redact(self, value: Any, key_name: str = "") -> Any:
        """Redact sensitive values - delegates to the shared module function.

        Kept as a method so existing subclass/test call sites stay valid;
        the logic itself lives in :func:`redact_sensitive` so every event
        sink (audit, telemetry) applies identical hygiene.
        """
        return redact_sensitive(value, key_name)

    def _last_hash(self) -> str:
        """Return the hash of the last entry in the log, or genesis if empty.

        Uses in-memory cache for O(1) after first read; falls back to
        tail-scan only on cache-miss (first init or after rotation).

        The tail-scan reads the last line in full by scanning backward for the
        final newline, growing the read window up to the whole file. This
        avoids the previous 8KB cap which truncated large JSON records
        (>8KB) mid-entry, causing ``json.loads`` to fail and silently breaking
        the hash chain (returning genesis instead of the real last hash).
        """
        with self._cache_lock:
            if self._cached_last_hash is not None:
                return self._cached_last_hash
            return self._last_hash_nolock()

    def _last_hash_nolock(self) -> str:
        """Tail-scan for the last hash. Caller must hold ``_cache_lock``."""
        if not self.log_file.exists():
            return _GENESIS_HASH
        last_line: str | None = None
        try:
            with self.log_file.open("rb") as f:
                f.seek(0, 2)
                size = f.tell()
                if size == 0:
                    return _GENESIS_HASH
                # Scan backward from EOF to find the last complete line.
                # Start with 8KB but grow up to the full file size if the last
                # record is larger than the initial window.
                window = min(size, 8192)
                pos = size - window
                while True:
                    f.seek(pos)
                    chunk = f.read(size - pos).decode("utf-8", errors="ignore")
                    lines = [ln.strip() for ln in chunk.splitlines() if ln.strip()]
                    # lines[-1] is complete only when a record boundary precedes
                    # it (a "\n" before the trailing newline/EOF) or the whole
                    # file was read (pos == 0). Otherwise the read started
                    # mid-record and the single returned line is truncated.
                    if lines and (pos == 0 or "\n" in chunk.rstrip("\r\n")):
                        last_line = lines[-1]
                        break
                    # No complete line in this window; grow toward the start.
                    if pos == 0:
                        break
                    window = min(size, window * 4)
                    pos = max(0, size - window)
        except OSError:
            # Fallback to full scan on error
            with self.log_file.open("r", encoding="utf-8") as fh:
                for line in fh:
                    stripped = line.strip()
                    if stripped:
                        last_line = stripped
        if last_line is None:
            return _GENESIS_HASH
        try:
            entry = json.loads(last_line)
            h = str(entry.get("hash", _GENESIS_HASH))
            # Caller holds _cache_lock - assign directly (never re-acquire;
            # threading.Lock is not re-entrant and would deadlock).
            self._cached_last_hash = h
            return h
        except (json.JSONDecodeError, KeyError):
            return _GENESIS_HASH

    @staticmethod
    def _compute_hash(entry: dict[str, Any]) -> str:
        """Compute HMAC-SHA-256 hash of an entry excluding the ``hash`` field (B6).

        Uses a secret key (from ``_get_audit_key``) so that an attacker who
        can read the log but not the key cannot forge a valid chain link.
        """
        payload = {
            k: v for k, v in entry.items()
            if k not in ("hash", "sig", "sig_alg", "sig_ts", "sig_pub")
        }
        canonical = json.dumps(payload, sort_keys=True, default=str)
        key = _get_audit_key()
        return hmac.new(key, canonical.encode("utf-8"), hashlib.sha256).hexdigest()

    def _sign_entry(self, entry: dict[str, Any]) -> None:
        """Attach an asymmetric signature over the entry's chain hash (P1.2).

        Signs ``entry["hash"]`` so each link is authenticated by the signing
        key, on top of the symmetric HMAC chain. Signature fields are added
        after hashing and are excluded from ``_compute_hash`` so the chain
        math is unchanged. Signing failures degrade to an unsigned entry —
        never block the audit write.
        """
        if self.signer is None:
            return
        try:
            result = self.signer.sign(str(entry["hash"]).encode("utf-8"))
        except Exception as exc:
            _logger.warning("audit entry signing failed (entry left unsigned): %s", exc)
            return
        if not result.signature:
            return
        entry["sig"] = result.signature.hex()
        entry["sig_alg"] = result.scheme.value
        entry["sig_ts"] = str(result.timestamp)
        if result.public_key is not None:
            entry["sig_pub"] = result.public_key.hex()

    def log(self, event_type: str, details: dict[str, Any]) -> None:
        """Append a new hash-chained entry to the audit log.

        Fail-closed by default: if the audit log cannot be written (disk full,
        permission error, etc.), the error is raised. Dropped writes increment
        ``self.dropped`` (visible via ``stats()``) so audit loss is never silent.
        Set ``AIZEE_AUDIT_STRICT=0`` to enable fail-open mode (log but do not
        raise - useful for dev/observability-only deployments).
        """
        with self._lock:
            try:
                self._rotate_if_needed()
                self._purge_expired_rotations()
                prev_hash = self._last_hash()
                entry: dict[str, Any] = {
                    "ts": datetime.now(timezone.utc).isoformat(),
                    "type": event_type,
                    "details": self._redact(details),
                    "prev_hash": prev_hash,
                }
                entry["hash"] = self._compute_hash(entry)
                self._sign_entry(entry)
                with self.log_file.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, default=str) + "\n")
                    f.flush()
                    with contextlib.suppress(OSError):
                        os.fsync(f.fileno())
                # Update cache with the new hash for O(1) next call
                with self._cache_lock:
                    self._cached_last_hash = entry["hash"]
            except OSError as exc:
                self.dropped += 1
                _logger.error(
                    "Audit log write failed (fail-open, dropped=%d): %s - event_type=%s",
                    self.dropped, exc, event_type,
                )
                if os.environ.get("AIZEE_AUDIT_STRICT", "1") == "1":
                    raise

    def stats(self) -> dict[str, Any]:
        """Return audit health stats (entries are counted lazily)."""
        return {"log_file": str(self.log_file), "dropped": self.dropped}

    def log_admission(self, record: dict[str, Any]) -> None:
        """Append an admission event with identity keys (Hazem R1-R15).

        Stores the four identity keys (context_hash, runtime_key, output_key,
        promotion lineage) so an incident can be replayed from evidence
        records without retaining raw sensitive payloads. Sensitive keys
        are redacted via ``_redact`` before hashing.
        """
        details = {
            "request_id": record.get("request_id", ""),
            "context_hash": record.get("context_hash", ""),
            "runtime_key": record.get("runtime_key", ""),
            "output_key": record.get("output_key", ""),
            "stop_reason": record.get("stop_reason", ""),
            "schema_valid": record.get("schema_valid", False),
            "evidence_coverage": record.get("evidence_coverage", 0.0),
            "policy_verdict": record.get("policy_verdict", ""),
            "admission_policy": record.get("admission_policy", ""),
            "decision": record.get("decision", ""),
            "reason_code": record.get("reason_code", ""),
            "tenant_id": record.get("tenant_id", ""),
        }
        self.log("admission", details)

    def log_authorization(self, record: dict[str, Any]) -> None:
        """Append an authorization decision event (Hazem zero-trust PDP/PEP).

        Stores the authorization tuple hash, decision, obligations, and
        receipt linkage so an auditor can reconstruct proposal, decision,
        and consequence from evidence.
        """
        details = {
            "decision_id": record.get("decision_id", ""),
            "tuple_hash": record.get("tuple_hash", ""),
            "subject_id": record.get("subject_id", ""),
            "tenant_id": record.get("tenant_id", ""),
            "workload_id": record.get("workload_id", ""),
            "operation_id": record.get("operation_id", ""),
            "target_id": record.get("target_id", ""),
            "decision": record.get("decision", ""),
            "reason": record.get("reason", ""),
            "obligations": record.get("obligations", []),
            "idempotency_key": record.get("idempotency_key", ""),
            "receipt_id": record.get("receipt_id", ""),
        }
        self.log("authorization", details)

    def verify_chain(self) -> dict[str, Any]:
        """Verify the integrity of the HMAC hash chain (B6).

        Walks the audit log and verifies each entry's HMAC and prev_hash
        linkage. Logs errors but does not crash.

        Returns a dict with ``valid`` (bool), ``entries_checked`` (int),
        and ``broken_at`` (int | None, the 0-based index of the first
        broken link, or ``None`` if the chain is intact), plus signature
        counters: ``signatures_checked``, ``signatures_failed``, and
        ``unsigned_entries`` (entries written before signing was wired or
        with signing degraded are counted, not treated as failures), and
        ``legacy_entries`` — a leading run of entries written before hash
        chaining shipped (no ``prev_hash``/``hash`` fields). A legacy
        prefix is reported honestly (those entries are unverifiable by
        design); an unchained entry *after* the chain has started is a
        hole and still breaks verification.
        ``valid`` is False when the chain is broken OR any checked
        signature fails to verify.
        """
        if not self.log_file.exists():
            return {
                "valid": True, "entries_checked": 0, "broken_at": None,
                "signatures_checked": 0, "signatures_failed": 0,
                "signatures_unchecked": 0, "unsigned_entries": 0,
                "legacy_entries": 0,
            }
        expected_prev = _GENESIS_HASH
        idx = 0
        checked = 0
        broken_at: int | None = None
        signatures_checked = 0
        signatures_failed = 0
        signatures_unchecked = 0
        unsigned_entries = 0
        legacy_entries = 0
        chain_started = False
        try:
            with self.log_file.open("r", encoding="utf-8") as f:
                for line in f:
                    stripped = line.strip()
                    if not stripped:
                        continue
                    try:
                        entry = json.loads(stripped)
                    except json.JSONDecodeError as exc:
                        _logger.error(
                            "Audit chain broken at entry %d: JSON decode error: %s",
                            idx, exc,
                        )
                        broken_at = broken_at if broken_at is not None else idx
                        break
                    if "hash" not in entry or "prev_hash" not in entry:
                        if chain_started:
                            _logger.error(
                                "Audit chain broken at entry %d: missing chain "
                                "fields after chain start (tamper or truncated write)",
                                idx,
                            )
                            broken_at = broken_at if broken_at is not None else idx
                            break
                        legacy_entries += 1
                        idx += 1
                        continue
                    chain_started = True
                    # Check prev_hash linkage
                    if entry.get("prev_hash") != expected_prev:
                        _logger.error(
                            "Audit chain broken at entry %d: prev_hash mismatch "
                            "(expected %s, got %s)",
                            idx, expected_prev, entry.get("prev_hash"),
                        )
                        broken_at = broken_at if broken_at is not None else idx
                        break
                    # Recompute and verify HMAC
                    recomputed = self._compute_hash(entry)
                    if recomputed != entry.get("hash"):
                        _logger.error(
                            "Audit chain broken at entry %d: HMAC mismatch "
                            "(recomputed %s, stored %s)",
                            idx, recomputed, entry.get("hash"),
                        )
                        broken_at = broken_at if broken_at is not None else idx
                        break
                    sig_status = self._verify_entry_signature(entry)
                    if sig_status == "ok":
                        signatures_checked += 1
                    elif sig_status == "fail":
                        signatures_failed += 1
                        _logger.error("Audit signature invalid at entry %d", idx)
                    elif sig_status == "unchecked":
                        signatures_unchecked += 1
                    else:
                        unsigned_entries += 1
                    expected_prev = str(entry.get("hash", ""))
                    idx += 1
                    checked += 1
        except OSError as exc:
            _logger.error("Audit chain verification failed (I/O error): %s", exc)
            return {
                "valid": False, "entries_checked": checked, "broken_at": broken_at,
                "signatures_checked": signatures_checked,
                "signatures_failed": signatures_failed,
                "signatures_unchecked": signatures_unchecked,
                "unsigned_entries": unsigned_entries,
                "legacy_entries": legacy_entries,
            }
        if broken_at is not None:
            _logger.warning(
                "Audit chain integrity check FAILED at entry %d (%d entries checked)",
                broken_at, checked,
            )
        else:
            _logger.info("Audit chain integrity OK (%d entries checked)", checked)
        if signatures_failed:
            _logger.warning("Audit signature check FAILED (%d invalid signatures)", signatures_failed)
        return {
            "valid": broken_at is None and signatures_failed == 0,
            "entries_checked": checked,
            "broken_at": broken_at,
            "signatures_checked": signatures_checked,
            "signatures_failed": signatures_failed,
            "signatures_unchecked": signatures_unchecked,
            "unsigned_entries": unsigned_entries,
            "legacy_entries": legacy_entries,
        }

    def _verify_entry_signature(self, entry: dict[str, Any]) -> str:
        """Verify an entry's asymmetric signature.

        Returns ``"ok"``, ``"fail"``, or ``"unsigned"`` (no signature
        attached). Ed25519 entries verify against the public key embedded
        in the entry — no private-key access needed. ``hmac_sha512``
        entries need the symmetric key, so they verify only when this
        logger was constructed with a signer; otherwise ``"unchecked"``.
        """
        sig = entry.get("sig")
        if not sig:
            return "unsigned"
        alg = entry.get("sig_alg")
        try:
            payload = str(entry["hash"]).encode("utf-8") + b"|" + str(entry["sig_ts"]).encode("utf-8")
            if alg == "ed25519":
                from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

                Ed25519PublicKey.from_public_bytes(bytes.fromhex(str(entry["sig_pub"]))).verify(
                    bytes.fromhex(str(sig)), payload
                )
                return "ok"
            if alg == "hmac_sha512":
                if self.signer is None:
                    return "unchecked"
                ok = bool(self.signer.verify(payload, bytes.fromhex(str(sig)), None))
                return "ok" if ok else "fail"
            return "unchecked"
        except Exception:
            return "fail"

    def read_entries(
        self,
        event_type: str | None = None,
        limit: int = 50,
        since: str | None = None,
    ) -> list[dict[str, Any]]:
        """Read audit log entries with optional filtering.

        Args:
            event_type: Filter by event type (e.g., 'policy', 'budget').
            limit: Maximum number of entries to return (most recent first).
            since: ISO timestamp - only entries after this time are returned.
        """
        if not self.log_file.exists():
            return []
        entries: list[dict[str, Any]] = []
        with self.log_file.open("r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    entry = json.loads(stripped)
                except json.JSONDecodeError:
                    continue
                if event_type and entry.get("type") != event_type:
                    continue
                # L3: compare timestamps as datetime objects, not raw strings,
                # so mixed timezone formats (Z vs +00:00 vs local) compare
                # correctly. Fall back to string comparison on parse failure.
                if since:
                    entry_ts = entry.get("ts", "")
                    if not _ts_after(entry_ts, since):
                        continue
                entries.append(entry)
        return list(reversed(entries[-limit:]))
