"""Lieux OpenStreetMap d'une zone, récupérés en une seule requête Overpass.

Données © OpenStreetMap contributors, licence ODbL 1.0 : la source et la licence sont gardées
avec chaque lieu, et l'app affiche la mention « © OpenStreetMap contributors ».
"""
from dataclasses import dataclass, field
import os
import time


import requests

LICENSE = "ODbL-1.0"
OVERPASS_URL = os.getenv(
    "VPR_OVERPASS_URL",
    "https://overpass-api.de/api/interpreter",
)

OVERPASS_SERVERS = tuple(dict.fromkeys([
    OVERPASS_URL,
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]))

MAX_RETRIES = 2
RETRY_DELAY = 5
USER_AGENT = "doroob-vpr-place-import/1.0 (import ponctuel, une requete par zone)"

# Même zone que collect.py : (ouest, sud, est, nord)
MARRAKECH_BBOX = (-8.03, 31.60, -7.95, 31.67)

NAME_LANGUAGES = ("fr", "en", "es", "it", "de", "ar")
ALT_NAME_TAGS = ("alt_name", "old_name", "official_name", "short_name", "loc_name", "int_name")

# (clé OSM, valeur ou "*", catégorie Doroob) : la première règle qui s'applique l'emporte
CATEGORY_RULES = (
    ("building", "mosque", "mosque"),
    ("historic", "city_gate", "gate"),
    ("historic", "tomb", "tomb"),
    ("historic", "palace", "palace"),
    ("building", "palace", "palace"),
    ("tourism", "museum", "museum"),
    ("leisure", "garden", "garden"),
    ("leisure", "park", "park"),
    ("place", "square", "square"),
    ("amenity", "marketplace", "market"),
    ("amenity", "restaurant", "restaurant"),
    ("amenity", "cafe", "cafe"),
    ("tourism", "hotel", "hotel"),
    ("tourism", "guest_house", "guest_house"),
    ("amenity", "fountain", "fountain"),
    ("historic", "*", "monument"),
    ("tourism", "viewpoint", "viewpoint"),
    ("tourism", "attraction", "attraction"),
    ("tourism", "artwork", "attraction"),
)


@dataclass(frozen=True)
class Place:
    external_id: str          # "node/123", "way/456", "relation/789"
    name: str
    category: str
    latitude: float
    longitude: float
    names: dict = field(default_factory=dict)
    alt_names: tuple[str, ...] = ()
    wikidata_id: str | None = None
    tags: dict = field(default_factory=dict)
    source: str = "osm"
    license: str = LICENSE


def overpass_query(bbox=MARRAKECH_BBOX) -> str:
    west, south, east, north = bbox
    area = f"({south},{west},{north},{east})"
    return f"""[out:json][timeout:180];
(
  nwr["name"]["tourism"~"^(attraction|museum|hotel|guest_house|viewpoint|artwork)$"]{area};
  nwr["name"]["historic"]{area};
  nwr["name"]["amenity"~"^(place_of_worship|restaurant|cafe|marketplace|fountain)$"]{area};
  nwr["name"]["leisure"~"^(park|garden)$"]{area};
  nwr["name"]["building"~"^(mosque|palace)$"]{area};
  nwr["name"]["place"="square"]{area};
);
out center tags;"""


def fetch(bbox=MARRAKECH_BBOX, timeout_s: int = 240) -> dict:
    query = overpass_query(bbox)
    errors = []

    for server in OVERPASS_SERVERS:
        for attempt in range(1, MAX_RETRIES + 1):
            print(
                f"[Overpass] {server} "
                f"| tentative {attempt}/{MAX_RETRIES}",
                flush=True,
            )

            try:
                response = requests.post(
                    server,
                    data={"data": query},
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept": "application/json",
                    },
                    timeout=(15, timeout_s),
                )

                response.raise_for_status()

                payload = response.json()

                if not isinstance(payload, dict):
                    raise ValueError("Réponse JSON invalide")

                if payload.get("remark"):
                    raise ValueError(payload["remark"])

                if not isinstance(payload.get("elements"), list):
                    raise ValueError("Champ elements absent ou invalide")

                print(
                    f"[OK] {len(payload['elements'])} éléments récupérés"
                )

                return payload

            except (requests.RequestException, ValueError) as error:
                message = f"{server}: {error}"
                errors.append(message)

                print(f"[ERREUR] {message}")

                if attempt < MAX_RETRIES:
                    delay = RETRY_DELAY * (2 ** (attempt - 1))
                    print(f"Nouvelle tentative dans {delay}s...")
                    time.sleep(delay)

        time.sleep(RETRY_DELAY)

    raise RuntimeError(
        "Tous les serveurs Overpass ont échoué.\n"
        + "\n".join(errors)
    )

def parse(payload: dict) -> list[Place]:
    places = (_place(element) for element in payload.get("elements", []))
    return [place for place in places if place]


def category(tags: dict) -> str | None:
    if tags.get("amenity") == "place_of_worship":
        return "mosque" if tags.get("religion") == "muslim" else "place_of_worship"
    for key, value, name in CATEGORY_RULES:
        if key in tags and value in ("*", tags[key]):
            return _riad(name, tags)
    return None


def _riad(name: str, tags: dict) -> str:
    if name in ("guest_house", "hotel") and "riad" in tags.get("name", "").lower():
        return "riad"
    return name


def _place(element: dict) -> Place | None:
    tags = element.get("tags", {})
    point = _point(element)
    kind = category(tags)
    if not tags.get("name") or not point or not kind:
        return None

    return Place(
        external_id=f"{element['type']}/{element['id']}",
        name=tags["name"],
        category=kind,
        latitude=point[0],
        longitude=point[1],
        names={lang: tags[f"name:{lang}"] for lang in NAME_LANGUAGES if tags.get(f"name:{lang}")},
        alt_names=_alt_names(tags),
        wikidata_id=tags.get("wikidata"),
        tags=tags,
    )


# Un nœud a ses coordonnées ; un chemin ou une relation, son centre (« out center »)
def _point(element: dict) -> tuple[float, float] | None:
    if "lat" in element and "lon" in element:
        return float(element["lat"]), float(element["lon"])
    center = element.get("center")
    if center:
        return float(center["lat"]), float(center["lon"])
    return None


def _alt_names(tags: dict) -> tuple[str, ...]:
    values = []
    for key in ALT_NAME_TAGS:
        values.extend(part.strip() for part in tags.get(key, "").split(";") if part.strip())
    values.extend(tags[key] for key in tags
                  if key.startswith("name:") and key[5:] not in NAME_LANGUAGES)
    return tuple(dict.fromkeys(values))
