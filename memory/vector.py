#!/usr/bin/env python3
"""Optional vector memory backed by turbovec and sentence-transformers."""

from __future__ import annotations

import hashlib
import importlib
import json
import logging
import math
import os
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import config

np: Any
try:
    # Dynamic import keeps NumPy as an optional runtime boundary and prevents
    # mypy from parsing version-specific third-party stubs.
    np = importlib.import_module("numpy")
    _HAS_NUMPY = True
except ImportError:  # pragma: no cover
    np = None
    _HAS_NUMPY = False

logger = logging.getLogger(__name__)

_ST_UNSET: Any = object()
SentenceTransformer: Any = _ST_UNSET
FastTextEmbedding: Any = _ST_UNSET
IdMapIndex: Any = None

try:
    _turbovec: Any = importlib.import_module("turbovec")
    IdMapIndex = _turbovec.IdMapIndex
except (ImportError, AttributeError):  # pragma: no cover
    pass


def _resolve_sentence_transformer() -> None:
    """Resolve the ``SentenceTransformer`` class on first use.

    Importing ``sentence_transformers`` pulls in ``transformers`` + ``torch``
    (~7s cold on Windows), so it must not run at module import time — the root
    ``conftest.py`` imports :mod:`memory.store` (hence this module) on every
    pytest invocation. ``_ST_UNSET`` marks "not attempted"; ``None`` means the
    optional dependency is absent or was patched off by tests.
    """
    global SentenceTransformer
    if SentenceTransformer is not _ST_UNSET:
        return
    try:
        SentenceTransformer = importlib.import_module("sentence_transformers").SentenceTransformer
    except Exception as exc:  # absent or broken optional dependency
        logger.info("sentence_transformers unavailable: %s", exc)
        SentenceTransformer = None


def _resolve_fastembed() -> None:
    """Resolve ``fastembed.TextEmbedding`` on first use.

    fastembed runs ONNX-runtime embeddings — no torch, ~40 MB RAM footprint —
    which makes it the embedder of choice on constrained hardware (6 GB VRAM
    or CPU-only boxes) where sentence_transformers is unavailable.
    """
    global FastTextEmbedding
    if FastTextEmbedding is not _ST_UNSET:
        return
    try:
        FastTextEmbedding = importlib.import_module("fastembed").TextEmbedding
    except Exception as exc:  # absent or broken optional dependency
        logger.info("fastembed unavailable: %s", exc)
        FastTextEmbedding = None


def _embed_backend() -> str:
    """Embedder backend: env override, driver patch, or auto (st first)."""
    choice = os.environ.get("AIZEE_EMBEDDER", "auto").strip().lower()
    if choice in ("sentence-transformers", "st", "sentence"):
        return "st"
    if choice in ("fastembed", "fe"):
        return "fastembed"
    # Declarative machine-fingerprint override (drivers/*.json) — env wins.
    try:
        from runtime.drivers import embedder_preference

        pref = embedder_preference(config.discover_root() / "drivers")
        if pref:
            return pref
    except Exception as exc:  # drivers are best-effort, never block startup
        logger.debug("driver embedder preference unavailable: %s", exc)
    return "auto"


def _mem_id_to_uint64(mem_id: str) -> int:
    try:
        return int(uuid.UUID(mem_id).hex[:16], 16)
    except Exception:
        # blake2b is deterministic across processes; built-in hash() is
        # salted per process (PYTHONHASHSEED), which would orphan vectors
        # after restart.
        digest = hashlib.blake2b(mem_id.encode("utf-8"), digest_size=8).digest()
        return int.from_bytes(digest, "big")


