"""Calcule les embeddings MegaLoc des images de référence, par lots, avec reprise.

Utilisation (environnement actif, depuis microservices/vpr-service) :
    python generate_embeddings.py [--batch-size 16] [--workers 8] [--limit 500]

- Reprise : une référence déjà présente dans un fichier .npz n'est jamais recalculée.
- Statuts PostgreSQL : pending -> processing -> completed, ou failed (réessayé au prochain
  lancement), ou unavailable (image absente de S3, ignorée sauf --include-unavailable).
- Un lancement interrompu laisse des lignes « processing » : elles repassent en pending.
- Un seul lancement à la fois (verrou), écriture atomique de chaque lot.
- Chaque fichier porte la version du prétraitement et l'empreinte du modèle : build_index.py
  refuse de mélanger des embeddings incompatibles.
- En cas de plantage natif (segmentation fault), faulthandler affiche la pile Python de chaque
  thread, et la dernière ligne « lot ... » indique les références en cours.
"""
import argparse
import faulthandler
import fcntl
import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from config import load_settings
from database import get_connection
from embedding_format import EMBEDDING_DIM, EMBEDDING_VERSION, NORM_TOLERANCE
from storage import get_image, is_missing_object


class AlreadyRunning(Exception):
    pass


def main() -> None:
    faulthandler.enable(all_threads=True)
    args = parse_args()
    output_dir = load_settings().embeddings_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        with single_run(output_dir):
            run(output_dir, args)
    except AlreadyRunning as error:
        raise SystemExit(f"Arrêt : {error}") from error


def run(output_dir: Path, args) -> None:
    from megaloc import DEVICE, generate_embeddings, model_fingerprint

    processed = load_processed_ids(output_dir)
    recover_statuses(processed)
    references = [ref for ref in load_references(args.include_unavailable)
                  if ref[0] not in processed][: args.limit]

    stamp = {"embedding_version": EMBEDDING_VERSION, "model_fingerprint": model_fingerprint()}
    print(f"Device : {DEVICE} | modèle {stamp['model_fingerprint']} | {EMBEDDING_VERSION}")
    print(f"Déjà calculées : {len(processed)} | à calculer : {len(references)}"
          f" | lots de {args.batch_size}, {args.workers} téléchargements en parallèle")

    totals = {"completed": 0, "failed": 0, "unavailable": 0}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for start in range(0, len(references), args.batch_size):
            batch = references[start:start + args.batch_size]
            outcome = process_batch(batch, pool, output_dir, stamp, generate_embeddings,
                                    EMBEDDING_DIM)
            for status, count in outcome.items():
                totals[status] += count
            print(f"[{start + len(batch)}/{len(references)}] {totals}", flush=True)

    print("\n===== RÉSULTATS =====")
    for status, count in totals.items():
        print(f"{status} : {count}")


def process_batch(batch, pool, output_dir, stamp, embed, dimension) -> dict:
    ids = [reference_id for reference_id, _ in batch]
    print(f"lot {ids[0]}..{ids[-1]} : téléchargement", flush=True)
    update_status(ids, "processing")

    images, ready, outcome = [], [], {"completed": 0, "failed": 0, "unavailable": 0}
    for reference_id, image, error in pool.map(fetch_image, batch):
        if error is None:
            images.append(image)
            ready.append(reference_id)
            continue
        status = "unavailable" if is_missing_object(error) else "failed"
        update_status([reference_id], status)
        outcome[status] += 1
        print(f"Image {reference_id} ({status}) : {error}")

    if not images:
        return outcome

    print(f"lot {ready[0]}..{ready[-1]} : MegaLoc sur {len(images)} images", flush=True)
    try:
        embeddings = embed(images)
        validate_embeddings(embeddings, len(ready), dimension)
        save_batch(output_dir, ready, embeddings, stamp)
    except Exception as error:
        update_status(ready, "failed")
        outcome["failed"] += len(ready)
        print(f"Erreur du lot {ready[0]}..{ready[-1]} : {error}")
        return outcome

    update_status(ready, "completed")
    outcome["completed"] += len(ready)
    return outcome


