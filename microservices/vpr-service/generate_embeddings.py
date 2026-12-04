import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from database import get_connection
from storage import get_image
from megaloc import generate_embeddings, DEVICE

BATCH_SIZE = 16
FETCH_WORKERS = 8
EMBEDDING_DIM = 8448
NORM_TOLERANCE = 1e-3
OUTPUT_DIR = Path("data/embeddings")


# Récupère les références disponibles dans S3 (toute la base par défaut)
# center = (longitude, latitude), radius_m en mètres : filtre optionnel
def load_references(center=None, radius_m=None):
    query = """
        SELECT id, storage_key
        FROM reference_images
        WHERE storage_key IS NOT NULL
    """
    params = []

    if center and radius_m:
        query += """
            AND ST_DWithin(
                location,
                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                %s
            )
        """
        params = [center[0], center[1], radius_m]

    query += " ORDER BY id"

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(query, params)
            return cursor.fetchall()


# Compte les images de la base qui n'ont pas de fichier dans S3
def count_without_storage():
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT COUNT(*)
                FROM reference_images
                WHERE storage_key IS NULL
            """)
            return cursor.fetchone()[0]


# Met à jour le statut des embeddings dans PostgreSQL
def update_status(ids, status):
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


# Récupère les identifiants des embeddings déjà sauvegardés
def load_processed_ids():
    processed = set()

    for path in OUTPUT_DIR.glob("*.npz"):
        with np.load(path) as data:
            processed.update(data["ids"].tolist())

    return processed


# Sauvegarde les embeddings et leurs identifiants (écriture atomique)
# Le suffixe temporel évite d'écraser un lot existant
def save_batch(ids, embeddings):
    name = f"batch_{ids[0]}_{ids[-1]}_{time.time_ns()}.npz"
    path = OUTPUT_DIR / name
    temp = path.with_suffix(".tmp")

    with temp.open("wb") as file:
        np.savez(
            file,
            ids=np.array(ids, dtype=np.int64),
            embeddings=embeddings
        )

    temp.replace(path)


# Télécharge une image depuis S3 (exécuté dans un thread)
def fetch_image(item):
    image_id, key = item

    try:
        return image_id, get_image(key), None
    except Exception as error:
        return image_id, None, error


# Vérifie que les embeddings sont valides avant de les sauvegarder
def validate_embeddings(embeddings, expected_count):
    if embeddings.shape != (expected_count, EMBEDDING_DIM):
        raise ValueError(f"Dimensions incorrectes : {embeddings.shape}")

    if not np.isfinite(embeddings).all():
        raise ValueError("Embeddings invalides (NaN ou infini)")

    norms = np.linalg.norm(embeddings, axis=1)

    if not np.allclose(norms, 1, atol=NORM_TOLERANCE):
        raise ValueError("Embeddings non normalisés")


# Génère les embeddings par lots et actualise leurs statuts
def run():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    processed = load_processed_ids()
    references = load_references()
    without_storage = count_without_storage()

    # Synchronise PostgreSQL avec les embeddings existants
    update_status(
        [image_id for image_id, _ in references
         if image_id in processed],
        "completed"
    )

    references = [
        (image_id, key)
        for image_id, key in references
        if image_id not in processed
    ]

    success = 0
    failed = 0
    total = len(references)

    print(f"Device : {DEVICE}")
    print(f"Déjà traitées : {len(processed)}")
    print(f"Restantes : {total}")
    print(f"Sans storage_key (ignorées) : {without_storage}")

    with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
        for start in range(0, total, BATCH_SIZE):
            batch = references[start:start + BATCH_SIZE]

            update_status([image_id for image_id, _ in batch], "processing")

            images = []
            ids = []

            # Téléchargement des images du lot en parallèle
            for image_id, image, error in pool.map(fetch_image, batch):
                if error is not None:
                    update_status([image_id], "failed")
                    failed += 1
                    print(f"Image {image_id} : {error}")
                else:
                    images.append(image)
                    ids.append(image_id)

            if not images:
                continue

            try:
                embeddings = generate_embeddings(images)
                validate_embeddings(embeddings, len(ids))
                save_batch(ids, embeddings)

            except Exception as error:
                update_status(ids, "failed")
                failed += len(ids)
                print(f"Erreur du lot : {error}")
                continue

            update_status(ids, "completed")
            success += len(ids)

            print(
                f"[{success + failed}/{total}] "
                f"Completed : {success} | Failed : {failed}"
            )

    print("\n===== RÉSULTATS =====")
    print(f"Embeddings générés : {success}")
    print(f"Images échouées : {failed}")


if __name__ == "__main__":
    run()