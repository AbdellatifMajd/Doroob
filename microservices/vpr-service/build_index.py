"""Construit l'index FAISS (IDs PostgreSQL, similarité cosinus) à partir des fichiers d'embeddings.

Utilisation (environnement actif, depuis microservices/vpr-service) :
    python build_index.py              # construit data/megaloc.index et son manifeste .json
    python build_index.py --test [ID]  # une référence indexée doit retrouver son propre vecteur

Avant d'écrire : dimension, valeurs finies, normalisation, doublons d'IDs, et même version de
prétraitement et même modèle dans tous les fichiers (les anciens fichiers sans version sont
acceptés et signalés). L'index précédent est gardé en .bak ; l'écriture est atomique.
Ce script ne charge pas PyTorch (sauf --test) : aucun conflit OpenMP possible.
"""
import argparse
import random
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import faiss
import numpy as np

from config import load_settings
from embedding_format import EMBEDDING_DIM, EMBEDDING_VERSION, NORM_TOLERANCE
from index_manifest import write_manifest

LEGACY = (None, None)  # fichier écrit avant le suivi des versions


@dataclass(frozen=True)
class Batch:
    path: Path
    ids: np.ndarray
    embeddings: np.ndarray
    stamp: tuple[str | None, str | None]  # (version du prétraitement, empreinte du modèle)


def run(embeddings_dir: Path, index_path: Path) -> None:
    files = sorted(embeddings_dir.glob("*.npz"))
    if not files:
        raise SystemExit(f"Aucun fichier d'embeddings dans {embeddings_dir}")

    index = faiss.IndexIDMap2(faiss.IndexFlatIP(EMBEDDING_DIM))
    seen: set[int] = set()
    stamps: Counter = Counter()
    for path in files:
        batch = load_batch(path)
        validate_batch(batch, seen)
        index.add_with_ids(batch.embeddings, batch.ids)
        seen.update(batch.ids.tolist())
        stamps[batch.stamp] += 1
        print(f"Indexation : {index.ntotal} embeddings", end="\r")

    version, fingerprint = single_stamp(stamps)
    write_index(index, index_path)
    manifest = write_manifest(index_path, {
        "index_type": "IndexIDMap2(IndexFlatIP)",
        "metric": "inner_product",
        "dimension": EMBEDDING_DIM,
        "count": int(index.ntotal),
        "embedding_version": version or EMBEDDING_VERSION,
        "model_fingerprint": fingerprint,
        "files": len(files),
        "legacy_files": stamps[LEGACY],
        "id_min": min(seen),
        "id_max": max(seen),
        "faiss_version": faiss.__version__,
    })

    print("\n===== INDEX CRÉÉ =====")
    print(f"Total : {index.ntotal} | dimension : {index.d} | fichiers : {len(files)}"
          f" (dont {stamps[LEGACY]} sans version)")
    print(f"Index : {index_path}\nManifeste : {manifest}")


def load_batch(path: Path) -> Batch:
    with np.load(path) as data:
        stamp = LEGACY
        if "embedding_version" in data.files:
            stamp = (str(data["embedding_version"]), str(data["model_fingerprint"]))
        return Batch(path, data["ids"].astype(np.int64), data["embeddings"].astype(np.float32),
                     stamp)


def validate_batch(batch: Batch, seen: set[int]) -> None:
    name = batch.path.name
    if batch.embeddings.ndim != 2 or batch.embeddings.shape != (len(batch.ids), EMBEDDING_DIM):
        raise ValueError(f"{name} : dimensions {batch.embeddings.shape},"
                         f" attendu (n, {EMBEDDING_DIM})")
    if not np.isfinite(batch.embeddings).all():
        raise ValueError(f"{name} : valeurs NaN ou infinies")
    if not np.allclose(np.linalg.norm(batch.embeddings, axis=1), 1, atol=NORM_TOLERANCE):
        raise ValueError(f"{name} : embeddings non normalisés (similarité cosinus impossible)")
    if len(np.unique(batch.ids)) != len(batch.ids) or seen.intersection(batch.ids.tolist()):
        raise ValueError(f"{name} : identifiants dupliqués")


# Tous les fichiers versionnés doivent venir du même prétraitement et du même modèle
def single_stamp(stamps: Counter) -> tuple[str | None, str | None]:
    versioned = [stamp for stamp in stamps if stamp != LEGACY]
    if len(versioned) > 1:
        details = ", ".join(f"{version}/{fingerprint} ({count} fichiers)"
                            for (version, fingerprint), count in stamps.items())
        raise ValueError(f"Embeddings incompatibles mélangés : {details}")
    if versioned and versioned[0][0] != EMBEDDING_VERSION:
        raise ValueError(f"Prétraitement {versioned[0][0]} différent de {EMBEDDING_VERSION}")
    return versioned[0] if versioned else LEGACY


# Écriture atomique ; l'index précédent reste disponible en .bak
def write_index(index, index_path: Path) -> None:
    index_path.parent.mkdir(parents=True, exist_ok=True)
    temp = index_path.with_suffix(".tmp")
    faiss.write_index(index, str(temp))
    if index_path.exists():
        index_path.replace(index_path.with_suffix(".index.bak"))
    temp.replace(index_path)


# Une référence indexée, repassée dans MegaLoc, doit retrouver son propre vecteur
def test_index(index_path: Path, image_id: int | None) -> None:
    from engine import load_engine
    from storage import get_image

    engine = load_engine(index_path)
    indexed = engine.reference_ids()
    image_id = image_id or random.choice(indexed)
    if image_id not in set(indexed):
        raise SystemExit(f"Image {image_id} non indexée")

    vector = engine.embed(get_image(f"reference-images/{image_id}.jpg"))
    similarity = float(engine.stored_vector(image_id) @ vector[0])

    print("\n===== TEST FAISS =====")
    print(f"Références indexées : {engine.size} | image testée : {image_id}")
    for found_id, score in engine.nearest(vector, 5):
        print(f"ID : {found_id} | Score : {score:.4f}")
    print(f"\nSimilarité avec son embedding : {similarity:.4f}")
    print("Test réussi" if similarity >= 0.999 else "Test échoué : embeddings incohérents")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--test", nargs="?", const=0, type=int, metavar="ID",
                        help="vérifie une référence indexée (au hasard si ID absent)")
    args = parser.parse_args()
    settings = load_settings()

    if args.test is not None:
        test_index(settings.index_path, args.test or None)
    else:
        run(settings.embeddings_dir, settings.index_path)


if __name__ == "__main__":
    main()