# Références à calculer : image dans S3, et pas déjà déclarée absente (sauf demande contraire)
def load_references(include_unavailable: bool = False) -> list[tuple[int, str]]:
    query = "SELECT id, storage_key FROM reference_images WHERE storage_key IS NOT NULL"
    if not include_unavailable:
        query += " AND COALESCE(embedding_status, 'pending') <> 'unavailable'"
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(query + " ORDER BY id")
            return cursor.fetchall()


# Statuts cohérents avec les fichiers : calculées -> completed, interrompues -> pending
def recover_statuses(processed: set[int]) -> None:
    done = sorted(processed)
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                UPDATE reference_images SET embedding_status = 'completed', updated_at = NOW()
                WHERE id = ANY(%s) AND embedding_status IS DISTINCT FROM 'completed'
            """, (done,))
            completed = cursor.rowcount
            cursor.execute("""
                UPDATE reference_images SET embedding_status = 'pending', updated_at = NOW()
                WHERE embedding_status = 'processing' AND NOT (id = ANY(%s))
            """, (done,))
            interrupted = cursor.rowcount
        conn.commit()
    if completed or interrupted:
        print(f"Statuts resynchronisés : {completed} completed,"
              f" {interrupted} interrompues -> pending")


def update_status(ids, status) -> None:
    if not ids:
        return

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                UPDATE reference_images
                SET embedding_status = %s,
                    updated_at = NOW()
                WHERE id = ANY(%s)
            """, (status, ids))

        conn.commit()


# Identifiants des embeddings déjà sauvegardés
def load_processed_ids(output_dir: Path) -> set[int]:
    processed = set()

    for path in output_dir.glob("*.npz"):
        with np.load(path) as data:
            processed.update(data["ids"].tolist())

    return processed


# Sauvegarde atomique d'un lot, avec la version du prétraitement et l'empreinte du modèle
def save_batch(output_dir: Path, ids, embeddings, stamp: dict) -> Path:
    path = output_dir / f"batch_{ids[0]}_{ids[-1]}_{time.time_ns()}.npz"
    temp = path.with_suffix(".tmp")

    with temp.open("wb") as file:
        np.savez(
            file,
            ids=np.array(ids, dtype=np.int64),
            embeddings=embeddings,
            embedding_version=np.array(stamp["embedding_version"]),
            model_fingerprint=np.array(stamp["model_fingerprint"]),
        )

    temp.replace(path)
    return path


# Télécharge une image depuis S3 (exécuté dans un thread)
def fetch_image(item):
    image_id, key = item

    try:
        return image_id, get_image(key), None
    except Exception as error:
        return image_id, None, error


# Vérifie que les embeddings sont valides avant de les sauvegarder
def validate_embeddings(embeddings, expected_count, dimension) -> None:
    if embeddings.shape != (expected_count, dimension):
        raise ValueError(f"Dimensions incorrectes : {embeddings.shape}")

    if not np.isfinite(embeddings).all():
        raise ValueError("Embeddings invalides (NaN ou infini)")

    norms = np.linalg.norm(embeddings, axis=1)

    if not np.allclose(norms, 1, atol=NORM_TOLERANCE):
        raise ValueError("Embeddings non normalisés")


# Un seul calcul à la fois : deux lancements écriraient les mêmes références deux fois
@contextmanager
def single_run(output_dir: Path):
    with (output_dir / ".generate_embeddings.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            message = "generate_embeddings.py tourne déjà dans un autre terminal"
            raise AlreadyRunning(message) from error
        yield


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--batch-size", type=_positive,
                        default=os.getenv("VPR_EMBED_BATCH_SIZE", "16"))
    parser.add_argument("--workers", type=_positive, default=os.getenv("VPR_FETCH_WORKERS", "8"))
    parser.add_argument("--limit", type=_positive, default=None,
                        help="nombre maximal de références à calculer (test)")
    parser.add_argument("--include-unavailable", action="store_true",
                        help="réessaie aussi les images déclarées absentes de S3")
    return parser.parse_args()


def _positive(value) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("entier >= 1 attendu")
    return number


if __name__ == "__main__":
    main()
