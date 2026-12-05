import faiss
import numpy as np
import pytest
from PIL import Image

from engine import Engine, check_dimension, check_index, load_engine


def build_index(dimension=8):
    vectors = np.eye(3, dimension, dtype=np.float32)  # 3 vecteurs normalisés, comme MegaLoc
    index = faiss.IndexIDMap2(faiss.IndexFlatIP(dimension))
    index.add_with_ids(vectors, np.array([10, 20, 30], dtype=np.int64))
    return index, vectors


def test_engine_ranks_faiss_results_by_similarity():
    index, vectors = build_index()
    query = vectors[1] * 0.9 + vectors[2] * 0.1
    engine = Engine(lambda image: query, index)

    results = engine.nearest(engine.embed(Image.new("RGB", (8, 8))), top_k=2)

    assert [reference_id for reference_id, _ in results] == [20, 30]
    assert engine.size == 3
    assert engine.dimension == 8


def test_engine_exposes_postgresql_ids_and_stored_vectors():
    index, vectors = build_index()
    engine = Engine(lambda image: vectors[0], index)

    assert engine.reference_ids() == [10, 20, 30]
    assert np.allclose(engine.stored_vector(20), vectors[1])


def test_index_without_postgresql_ids_is_refused():
    with pytest.raises(ValueError, match="IndexIDMap2"):
        check_index(faiss.IndexFlatIP(8), faiss.METRIC_INNER_PRODUCT)


def test_l2_index_is_refused():
    with pytest.raises(ValueError, match="cosinus"):
        check_index(faiss.IndexIDMap2(faiss.IndexFlatL2(8)), faiss.METRIC_INNER_PRODUCT)


def test_megaloc_dimension_must_match_the_index():
    index, _ = build_index(dimension=8)
    engine = Engine(lambda image: np.ones(16, dtype=np.float32), index)

    with pytest.raises(ValueError, match="16 valeurs"):
        check_dimension(engine)


def test_missing_index_file_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError, match=r"build_index\.py"):
        load_engine(tmp_path / "megaloc.index")


def test_near_duplicates_pairs_references_with_almost_identical_vectors():
    index = faiss.IndexIDMap2(faiss.IndexFlatIP(4))
    vectors = np.array([[1, 0, 0, 0], [0.999, 0.045, 0, 0], [0, 1, 0, 0]], dtype=np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    index.add_with_ids(vectors, np.array([1, 2, 3], dtype=np.int64))
    engine = Engine(lambda image: vectors[0], index)

    assert engine.near_duplicates([1, 2, 3], threshold=0.95) == [(1, 2)]
    assert engine.near_duplicates([3], threshold=0.95) == []


def test_two_openmp_runtimes_stop_the_service(monkeypatch):
    import engine as engine_module

    monkeypatch.setattr(engine_module, "openmp_conflict", lambda: "deux copies d'OpenMP")
    monkeypatch.delenv("KMP_DUPLICATE_LIB_OK", raising=False)
    with pytest.raises(RuntimeError, match="Conflit OpenMP"):
        engine_module.check_openmp()

    monkeypatch.setenv("KMP_DUPLICATE_LIB_OK", "TRUE")
    engine_module.check_openmp()  # toléré, avec un avertissement
