"""generate_embeddings.py et build_index.py, sans MegaLoc, PostgreSQL ni S3 (doublures)."""
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from botocore.exceptions import ClientError

import build_index
import generate_embeddings
from embedding_format import EMBEDDING_DIM, EMBEDDING_VERSION

STAMP = {"embedding_version": EMBEDDING_VERSION, "model_fingerprint": "modele-a"}


def unit_vectors(count, seed=0):
    vectors = np.random.default_rng(seed).normal(size=(count, EMBEDDING_DIM)).astype(np.float32)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def legacy_batch(folder, ids, seed=0):
    path = folder / f"batch_{ids[0]}_{ids[-1]}_legacy.npz"
    np.savez(path, ids=np.array(ids, dtype=np.int64), embeddings=unit_vectors(len(ids), seed))
    return path


def test_saved_batches_carry_version_and_model(tmp_path):
    path = generate_embeddings.save_batch(tmp_path, [1, 2], unit_vectors(2), STAMP)

    with np.load(path) as data:
        assert str(data["embedding_version"]) == EMBEDDING_VERSION
        assert str(data["model_fingerprint"]) == "modele-a"
    assert generate_embeddings.load_processed_ids(tmp_path) == {1, 2}
    assert not list(tmp_path.glob("*.tmp"))


def test_invalid_embeddings_are_refused():
    with pytest.raises(ValueError, match="normalisés"):
        generate_embeddings.validate_embeddings(unit_vectors(2) * 2, 2, EMBEDDING_DIM)
    with pytest.raises(ValueError, match="NaN"):
        generate_embeddings.validate_embeddings(np.full((1, EMBEDDING_DIM), np.nan), 1,
                                                EMBEDDING_DIM)
    with pytest.raises(ValueError, match="Dimensions"):
        generate_embeddings.validate_embeddings(unit_vectors(2), 3, EMBEDDING_DIM)


def test_batch_statuses_distinguish_missing_images_from_errors(tmp_path, monkeypatch):
    statuses = {}
    missing = ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
    fetched = {1: ("image", None), 2: (None, missing), 3: (None, TimeoutError("S3 lent"))}

    monkeypatch.setattr(generate_embeddings, "update_status",
                        lambda ids, status: statuses.update(dict.fromkeys(ids, status)))
    monkeypatch.setattr(generate_embeddings, "fetch_image",
                        lambda item: (item[0], *fetched[item[0]]))

    with ThreadPoolExecutor(2) as pool:
        outcome = generate_embeddings.process_batch(
            [(1, "k1"), (2, "k2"), (3, "k3")], pool, tmp_path, STAMP,
            lambda images: unit_vectors(len(images)), EMBEDDING_DIM,
        )

    assert outcome == {"completed": 1, "failed": 1, "unavailable": 1}
    assert statuses == {1: "completed", 2: "unavailable", 3: "failed"}
    assert generate_embeddings.load_processed_ids(tmp_path) == {1}


def test_failed_model_run_marks_the_batch_failed_and_writes_nothing(tmp_path, monkeypatch):
    statuses = {}
    monkeypatch.setattr(generate_embeddings, "update_status",
                        lambda ids, status: statuses.update(dict.fromkeys(ids, status)))
    monkeypatch.setattr(generate_embeddings, "fetch_image", lambda item: (item[0], "image", None))

    def broken_model(images):
        raise RuntimeError("MPS backend out of memory")

    with ThreadPoolExecutor(1) as pool:
        outcome = generate_embeddings.process_batch([(1, "k1")], pool, tmp_path, STAMP,
                                                    broken_model, EMBEDDING_DIM)

    assert outcome["failed"] == 1
    assert statuses == {1: "failed"}
    assert not list(tmp_path.glob("*.npz"))


def test_only_one_generation_at_a_time(tmp_path):
    with generate_embeddings.single_run(tmp_path):
        with pytest.raises(generate_embeddings.AlreadyRunning):
            with generate_embeddings.single_run(tmp_path):
                pass


def test_index_keeps_postgresql_ids_and_writes_a_manifest(tmp_path):
    embeddings_dir, index_path = tmp_path / "embeddings", tmp_path / "megaloc.index"
    embeddings_dir.mkdir()
    legacy_batch(embeddings_dir, [10, 11])
    generate_embeddings.save_batch(embeddings_dir, [12], unit_vectors(1, seed=1), STAMP)

    build_index.run(embeddings_dir, index_path)

    import faiss
    index = faiss.read_index(str(index_path))
    assert sorted(faiss.vector_to_array(index.id_map).tolist()) == [10, 11, 12]
    manifest = json.loads(index_path.with_name("megaloc.index.json").read_text())
    assert manifest["count"] == 3
    assert manifest["model_fingerprint"] == "modele-a"
    assert manifest["legacy_files"] == 1


def test_rebuilding_keeps_the_previous_index_as_backup(tmp_path):
    embeddings_dir, index_path = tmp_path / "embeddings", tmp_path / "megaloc.index"
    embeddings_dir.mkdir()
    legacy_batch(embeddings_dir, [1])

    build_index.run(embeddings_dir, index_path)
    build_index.run(embeddings_dir, index_path)

    assert index_path.exists()
    assert index_path.with_name("megaloc.index.bak").exists()


def test_embeddings_from_two_models_are_never_mixed(tmp_path):
    generate_embeddings.save_batch(tmp_path, [1], unit_vectors(1), STAMP)
    other = {**STAMP, "model_fingerprint": "modele-b"}
    generate_embeddings.save_batch(tmp_path, [2], unit_vectors(1, seed=2), other)

    with pytest.raises(ValueError, match="incompatibles"):
        build_index.run(tmp_path, tmp_path / "megaloc.index")


def test_duplicated_ids_are_refused(tmp_path):
    legacy_batch(tmp_path, [1, 2])
    legacy_batch(tmp_path, [2, 3], seed=3)

    with pytest.raises(ValueError, match="dupliqués"):
        build_index.run(tmp_path, tmp_path / "megaloc.index")
