"""Recherche manuelle : affiche les 5 références les plus proches d'une photo donnée.

Utilisation : python search_megaloc.py chemin/vers/photo.jpg
"""
import argparse

import torch  # noqa: F401 (chargé avant faiss, comme dans le service)
from megaloc import generate_embedding
import faiss
import numpy as np
import matplotlib.pyplot as plt
from time import perf_counter
from PIL import Image
from config import load_settings
from database import get_connection
from engine import check_openmp
from storage import get_image

TOP_K = 5


# Récupère les métadonnées des images retrouvées
def get_references(ids):
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT id, storage_key, latitude, longitude
                FROM reference_images
                WHERE id = ANY(%s)
                AND storage_key IS NOT NULL
            """, (ids,))

            return {row[0]: row for row in cursor.fetchall()}


# Recherche les images similaires dans FAISS
def run(query_path):
    check_openmp()
    index = faiss.read_index(str(load_settings().index_path))

    print(f"Références indexées : {index.ntotal}")

    if index.ntotal == 0:
        raise ValueError("Index vide")

    with Image.open(query_path) as image:
        query_image = image.convert("RGB")

    start = perf_counter()

    embedding = generate_embedding(query_image)
    embedding = embedding.reshape(1, -1).astype(np.float32)

    embedding_time = perf_counter() - start

    start_search = perf_counter()

    scores, ids = index.search(embedding, TOP_K)

    search_time = perf_counter() - start_search

    matches = [
        (int(image_id), float(score))
        for image_id, score in zip(ids[0], scores[0])
        if image_id != -1
    ]

    if not matches:
        print("Aucun résultat")
        return

    references = get_references([
        image_id for image_id, _ in matches
    ])

    total_time = perf_counter() - start

    print("\n===== PERFORMANCES =====")
    print(f"MegaLoc : {embedding_time:.4f}s")
    print(f"FAISS : {search_time:.4f}s")
    print(f"Temps total : {total_time:.4f}s")

    print("\n===== TOP 5 RÉSULTATS =====")

    for rank, (image_id, score) in enumerate(matches, 1):
        if image_id not in references:
            continue

        _, key, lat, lon = references[image_id]

        print(f"\nPosition : {rank}")
        print(f"Image ID : {image_id}")
        print(f"Similarité : {score:.4f}")
        print(f"Latitude : {lat}")
        print(f"Longitude : {lon}")
        print(f"Maps : https://maps.google.com/?q={lat},{lon}")

    display_results(query_image, matches, references)


# Affiche les images retrouvées
def display_results(query_image, matches, references):
    fig, axes = plt.subplots(
        1, len(matches) + 1, figsize=(18, 5)
    )

    axes[0].imshow(query_image)
    axes[0].set_title("Photo touriste")
    axes[0].axis("off")

    for i, (image_id, score) in enumerate(matches, 1):
        axes[i].axis("off")

        if image_id not in references:
            continue

        _, key, lat, lon = references[image_id]

        try:
            axes[i].imshow(get_image(key))
        except Exception as error:
            print(f"Image {image_id} : {error}")

        axes[i].set_title(
            f"ID {image_id}\nScore : {score:.4f}"
        )

    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Top 5 des références pour une photo")
    parser.add_argument("image", help="photo à rechercher (JPEG, PNG...)")
    run(parser.parse_args().image)
