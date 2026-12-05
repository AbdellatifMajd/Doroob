"""Lecture et validation de la photo envoyée par l'app."""
from io import BytesIO
from typing import BinaryIO

from PIL import Image, ImageOps

# MegaLoc redimensionne ensuite en 322 x 322 : inutile de garder plus grand en mémoire
MAX_SIDE_PX = 1024


class UploadTooLarge(Exception):
    pass


class InvalidImage(Exception):
    pass


# Lit le fichier sans jamais charger plus que la limite autorisée
def read_upload(file: BinaryIO, max_bytes: int) -> bytes:
    data = file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise UploadTooLarge()
    return data


# Ouvre l'image, applique l'orientation EXIF du téléphone et la réduit
def decode_image(data: bytes) -> Image.Image:
    try:
        with Image.open(BytesIO(data)) as raw:
            image = ImageOps.exif_transpose(raw).convert("RGB")
    except Exception as error:  # fichier non fiable : toute erreur de décodage = image invalide
        raise InvalidImage() from error

    image.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
    return image
