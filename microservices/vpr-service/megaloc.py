"""MegaLoc : descripteur global d'une image (8448 valeurs, normalisé L2).

Le modèle est chargé une seule fois, à l'import, sur le device choisi par VPR_DEVICE.
Le même prétraitement sert aux références (generate_embeddings.py) et aux photos (service).
"""
import hashlib
import os

import numpy as np
import torch
import torchvision.transforms as tfm

from config import load_settings
from embedding_format import EMBEDDING_DIM, EMBEDDING_VERSION  # noqa: F401 (réexportés)

# Dépôt torch.hub, éventuellement figé sur un commit : "gmberton/MegaLoc:<commit>"
MEGALOC_REPO = os.getenv("VPR_MEGALOC_REPO", "gmberton/MegaLoc").strip()


# Device demandé, sans repli silencieux sur le CPU
def select_device(requested: str) -> str:
    if requested == "auto":
        if torch.cuda.is_available():
            return "cuda"
        if torch.backends.mps.is_available():
            return "mps"
        raise RuntimeError(
            "Aucun GPU disponible (ni CUDA, ni MPS). Pour calculer sur le CPU, indique-le"
            " explicitement : VPR_DEVICE=cpu dans .env"
        )
    if requested == "mps" and not torch.backends.mps.is_available():
        reason = ("PyTorch installé sans MPS" if not torch.backends.mps.is_built()
                  else "MPS indisponible sur cette machine (puce Apple et macOS 14+ requis)")
        raise RuntimeError(f"VPR_DEVICE=mps impossible : {reason}")
    if requested == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("VPR_DEVICE=cuda impossible : CUDA indisponible"
                           " (pilote ou build PyTorch)")
    return requested


DEVICE = select_device(load_settings().device)

model = torch.hub.load(MEGALOC_REPO, "get_trained_model", trust_repo=True).to(DEVICE).eval()

transform = tfm.Compose([
    tfm.ToTensor(),
    tfm.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    ),
    tfm.Resize([322, 322], antialias=True)
])

_fingerprint: str | None = None


# Génère les embeddings de plusieurs images simultanément
@torch.inference_mode()
def generate_embeddings(images):
    tensors = torch.stack([
        transform(image.convert("RGB"))
        for image in images
    ]).to(DEVICE)

    return model(tensors).cpu().numpy().astype(np.float32)


# Génère l'embedding d'une seule image
def generate_embedding(image):
    return generate_embeddings([image])[0]


# Empreinte des poids réellement chargés : même empreinte = mêmes vecteurs pour une même image
def model_fingerprint() -> str:
    global _fingerprint
    if _fingerprint is None:
        digest = hashlib.sha256()
        for name, tensor in model.state_dict().items():
            digest.update(name.encode())
            digest.update(tensor.detach().cpu().contiguous().reshape(-1).view(torch.uint8).numpy())
        _fingerprint = digest.hexdigest()[:16]
    return _fingerprint
