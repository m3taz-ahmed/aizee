"""Comprehensive tests for memory/vector.py using mocks for turbovec and sentence-transformers."""

from __future__ import annotations

import json
import shutil
import tempfile
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

import memory.vector as vector_module
from memory.vector import Embedder, VectorMemory, _mem_id_to_uint64

# ---------------------------------------------------------------------------
# _mem_id_to_uint64
# ---------------------------------------------------------------------------


class TestMemIdToUint64:
    def test_valid_uuid_string(self):
        uid = str(uuid.uuid4())
        result = _mem_id_to_uint64(uid)
        assert isinstance(result, int)
        assert 0 <= result < 2**64

    def test_non_uuid_uses_hash_fallback(self):
        result = _mem_id_to_uint64("not-a-uuid-string")
        assert isinstance(result, int)
        assert 0 <= result < 2**64

    def test_fallback_hash_stable_across_interpreters(self):
        """Fallback must not use salted hash(): same value in any process."""
        import subprocess
        import sys

        code = (
            "from memory.vector import _mem_id_to_uint64;"
            "print(_mem_id_to_uint64('not-a-uuid-string'))"
        )
        results = set()
        for _ in range(2):
            out = subprocess.run(
                [sys.executable, "-c", code], capture_output=True, text=True, timeout=60
            )
            assert out.returncode == 0
            results.add(out.stdout.strip())
        assert len(results) == 1

    def test_empty_string_uses_hash_fallback(self):
        result = _mem_id_to_uint64("")
        assert isinstance(result, int)

    def test_same_id_same_result(self):
        uid = str(uuid.uuid4())
        assert _mem_id_to_uint64(uid) == _mem_id_to_uint64(uid)

    def test_different_ids_usually_different(self):
        id1 = str(uuid.uuid4())
        id2 = str(uuid.uuid4())
        assert _mem_id_to_uint64(id1) != _mem_id_to_uint64(id2)


# ---------------------------------------------------------------------------
# Helpers - build mocked VectorMemory
# ---------------------------------------------------------------------------


def _make_index_mock() -> MagicMock:
    """Return a mock turbovec IdMapIndex."""
    idx = MagicMock()
    idx.search.return_value = (
        np.array([[0.95, 0.80, 0.70, 0.60, 0.50]], dtype=np.float32),
        np.array([[1, 2, 3, 4, 5]], dtype=np.uint64),
    )
    return idx


def _make_st_mock() -> MagicMock:
    """Return a mock SentenceTransformer instance."""
    st = MagicMock()
    st.encode.return_value = np.zeros((1, 384), dtype=np.float32)
    return st


def _tmp() -> Path:
    return Path(tempfile.mkdtemp(prefix="aizee_vec_"))


def _mock_vm(tmp: Path, index_mock: MagicMock | None = None) -> VectorMemory:
    """Construct VectorMemory with fully mocked internals."""
    idx = index_mock or _make_index_mock()
    st_instance = _make_st_mock()

    mock_st_cls = MagicMock(return_value=st_instance)
    mock_idx_cls = MagicMock()
    mock_idx_cls.return_value = idx
    mock_idx_cls.load.return_value = idx

    with (
        patch.object(vector_module, "SentenceTransformer", mock_st_cls),
        patch.object(vector_module, "IdMapIndex", mock_idx_cls),
    ):
        vm = VectorMemory(tmp)
        vm.index = idx
        vm.embedder.model = st_instance

    return vm


# ---------------------------------------------------------------------------
# Embedder
# ---------------------------------------------------------------------------


