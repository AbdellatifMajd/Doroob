"""Moteur de recherche : MegaLoc + index FAISS existant, chargés une seule fois au démarrage."""
import threading
from pathlib import Path

import numpy as np
from PIL import Image


class Engine:
    def __init__(self, embed, index, device: str = "inconnu"):
        self._embed = embed
        self._index = index
        self._lock = threading.Lock()  # un seul calcul MegaLoc à la fois (GPU / MPS)
        self.device = device

    @property
    def size(self) -> int:
        return int(self._index.ntotal)

    @property
    def dimension(self) -> int:
        return int(self._index.d)

    # Descripteur MegaLoc de la photo, au format attendu par FAISS (1 x 8448)
    def embed(self, image: Image.Image) -> np.ndarray:
        with self._lock:
            vector = self._embed(image)
        return np.asarray(vector, dtype=np.float32).reshape(1, -1)

    # Références les plus ressemblantes : [(id PostgreSQL, similarité cosinus)]
    def nearest(self, vector: np.ndarray, top_k: int) -> list[tuple[int, float]]:
        scores, ids = self._index.search(vector, top_k)
        return [
            (int(reference_id), float(score))
            for reference_id, score in zip(ids[0], scores[0], strict=True)
            if reference_id != -1
        ]

    # IDs PostgreSQL rangés dans l'index par build_index.py
    def reference_ids(self) -> list[int]:
        import faiss

        return faiss.vector_to_array(self._index.id_map).tolist()

    # Vecteur enregistré dans l'index pour une référence (diagnostic)
    def stored_vector(self, reference_id: int) -> np.ndarray:
        return self._index.reconstruct(int(reference_id))


# Charge l'index existant (jamais reconstruit ici) puis MegaLoc, et vérifie qu'ils vont ensemble
def load_engine(index_path: Path) -> Engine:
    if not index_path.exists():
        raise FileNotFoundError(
            f"Index FAISS introuvable : {index_path}. Indique son chemin avec VPR_INDEX_PATH"
            " (fichier créé par build_index.py)"
        )

    # torch avant faiss, dans le même ordre que search_megaloc.py
    from megaloc import DEVICE, generate_embedding  # noqa: I001
    import faiss

    index = faiss.read_index(str(index_path))
    check_index(index, faiss.METRIC_INNER_PRODUCT)

    engine = Engine(generate_embedding, index, DEVICE)
    check_dimension(engine)
    return engine


# L'index doit renvoyer des IDs PostgreSQL et des similarités cosinus (IndexIDMap2 + IndexFlatIP)
def check_index(index, inner_product: int) -> None:
    if not hasattr(index, "id_map"):
        raise ValueError("Index sans IDs PostgreSQL : IndexIDMap2 attendu (voir build_index.py)")
    if index.metric_type != inner_product:
        raise ValueError("Index non cosinus : IndexFlatIP attendu, les scores seraient faux")


# Premier calcul à vide : vérifie la dimension et évite d'attendre à la première vraie photo
def check_dimension(engine: Engine) -> None:
    produced = engine.embed(Image.new("RGB", (322, 322))).shape[1]
    if produced != engine.dimension:
        expected = engine.dimension
        raise ValueError(f"MegaLoc produit {produced} valeurs, l'index en attend {expected}")
