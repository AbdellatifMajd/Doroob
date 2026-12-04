import torch
import torchvision.transforms as tfm
import numpy as np

if torch.cuda.is_available():
    DEVICE = "cuda"
elif torch.backends.mps.is_available():
    DEVICE = "mps"
else:
    DEVICE = "cpu"

model = torch.hub.load(
    "gmberton/MegaLoc",
    "get_trained_model",
    trust_repo=True
).to(DEVICE).eval()

transform = tfm.Compose([
    tfm.ToTensor(),
    tfm.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    ),
    tfm.Resize([322, 322], antialias=True)
])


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