class TestEmbedder:
    def test_embed_with_model(self):
        st_instance = _make_st_mock()
        mock_st_cls = MagicMock(return_value=st_instance)
        with patch.object(vector_module, "SentenceTransformer", mock_st_cls):
            emb = Embedder()
            result = emb.embed(["hello world"])
        assert result.shape[1] == 384

    def test_embed_without_model_raises(self):
        with (
            patch.object(vector_module, "SentenceTransformer", None),
            patch.object(vector_module, "FastTextEmbedding", None),
        ):
            emb = Embedder()
            emb.model = None
            with pytest.raises(RuntimeError, match="not available"):
                emb.embed(["test"])

    def test_is_available_true(self):
        st_instance = _make_st_mock()
        mock_st_cls = MagicMock(return_value=st_instance)
        with patch.object(vector_module, "SentenceTransformer", mock_st_cls):
            emb = Embedder()
            assert emb.is_available() is True

    def test_is_available_false_when_no_model(self):
        with (
            patch.object(vector_module, "SentenceTransformer", None),
            patch.object(vector_module, "FastTextEmbedding", None),
        ):
            emb = Embedder()
            assert emb.is_available() is False

    def test_reset_singleton_clears_cached_model(self, monkeypatch):
        """Lines 75-76: _reset_singleton sets _singleton and _singleton_model_name to None."""
        monkeypatch.setenv("AIZEE_EMBEDDER", "st")
        st_instance = _make_st_mock()
        mock_st_cls = MagicMock(return_value=st_instance)
        with patch.object(vector_module, "SentenceTransformer", mock_st_cls):
            emb = Embedder()
            emb.embed(["trigger lazy load"])  # model loads lazily on first embed
            # Singleton should be set after first embed
            assert Embedder._singleton is not None
            assert Embedder._singleton_model_name is not None
        # Reset
        Embedder._reset_singleton()
        assert Embedder._singleton is None
        assert Embedder._singleton_model_name is None


# ---------------------------------------------------------------------------
# VectorMemory - is_available
# ---------------------------------------------------------------------------


