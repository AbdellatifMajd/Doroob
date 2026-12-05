
import os
import requests
from datetime import datetime, timezone
from dotenv import load_dotenv
load_dotenv()

TOKEN = os.getenv("MAPILLARY_TOKEN")
API_URL = "https://graph.mapillary.com/images"


def get_mapillary_images(zone, limit=50):
    if not TOKEN:
        raise ValueError("MAPILLARY_TOKEN manquant dans .env")

    response = requests.get(
        API_URL,
        headers={"Authorization": f"OAuth {TOKEN}"},
        params={
            "bbox": ",".join(map(str, zone)),
            "fields": (
                "id,geometry,computed_geometry,"
                "thumb_1024_url,captured_at,compass_angle"
            ),
            "limit": limit,
        },
        timeout=30,
    )

    response.raise_for_status()

    images = []

    for image in response.json().get("data", []):
        geometry = image.get("computed_geometry") or image.get("geometry")

        if not geometry:
            continue

        longitude, latitude = geometry["coordinates"]

        images.append({
            "mapillary_id": image["id"],
            "latitude": latitude,
            "longitude": longitude,
            "image_url": image.get("thumb_1024_url"),
            "compass_angle": image.get("compass_angle"),
            "captured_at": (
                datetime.fromtimestamp(
                    int(image["captured_at"]) / 1000,
                    tz=timezone.utc
                )
                if image.get("captured_at") is not None
                else None
            ),
        })

    return images


PROVENANCE_FIELDS = "id,sequence,creator,computed_geometry,is_pano"


# Provenance des images d'une zone (séquence, auteur), sans retélécharger d'image
def get_mapillary_provenance(zone, limit=50):
    if not TOKEN:
        raise ValueError("MAPILLARY_TOKEN manquant dans .env")

    response = requests.get(
        API_URL,
        headers={"Authorization": f"OAuth {TOKEN}"},
        params={
            "bbox": ",".join(map(str, zone)),
            "fields": PROVENANCE_FIELDS,
            "limit": limit,
        },
        timeout=30,
    )

    response.raise_for_status()

    return [_provenance(image) for image in response.json().get("data", [])]


def _provenance(image):
    creator = image.get("creator") or {}
    metadata = {
        "sequence": image.get("sequence"),
        "creator_id": creator.get("id"),
        "position_source": "computed" if image.get("computed_geometry") else "gps",
        "is_pano": image.get("is_pano"),
    }
    return image["id"], {key: value for key, value in metadata.items() if value is not None}
