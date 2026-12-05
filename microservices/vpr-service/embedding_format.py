"""Format des embeddings MegaLoc, partagé par les scripts et le service sans charger le modèle."""

# À changer si le prétraitement change : les embeddings existants deviennent incompatibles
EMBEDDING_VERSION = "megaloc-322-imagenet-l2-v1"
EMBEDDING_DIM = 8448
NORM_TOLERANCE = 1e-3
