import faiss
import numpy as np
from pathlib import Path
import sys

EMBEDDINGS_DIR = Path("data/embeddings")
INDEX_PATH = Path("data/megaloc.index")
DIMENSION = 8448


# Construit l'index FAISS avec les identifiants PostgreSQL
def run():
    index = faiss.IndexIDMap2(
        faiss.IndexFlatIP(DIMENSION)
    )

    seen = set()

    for path in sorted(EMBEDDINGS_DIR.glob("*.npz")):
        with np.load(path) as data:
            ids = data["ids"].astype(np.int64)
            embeddings = data["embeddings"].astype(np.float32)

        if any(int(i) in seen for i in ids):
            raise ValueError(f"Identifiants dupliqués : {path}")

        if len(np.unique(ids)) != len(ids):
            raise ValueError(f"Identifiants dupliqués : {path}")

        index.add_with_ids(embeddings, ids)
        seen.update(ids.tolist())

        print(f"Indexation : {index.ntotal} embeddings")

    if index.ntotal == 0:
        raise ValueError("Aucun embedding disponible")

    temp = INDEX_PATH.with_suffix(".tmp")
    faiss.write_index(index, str(temp))
    temp.replace(INDEX_PATH)

    print("\n===== INDEX CRÉÉ =====")
    print(f"Total : {index.ntotal}")
    print(f"Dimensions : {index.d}")
    print(f"Fichier : {INDEX_PATH}")

# Vérifie la recherche d'une image déjà indexée
def test_index(image_id=30852):
    from storage import get_image
    from megaloc import generate_embedding

    index = faiss.read_index(str(INDEX_PATH))

    indexed_ids = faiss.vector_to_array(index.id_map)

    if image_id not in indexed_ids:
        raise ValueError(f"Image {image_id} non indexée")

    image = get_image(f"reference-images/{image_id}.jpg")

    embedding = generate_embedding(image)
    embedding = embedding.reshape(1, -1).astype(np.float32)

    scores, ids = index.search(embedding, 5)

    print("\n===== TEST FAISS =====")
    print(f"Références indexées : {index.ntotal}")
    print(f"Image recherchée : {image_id}")

    for found_id, score in zip(ids[0], scores[0]):
        print(f"ID : {found_id} | Score : {score:.4f}")

    stored_embedding = index.reconstruct(image_id)
    similarity = float(stored_embedding @ embedding[0])

    print(f"\nSimilarité avec son embedding : {similarity:.4f}")

    if np.isclose(similarity, 1.0, atol=1e-4):
        print("Test réussi")
    else:
        print("Test échoué : embeddings incohérents")

if __name__ == "__main__":
    if "--test" in sys.argv:
        test_index()
    else:
        run()