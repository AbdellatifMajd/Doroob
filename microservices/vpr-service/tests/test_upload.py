from io import BytesIO

import pytest
from PIL import Image

from upload import MAX_SIDE_PX, InvalidImage, UploadTooLarge, decode_image, read_upload


def jpeg(width, height, orientation=None) -> bytes:
    buffer = BytesIO()
    options = {}
    if orientation:
        exif = Image.Exif()
        exif[0x0112] = orientation
        options["exif"] = exif
    Image.new("RGB", (width, height), "orange").save(buffer, "JPEG", **options)
    return buffer.getvalue()


def test_upload_over_the_limit_is_rejected():
    with pytest.raises(UploadTooLarge):
        read_upload(BytesIO(b"x" * 11), max_bytes=10)


def test_upload_at_the_limit_is_accepted():
    assert read_upload(BytesIO(b"x" * 10), max_bytes=10) == b"x" * 10


def test_non_image_is_invalid():
    with pytest.raises(InvalidImage):
        decode_image(b"not an image")


def test_phone_orientation_is_applied():
    image = decode_image(jpeg(40, 20, orientation=6))  # photo prise en portrait

    assert image.size == (20, 40)


def test_large_photo_is_reduced():
    image = decode_image(jpeg(4000, 3000))

    assert image.size == (MAX_SIDE_PX, 768)
    assert image.mode == "RGB"