class TestVectorMemoryAvailability:
    def test_is_available_false_when_no_index_class(self):
        tmp = _tmp()
        try:
            with patch.object(vector_module, "IdMapIndex", None):
                vm = VectorMemory(tmp)
            assert vm.is_available() is False
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_is_available_true_with_mocked_index(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            assert vm.is_available() is True
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# VectorMemory - add / add_batch
# ---------------------------------------------------------------------------


class TestVectorMemoryAdd:
    def test_add_single(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            uid = str(uuid.uuid4())
            vm.add(uid, "test text")
            assert vm.index.add_with_ids.called
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_add_batch_persists_index(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            ids = [str(uuid.uuid4()) for _ in range(3)]
            texts = ["text one", "text two", "text three"]
            vm.add_batch(ids, texts)
            assert vm.index.write.called
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_add_batch_empty_is_noop(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            vm.add_batch([], [])
            vm.index.add_with_ids.assert_not_called()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_add_batch_updates_id_map(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            uid = str(uuid.uuid4())
            vm.add_batch([uid], ["some text"])
            u64 = _mem_id_to_uint64(uid)
            assert str(u64) in vm.id_map
            assert vm.id_map[str(u64)] == uid
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_add_batch_embed_error_is_swallowed(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            vm.embedder.model = None  # causes RuntimeError in embed()
            uid = str(uuid.uuid4())
            with (
                patch.object(vector_module, "SentenceTransformer", None),
                patch.object(vector_module, "FastTextEmbedding", None),
            ):
                vm.add_batch([uid], ["text"])  # should not raise
            vm.index.add_with_ids.assert_not_called()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# VectorMemory - search
# ---------------------------------------------------------------------------


class TestVectorMemorySearch:
    def test_search_returns_results(self):
        tmp = _tmp()
        try:
            uid = str(uuid.uuid4())
            u64 = _mem_id_to_uint64(uid)

            idx_mock = _make_index_mock()
            idx_mock.search.return_value = (
                np.array([[0.95]], dtype=np.float32),
                np.array([[u64]], dtype=np.uint64),
            )

            vm = _mock_vm(tmp, idx_mock)
            vm.id_map[str(u64)] = uid

            results = vm.search("query text", k=1)
            assert len(results) == 1
            assert results[0]["id"] == uid
            assert results[0]["score"] == pytest.approx(0.95, abs=0.01)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_search_skips_unknown_u64(self):
        """u64 not in id_map is silently skipped."""
        tmp = _tmp()
        try:
            idx_mock = _make_index_mock()
            idx_mock.search.return_value = (
                np.array([[0.9]], dtype=np.float32),
                np.array([[99999999]], dtype=np.uint64),
            )
            vm = _mock_vm(tmp, idx_mock)
            # id_map is empty
            assert vm.search("query", k=1) == []
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_search_unavailable_returns_empty(self):
        tmp = _tmp()
        try:
            with patch.object(vector_module, "IdMapIndex", None):
                vm = VectorMemory(tmp)
            assert vm.search("query") == []
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_search_embed_error_returns_empty(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            vm.embedder.model = None
            assert vm.search("query") == []
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_search_with_allowlist(self):
        """ids allowlist is passed through to index.search."""
        tmp = _tmp()
        try:
            uid1 = str(uuid.uuid4())
            uid2 = str(uuid.uuid4())
            u64_1 = _mem_id_to_uint64(uid1)

            idx_mock = _make_index_mock()
            idx_mock.search.return_value = (
                np.array([[0.9]], dtype=np.float32),
                np.array([[u64_1]], dtype=np.uint64),
            )
            vm = _mock_vm(tmp, idx_mock)
            vm.id_map[str(u64_1)] = uid1
            vm.id_map[str(_mem_id_to_uint64(uid2))] = uid2

            vm.search("query", k=1, ids=[uid1])
            call_kwargs = idx_mock.search.call_args[1]
            assert call_kwargs.get("allowlist") is not None
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_search_with_empty_allowlist_returns_empty(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            assert vm.search("query", k=5, ids=[]) == []
            vm.index.search.assert_not_called()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_search_with_ids_not_in_map_returns_empty(self):
        """Line 146: ids provided but none present in id_map -> return []."""
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            # id_map is empty, so no u64s will be present
            uid = str(uuid.uuid4())
            assert vm.search("query", k=5, ids=[uid]) == []
            vm.index.search.assert_not_called()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# VectorMemory - remove / remove_batch
# ---------------------------------------------------------------------------


class TestVectorMemoryRemove:
    def test_remove_single(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            uid = str(uuid.uuid4())
            u64 = _mem_id_to_uint64(uid)
            vm.id_map[str(u64)] = uid
            vm.remove(uid)
            assert str(u64) not in vm.id_map
            vm.index.remove.assert_called_once()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_remove_batch_empty_is_noop(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            vm.remove_batch([])
            vm.index.remove.assert_not_called()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_remove_batch_clears_id_map(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            ids = [str(uuid.uuid4()), str(uuid.uuid4())]
            for uid in ids:
                u64 = _mem_id_to_uint64(uid)
                vm.id_map[str(u64)] = uid
            vm.remove_batch(ids)
            for uid in ids:
                assert str(_mem_id_to_uint64(uid)) not in vm.id_map
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_remove_batch_writes_index(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            uid = str(uuid.uuid4())
            u64 = _mem_id_to_uint64(uid)
            vm.id_map[str(u64)] = uid
            vm.remove_batch([uid])
            vm.index.write.assert_called()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_remove_unavailable_is_noop(self):
        tmp = _tmp()
        try:
            with patch.object(vector_module, "IdMapIndex", None):
                vm = VectorMemory(tmp)
            vm.remove("some-id")  # should not raise
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# VectorMemory - persistence (save_map / load_or_create)
# ---------------------------------------------------------------------------


class TestVectorMemoryPersistence:
    def test_save_and_reload_id_map(self):
        tmp = _tmp()
        try:
            vm = _mock_vm(tmp)
            uid = str(uuid.uuid4())
            u64 = _mem_id_to_uint64(uid)
            vm.id_map[str(u64)] = uid
            vm._save_map()

            map_path = tmp / "brain" / "vector_id_map.json"
            assert map_path.exists()
            data = json.loads(map_path.read_text())
            assert data.get(str(u64)) == uid
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_load_or_create_loads_existing_index(self):
        """Cover line 75: IdMapIndex.load() branch when index file exists."""
        tmp = _tmp()
        try:
            st_instance = _make_st_mock()
            mock_st_cls = MagicMock(return_value=st_instance)
            idx = _make_index_mock()
            mock_idx_cls = MagicMock()
            mock_idx_cls.return_value = MagicMock()  # fresh index (not used)
            mock_idx_cls.load.return_value = idx

            # Simulate existing index file
            db_dir = tmp / "brain"
            db_dir.mkdir(parents=True, exist_ok=True)
            index_path = db_dir / "vector_memory.tvim"
            index_path.write_bytes(b"fake_index_bytes")  # file must exist

            with (
                patch.object(vector_module, "SentenceTransformer", mock_st_cls),
                patch.object(vector_module, "IdMapIndex", mock_idx_cls),
            ):
                VectorMemory(tmp)

            # Should have called load() not the constructor
            mock_idx_cls.load.assert_called_once_with(str(index_path))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_load_or_create_loads_existing_map(self):
        """Cover lines 79-80: id_map loaded from file when map_path exists."""
        tmp = _tmp()
        try:
            st_instance = _make_st_mock()
            mock_st_cls = MagicMock(return_value=st_instance)
            mock_idx_cls = MagicMock()
            mock_idx_cls.return_value = _make_index_mock()

            # Simulate existing map file with known content
            db_dir = tmp / "brain"
            db_dir.mkdir(parents=True, exist_ok=True)
            uid = str(uuid.uuid4())
            u64 = _mem_id_to_uint64(uid)
            (db_dir / "vector_id_map.json").write_text(
                json.dumps({str(u64): uid}), encoding="utf-8"
            )

            with (
                patch.object(vector_module, "SentenceTransformer", mock_st_cls),
                patch.object(vector_module, "IdMapIndex", mock_idx_cls),
            ):
                vm = VectorMemory(tmp)

            assert vm.id_map.get(str(u64)) == uid
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_search_empty_index_returns_empty(self):
        """Cover new n_results guard: turbovec returns shape(1,0) for empty index."""
        tmp = _tmp()
        try:
            idx_mock = _make_index_mock()
            # Simulate empty index: shape (1, 0)
            idx_mock.search.return_value = (
                np.empty((1, 0), dtype=np.float32),
                np.empty((1, 0), dtype=np.uint64),
            )
            vm = _mock_vm(tmp, idx_mock)
            results = vm.search("any query", k=5)
            assert results == []
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestCoverageRestore:
    """Re-cover lines lost when dead-module tests were removed."""

    def test_resolve_sentence_transformer_success(self):
        fake_cls = MagicMock(name="FakeSentenceTransformer")
        fake_mod = MagicMock(SentenceTransformer=fake_cls)
        with (
            patch.object(vector_module, "SentenceTransformer", vector_module._ST_UNSET),
            patch("importlib.import_module", return_value=fake_mod),
        ):
            vector_module._resolve_sentence_transformer()
            assert vector_module.SentenceTransformer is fake_cls
        with patch.object(vector_module, "SentenceTransformer", vector_module._ST_UNSET):
            vector_module._resolve_sentence_transformer()
            assert vector_module.SentenceTransformer is not vector_module._ST_UNSET

    def test_resolve_sentence_transformer_import_failure(self):
        with (
            patch.object(vector_module, "SentenceTransformer", vector_module._ST_UNSET),
            patch("importlib.import_module", side_effect=ImportError("no st")),
        ):
            vector_module._resolve_sentence_transformer()
            assert vector_module.SentenceTransformer is None

    def test_resolve_fastembed_import_failure(self):
        with (
            patch.object(vector_module, "FastTextEmbedding", vector_module._ST_UNSET),
            patch("importlib.import_module", side_effect=ImportError("no fe")),
        ):
            vector_module._resolve_fastembed()
            assert vector_module.FastTextEmbedding is None

    def test_corrupt_id_map_starts_empty(self):
        tmp = _tmp()
        try:
            (tmp / "brain").mkdir(parents=True)
            (tmp / "brain" / "vector_id_map.json").write_text("{bad json", encoding="utf-8")
            vm = _mock_vm(tmp)
            assert vm.id_map == {}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_incompatible_index_rebuilds_empty(self):
        """Cover the IdMapIndex.load failure path (141-146)."""
        tmp = _tmp()
        try:
            (tmp / "brain").mkdir(parents=True)
            (tmp / "brain" / "vector_memory.tvim").write_bytes(b"old-format")
            st_instance = _make_st_mock()
            mock_st_cls = MagicMock(return_value=st_instance)
            mock_idx_cls = MagicMock()
            mock_idx_cls.load.side_effect = ValueError("version mismatch")
            fresh_idx = MagicMock()
            mock_idx_cls.return_value = fresh_idx
            with (
                patch.object(vector_module, "SentenceTransformer", mock_st_cls),
                patch.object(vector_module, "IdMapIndex", mock_idx_cls),
            ):
                vm = VectorMemory(tmp)
            assert vm.index is fresh_idx
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# Embedder - fastembed backend + env selection
# ---------------------------------------------------------------------------


def _make_fe_mock():
    """Mock fastembed.TextEmbedding instance: .embed -> iterator of 384-d arrays."""
    inst = MagicMock()
    inst.embed = MagicMock(
        side_effect=lambda texts: iter(np.zeros((len(texts), 384), dtype=np.float32))
    )
    return inst


class TestEmbedderFastEmbed:
    def test_embed_backend_env_mapping(self, monkeypatch):
        monkeypatch.setenv("AIZEE_EMBEDDER", "st")
        assert vector_module._embed_backend() == "st"
        monkeypatch.setenv("AIZEE_EMBEDDER", "sentence-transformers")
        assert vector_module._embed_backend() == "st"
        monkeypatch.setenv("AIZEE_EMBEDDER", "fe")
        assert vector_module._embed_backend() == "fastembed"
        monkeypatch.setenv("AIZEE_EMBEDDER", "bogus")
        assert vector_module._embed_backend() == "auto"
        monkeypatch.delenv("AIZEE_EMBEDDER")
        assert vector_module._embed_backend() == "auto"

    def test_fastembed_used_when_st_missing(self):
        fe_inst = _make_fe_mock()
        fe_cls = MagicMock(return_value=fe_inst)
        with (
            patch.object(vector_module, "SentenceTransformer", None),
            patch.object(vector_module, "FastTextEmbedding", fe_cls),
        ):
            emb = Embedder()  # default name all-MiniLM-L6-v2 -> prefixed
            result = emb.embed(["hello"])
        fe_cls.assert_called_once_with(model_name="sentence-transformers/all-MiniLM-L6-v2")
        fe_inst.embed.assert_called_once()
        assert result.shape[1] == 384
        assert emb.backend == "fastembed"

    def test_fastembed_qualified_name_passthrough(self):
        fe_inst = _make_fe_mock()
        fe_cls = MagicMock(return_value=fe_inst)
        with (
            patch.object(vector_module, "SentenceTransformer", None),
            patch.object(vector_module, "FastTextEmbedding", fe_cls),
        ):
            emb = Embedder("BAAI/bge-small-en-v1.5")
            emb.embed(["x"])
        fe_cls.assert_called_once_with(model_name="BAAI/bge-small-en-v1.5")

    def test_forced_st_skips_fastembed(self, monkeypatch):
        monkeypatch.setenv("AIZEE_EMBEDDER", "st")
        with (
            patch.object(vector_module, "SentenceTransformer", None),
            patch.object(vector_module, "FastTextEmbedding", MagicMock()),
        ):
            emb = Embedder()
            with pytest.raises(RuntimeError, match="not available"):
                emb.embed(["x"])

    def test_forced_fastembed_skips_st(self, monkeypatch):
        monkeypatch.setenv("AIZEE_EMBEDDER", "fastembed")
        fe_inst = _make_fe_mock()
        fe_cls = MagicMock(return_value=fe_inst)
        st_cls = MagicMock()
        with (
            patch.object(vector_module, "SentenceTransformer", st_cls),
            patch.object(vector_module, "FastTextEmbedding", fe_cls),
        ):
            emb = Embedder()
            emb.embed(["x"])
        st_cls.assert_not_called()
        fe_cls.assert_called_once()
        assert emb.backend == "fastembed"

    def test_dim_not_overwritten_on_non_2d(self):
        st_instance = _make_st_mock()
        st_instance.encode = MagicMock(return_value=np.zeros(384, dtype=np.float32))
        mock_st_cls = MagicMock(return_value=st_instance)
        Embedder._reset_singleton()
        try:
            with patch.object(vector_module, "SentenceTransformer", mock_st_cls):
                emb = Embedder()
                emb.embed(["x"])
                assert emb.dim == 384  # unchanged — result was 1-D
        finally:
            Embedder._reset_singleton()


class TestDriverEmbedderOverrides:
    """drivers/*.json machine-profile effects on embedder selection."""

    def test_driver_pref_forces_backend(self, monkeypatch):
        import runtime.drivers

        monkeypatch.delenv("AIZEE_EMBEDDER", raising=False)
        monkeypatch.setattr(
            runtime.drivers, "embedder_preference", lambda *_a, **_k: "fastembed"
        )
        assert vector_module._embed_backend() == "fastembed"

    def test_driver_pref_exception_falls_back_auto(self, monkeypatch):
        import runtime.drivers

        monkeypatch.delenv("AIZEE_EMBEDDER", raising=False)

        def _boom(*_a, **_k):
            raise RuntimeError("drivers dir corrupt")

        monkeypatch.setattr(runtime.drivers, "embedder_preference", _boom)
        assert vector_module._embed_backend() == "auto"

    def test_driver_gpu_disabled_forces_cpu_device(self, monkeypatch):
        import runtime.drivers

        st_instance = _make_st_mock()
        st_cls = MagicMock(return_value=st_instance)
        monkeypatch.setattr(runtime.drivers, "gpu_enabled", lambda *_a, **_k: False)
        monkeypatch.delenv("AIZEE_EMBEDDER", raising=False)
        Embedder._reset_singleton()
        with patch.object(vector_module, "SentenceTransformer", st_cls):
            emb = Embedder()
            emb.embed(["x"])
        st_cls.assert_called_once_with("all-MiniLM-L6-v2", device="cpu")
        Embedder._reset_singleton()

    def test_driver_gpu_check_exception_uses_default_device(self, monkeypatch):
        import runtime.drivers

        st_instance = _make_st_mock()
        st_cls = MagicMock(return_value=st_instance)

        def _boom(*_a, **_k):
            raise RuntimeError("drivers unreadable")

        monkeypatch.setattr(runtime.drivers, "gpu_enabled", _boom)
        monkeypatch.delenv("AIZEE_EMBEDDER", raising=False)
        Embedder._reset_singleton()
        with patch.object(vector_module, "SentenceTransformer", st_cls):
            emb = Embedder()
            emb.embed(["x"])
        st_cls.assert_called_once_with("all-MiniLM-L6-v2")
        Embedder._reset_singleton()