class Embedder:
    """Local embedder with optional sentence-transformers.

    Uses a module-level singleton to avoid re-loading the SentenceTransformer
    model on every instantiation (saves ~3s per test). The model is loaded
    lazily on first :meth:`embed` call (or explicit :meth:`_ensure_model`),
    not at construction time, so creating an ``Embedder`` never triggers a
    network download or blocks on HuggingFace Hub.
    """

    _singleton: Any = None
    _singleton_model_name: str | None = None

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self.model: Any = None
        self.dim = 384
        self.backend: str | None = None

    def _ensure_model(self) -> None:
        """Load the embedding model on first use (lazy).

        Backend order for ``auto``: sentence-transformers, then fastembed
        (ONNX — the 6 GB-VRAM/torch-free path). ``AIZEE_EMBEDDER`` forces one.
        """
        if self.model is not None:
            return
        backend = _embed_backend()
        if backend in ("auto", "st"):
            _resolve_sentence_transformer()
            if SentenceTransformer is not None:
                # Reuse the singleton if the model name matches
                if Embedder._singleton is not None and Embedder._singleton_model_name == self.model_name:
                    self.model = Embedder._singleton
                else:
                    kwargs: dict[str, Any] = {}
                    try:
                        from runtime.drivers import gpu_enabled

                        if gpu_enabled(config.discover_root() / "drivers") is False:
                            kwargs["device"] = "cpu"
                    except Exception as exc:
                        logger.debug("driver gpu_enabled check unavailable: %s", exc)
                    self.model = SentenceTransformer(self.model_name, **kwargs)
                    Embedder._singleton = self.model
                    Embedder._singleton_model_name = self.model_name
                self.backend = "st"
                return
        if backend in ("auto", "fastembed"):
            _resolve_fastembed()
            if FastTextEmbedding is not None:
                name = (
                    self.model_name
                    if "/" in self.model_name
                    else f"sentence-transformers/{self.model_name}"
                )
                self.model = FastTextEmbedding(model_name=name)
                self.backend = "fastembed"

    def embed(self, texts: Sequence[str]) -> Any:
        self._ensure_model()
        if self.model is None:
            raise RuntimeError("Embedding model not available (sentence-transformers / fastembed).")
        if np is None:
            raise RuntimeError("numpy is required for embeddings but is not installed.")
        if self.backend == "fastembed":
            vectors = np.asarray(list(self.model.embed(list(texts))), dtype=np.float32)
        else:
            vectors = np.asarray(self.model.encode(list(texts)), dtype=np.float32)
        if vectors.ndim == 2:
            self.dim = int(vectors.shape[1])
        return vectors

    def is_available(self) -> bool:
        # Check without loading the model: resolves the optional imports once.
        _resolve_sentence_transformer()
        _resolve_fastembed()
        return SentenceTransformer is not None or FastTextEmbedding is not None

    @classmethod
    def _reset_singleton(cls) -> None:
        """Reset the model singleton. Useful for tests."""
        cls._singleton = None
        cls._singleton_model_name = None


class VectorMemory:
    """Vector memory index stored as `brain/vector_memory.tvim`."""

    def __init__(self, root: Path | None = None, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.root = root or config.discover_root()
        self.db_dir = self.root / "brain"
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.db_dir / "vector_memory.tvim"
        self.map_path = self.db_dir / "vector_id_map.json"
        self.embedder = Embedder(model_name)
        self.dim = self.embedder.dim
        self.index: Any = None
        self.id_map: dict[str, str] = {}
        if IdMapIndex is not None:
            self._load_or_create()

    def _load_or_create(self) -> None:
        if self.index_path.exists():
            try:
                self.index = IdMapIndex.load(str(self.index_path))
            except (OSError, ValueError, RuntimeError) as exc:
                # turbovec major upgrades can drop older index formats; the
                # index is derived data — rebuild empty and let ingest refill.
                logger.warning("Vector index incompatible (%s); rebuilding empty index", exc)
                self.index = IdMapIndex(dim=self.dim, bit_width=4)
                return
        else:
            self.index = IdMapIndex(dim=self.dim, bit_width=4)
        if self.map_path.exists():
            try:
                with self.map_path.open("r", encoding="utf-8") as f:
                    self.id_map = json.load(f)
            except (OSError, json.JSONDecodeError) as exc:
                logger.warning("Vector id-map unreadable (%s); starting empty", exc)
                self.id_map = {}

    def _save_map(self) -> None:
        # Atomic write: a crash mid-write must not corrupt vector_id_map.json.
        tmp = self.map_path.with_suffix(".json.tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(self.id_map, f)
        tmp.replace(self.map_path)

    def is_available(self) -> bool:
        return IdMapIndex is not None and self.index is not None

    def add(self, mem_id: str, text: str) -> None:
        self.add_batch([mem_id], [text])

    def add_batch(self, mem_ids: list[str], texts: list[str]) -> None:
        """Add a batch of memories and persist the index once."""
        if not self.is_available() or not mem_ids:
            return
        try:
            vector = self.embedder.embed(texts)
        except RuntimeError as exc:
            logger.warning("Vector embed failed for batch: %s", exc)
            return
        # guard-waive:assert-in-prod numpy availability is established before these paths — type narrowing witness
        assert np is not None  # narrowed for type checkers
        u64s = np.array([_mem_id_to_uint64(mid) for mid in mem_ids], dtype=np.uint64)
        for u64, mid in zip(u64s, mem_ids, strict=True):
            self.id_map[str(u64)] = mid
        self.index.add_with_ids(vector, u64s)
        self.index.write(str(self.index_path))
        self._save_map()

    def search(self, text: str, k: int = 5, ids: list[str] | None = None) -> list[dict[str, Any]]:
        """Search the vector index, optionally restricted to the given ids."""
        if not self.is_available():
            return []
        try:
            vector = self.embedder.embed([text])
        except RuntimeError as exc:
            logger.warning("Vector embed failed for query: %s", exc)
            return []
        allowlist = None
        if ids is not None:
            if not ids:
                return []
            u64s = [_mem_id_to_uint64(mid) for mid in ids]
            present = [u for u in u64s if str(int(u)) in self.id_map]
            if not present:
                return []
            # guard-waive:assert-in-prod numpy availability is established before these paths — type narrowing witness
            assert np is not None  # narrowed for type checkers
            allowlist = np.array(present, dtype=np.uint64)
        scores, ids_arr = self.index.search(vector, k=k, allowlist=allowlist)
        results = []
        # Turbovec may return fewer than k results (e.g., empty index -> shape (1,0))
        n_results = ids_arr.shape[1] if ids_arr.ndim >= 2 else 0
        for i in range(min(k, n_results)):
            u64 = str(int(ids_arr[0, i]))
            real_id = self.id_map.get(u64)
            if real_id is None:
                continue
            results.append({"id": real_id, "score": float(scores[0, i])})
        return results

    def remove(self, mem_id: str) -> None:
        self.remove_batch([mem_id])

    def remove_batch(self, mem_ids: list[str]) -> None:
        """Remove a batch of memories and persist the index once."""
        if not self.is_available() or not mem_ids:
            return
        # guard-waive:assert-in-prod numpy availability is established before these paths — type narrowing witness
        assert np is not None  # narrowed for type checkers
        u64s = np.array([_mem_id_to_uint64(mid) for mid in mem_ids], dtype=np.uint64)
        popped: list[tuple[str, str | None]] = []
        try:
            for u64 in u64s:
                key = str(u64)
                popped.append((key, self.id_map.pop(key, None)))
                self.index.remove(int(u64))
        except Exception:
            # Restore map entries so map/index cannot diverge on partial
            # failure. (Index-side partial removal is tolerated: unknown ids
            # are skipped at search time via the id_map lookup.)
            for key, old in popped:
                if old is not None:
                    self.id_map.setdefault(key, old)
            raise
        self.index.write(str(self.index_path))
        self._save_map()


# ---------------------------------------------------------------------------
# VectorStore - standalone in-memory vector store with hybrid-search support
# (Pattern from Weaviate/Qdrant: brute-force below threshold, indexed above,
#  filter-during-traversal for metadata constraints.)
# ---------------------------------------------------------------------------


class VectorStore:
    """In-memory vector store with brute-force and indexed search.

    Uses brute-force cosine similarity for small datasets (below
    ``full_scan_threshold``) and delegates to an indexed search for
    larger ones. Metadata filtering follows Qdrant's
    filter-during-traversal pattern: conditions are applied *during*
    scoring so filtered-out vectors never enter the top-k.

    Numpy is used when available; a pure-Python fallback is used
    otherwise so the store remains functional without the dependency.
    """

    def __init__(self, dim: int = 384, full_scan_threshold: int = 1000) -> None:
        self._dim = dim
        self._full_scan_threshold = full_scan_threshold
        self._vectors: list[list[float]] = []
        self._ids: list[str] = []
        self._metadata: list[dict[str, Any]] = []
        self._index: Any = None  # placeholder for an HNSW-like index

    def __len__(self) -> int:
        return len(self._vectors)

    @property
    def full_scan_threshold(self) -> int:
        return self._full_scan_threshold

    def add(
        self, mem_id: str, vector: list[float], metadata: dict[str, Any] | None = None,
    ) -> None:
        """Add a vector with an associated id and optional metadata."""
        self._vectors.append(list(vector))
        self._ids.append(mem_id)
        self._metadata.append(metadata or {})

    def search(
        self,
        query_vector: list[float],
        limit: int = 10,
        filter_metadata: dict[str, Any] | None = None,
    ) -> list[tuple[str, float]]:
        """Search for the top-k most similar vectors.

        Returns a list of ``(id, score)`` tuples sorted by descending
        cosine similarity. When the dataset is smaller than
        ``full_scan_threshold`` a brute-force scan is used; otherwise
        the indexed search path is taken.
        """
        if not self._vectors:
            return []
        if len(self._vectors) < self._full_scan_threshold:
            raw = self._brute_force_search(query_vector, limit, filter_metadata)
        else:
            raw = self._indexed_search(query_vector, limit, filter_metadata)
        return [(self._ids[i], score) for i, score in raw]

    # -- brute-force path -------------------------------------------------

    def _brute_force_search(
        self,
        query_vector: list[float],
        limit: int,
        filter_metadata: dict[str, Any] | None = None,
    ) -> list[tuple[int, float]]:
        """Brute-force cosine similarity over all stored vectors."""
        if not self._vectors:
            return []
        if _HAS_NUMPY:
            return self._numpy_brute_force(query_vector, limit, filter_metadata)
        return self._pure_python_brute_force(query_vector, limit, filter_metadata)

    def _numpy_brute_force(
        self,
        query_vector: list[float],
        limit: int,
        filter_metadata: dict[str, Any] | None,
    ) -> list[tuple[int, float]]:
        """Numpy-accelerated brute-force search."""
        # guard-waive:assert-in-prod numpy availability is established before these paths — type narrowing witness
        assert np is not None
        query = np.array(query_vector, dtype=np.float32)
        vectors = np.array(self._vectors, dtype=np.float32)
        norms = np.linalg.norm(vectors, axis=1)
        query_norm = np.linalg.norm(query)
        denom = norms * query_norm + 1e-8
        scores = (vectors @ query) / denom
        if filter_metadata:
            mask = self._apply_metadata_filter(filter_metadata)
            scores = scores * mask
        if limit <= 0:
            return []
        top_indices = np.argsort(scores)[-limit:][::-1]
        return [(int(i), float(scores[i])) for i in top_indices if scores[i] > 0]

    def _pure_python_brute_force(
        self,
        query_vector: list[float],
        limit: int,
        filter_metadata: dict[str, Any] | None,
    ) -> list[tuple[int, float]]:
        """Pure-Python fallback when numpy is unavailable."""
        scored: list[tuple[int, float]] = []
        for i, vec in enumerate(self._vectors):
            score = self._cosine_python(query_vector, vec)
            if filter_metadata and not self._matches_metadata(
                self._metadata[i], filter_metadata,
            ):
                score = 0.0
            if score > 0:
                scored.append((i, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:limit]

    @staticmethod
    def _cosine_python(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b, strict=True))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(y * y for y in b))
        if na == 0 or nb == 0:
            return 0.0
        return dot / (na * nb)

    # -- indexed path (mock HNSW) ----------------------------------------

    def _indexed_search(
        self,
        query_vector: list[float],
        limit: int,
        filter_metadata: dict[str, Any] | None = None,
    ) -> list[tuple[int, float]]:
        """Indexed search path for large datasets.

        The default implementation falls back to brute-force. Subclasses
        or tests can override this to plug in a real HNSW (or mock) index.
        """
        return self._brute_force_search(query_vector, limit, filter_metadata)

    # -- metadata filtering ----------------------------------------------

    def _apply_metadata_filter(
        self, filter_metadata: dict[str, Any],
    ) -> Any:
        """Build a numpy mask array for filter-during-traversal.

        Returns a float32 array where ``1.0`` indicates the vector
        matches all filter conditions and ``0.0`` indicates it should
        be excluded. Multiplying scores by this mask removes
        non-matching vectors during scoring rather than after top-k
        selection (Qdrant's filter-during-traversal pattern).
        """
        # guard-waive:assert-in-prod numpy availability is established before these paths — type narrowing witness
        assert np is not None
        mask = np.ones(len(self._vectors), dtype=np.float32)
        for i, meta in enumerate(self._metadata):
            if not self._matches_metadata(meta, filter_metadata):
                mask[i] = 0.0
        return mask

    @staticmethod
    def _matches_metadata(
        meta: dict[str, Any], conditions: dict[str, Any],
    ) -> bool:
        """Check whether *meta* satisfies all *conditions*.

        Supports equality (``{"key": value}``) and operator dicts:
        ``$eq``, ``$ne``, ``$gte``, ``$lte``, ``$gt``, ``$lt``, ``$in``.
        """
        for key, value in conditions.items():
            if key not in meta:
                return False
            field_val = meta[key]
            if isinstance(value, dict):
                if not VectorStore._check_operators(field_val, value):
                    return False
            elif field_val != value:
                return False
        return True

    @staticmethod
    def _check_operators(field_val: Any, ops: dict[str, Any]) -> bool:
        """Evaluate operator-style conditions against a field value.

        Unknown operators fail closed (return False) so a typo cannot
        silently match everything. ``$in`` requires an iterable operand.
        """
        for op, operand in ops.items():
            try:
                if op == "$eq":
                    match = field_val == operand
                elif op == "$ne":
                    match = field_val != operand
                elif op == "$gte":
                    match = bool(field_val >= operand)
                elif op == "$lte":
                    match = bool(field_val <= operand)
                elif op == "$gt":
                    match = bool(field_val > operand)
                elif op == "$lt":
                    match = bool(field_val < operand)
                elif op == "$in":
                    match = field_val in operand
                else:
                    return False
            except TypeError:
                return False
            if not match:
                return False
        return True
