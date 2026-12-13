"""Import des lieux de Marrakech depuis OpenStreetMap (API Overpass) vers data/places.json.

À lancer une fois (puis de temps en temps pour mettre à jour) :

    python -m app.osm_import
    python -m app.osm_import --add way/26724062   # ajouter un lieu sans tout réimporter

Le service ne contacte jamais Overpass pendant une recommandation : il lit ce fichier.
"""

import argparse
import json
import logging
import re
import sys
import time
from datetime import datetime, timezone

import httpx

from app.config import IMPORT_BBOX, USER_AGENT, get_settings
from app.geo import distance_from_center_km, zone_of

logger = logging.getLogger(__name__)

# Tags OSM conservés pour les règles et l'affichage (le reste est ignoré)
KEPT_TAGS = {
    "tourism", "historic", "amenity", "leisure", "shop", "natural", "sport", "attraction",
    "cuisine", "bar", "drink:alcohol", "alcohol", "diet:halal", "opening_hours", "website",
    "phone", "stars", "rooms", "beds", "ele", "heritage", "wikipedia", "wikidata", "image",
    "wikimedia_commons", "fee", "access", "description", "guest_house", "building",
}

SHOP_TYPES = "souvenir|craft|carpet|antiques|art|gift|jewelry|leather|bag|clothes|spices|mall"


def build_query() -> str:
    south, west, north, east = IMPORT_BBOX
    bbox = f"({south},{west},{north},{east})"
    return f"""
[out:json][timeout:180];
(
  nwr["name"]["tourism"~"^(attraction|museum|gallery|viewpoint|zoo|theme_park|hotel|guest_house|hostel|motel|apartment|camp_site|caravan_site|picnic_site)$"]{bbox};
  nwr["name"]["historic"]{bbox};
  nwr["name"]["amenity"~"^(restaurant|cafe|bar|pub|nightclub|casino|marketplace|public_bath)$"]{bbox};
  nwr["name"]["leisure"~"^(park|garden|water_park|horse_riding|spa|nature_reserve)$"]{bbox};
  nwr["name"]["shop"~"^({SHOP_TYPES})$"]{bbox};
  nwr["name"]["natural"~"^(peak|desert|sand|waterfall|valley|gorge)$"]{bbox};
  nwr["name"]["sport"~"^(karting|motor|equestrian|climbing|paragliding)$"]{bbox};
  nwr["name"]["amenity"="place_of_worship"]["wikidata"]{bbox};
  nwr["name"]["landuse"="orchard"]["opening_hours"]{bbox};
);
out center tags;
"""


# ----------------------------------------------------------------------
# Classification : kind (visit | eat | stay) et catégorie lisible
# ----------------------------------------------------------------------

def classify(tags: dict) -> tuple[str, str] | None:
    tourism = tags.get("tourism")
    amenity = tags.get("amenity")
    leisure = tags.get("leisure")
    name = tags.get("name", "").lower()

    if tourism in ("hotel", "motel", "apartment"):
        return "stay", "riad" if "riad" in name else "hotel"
    if tourism == "guest_house":
        return "stay", "riad" if "riad" in name or tags.get("guest_house") == "riad" else "guest_house"
    if tourism == "hostel":
        return "stay", "hostel"
    if tourism in ("camp_site", "caravan_site"):
        return "stay", "camping"

    if amenity in ("restaurant", "cafe"):
        return "eat", amenity
    if amenity in ("bar", "pub", "nightclub", "casino"):
        return "eat", "bar" if amenity == "pub" else amenity

    if tourism in ("museum", "gallery"):
        return "visit", "museum"
    if amenity == "marketplace":
        return "visit", "souk"
    if tags.get("shop"):
        return "visit", "shop"
    if amenity == "public_bath" or leisure == "spa":
        return "visit", "hammam_spa"
    # Vergers ouverts au public (horaires d'ouverture) : jardins de la Ménara, oliveraies…
    if leisure in ("park", "garden", "nature_reserve") or tags.get("landuse") == "orchard":
        return "visit", "garden"
    if leisure == "horse_riding" or tags.get("sport") == "equestrian":
        return "visit", "animal_activity"
    if tags.get("sport") in ("karting", "motor", "paragliding", "climbing") or leisure == "water_park" \
            or tourism == "theme_park":
        return "visit", "thrill_activity"
    if tags.get("natural") in ("peak", "desert", "sand", "waterfall", "valley", "gorge"):
        return "visit", "nature"
    if tourism == "viewpoint":
        return "visit", "viewpoint"
    if tourism == "zoo":
        return "visit", "zoo"
    if tags.get("historic") or amenity == "place_of_worship":
        return "visit", "monument"
    if tourism in ("attraction", "picnic_site"):
        return "visit", "attraction"
    return None


def popularity(tags: dict) -> float:
    """Indice de notoriété (0 à ~10) à partir de signaux gratuits d'OSM et de Wikidata."""
    score = 0.0
    if tags.get("wikidata"):
        score += 3
    if tags.get("wikipedia"):
        score += 2
    languages = sum(1 for key in tags if re.fullmatch(r"name:[a-z]{2,3}", key))
    score += min(languages, 10) * 0.3
    if tags.get("heritage"):
        score += 1
    if tags.get("tourism") == "attraction":
        score += 1
    if tags.get("website") or tags.get("opening_hours"):
        score += 0.5
    if tags.get("image") or tags.get("wikimedia_commons"):
        score += 0.5
    return round(score, 2)


def to_place(element: dict) -> dict | None:
    tags = element.get("tags") or {}
    local_name = " ".join((tags.get("name") or "").split())
    if not local_name:
        return None
    # Nom affiché : anglais (langue de l'application), sinon français, sinon nom local
    name = " ".join((tags.get("name:en") or tags.get("name:fr") or local_name).split())

    if element["type"] == "node":
        lat, lon = element.get("lat"), element.get("lon")
    else:
        center = element.get("center") or {}
        lat, lon = center.get("lat"), center.get("lon")
    if lat is None or lon is None:
        return None

    classification = classify(tags)
    if classification is None:
        return None
    kind, category = classification

    names = {lang: tags[f"name:{lang}"] for lang in ("fr", "en", "ar") if tags.get(f"name:{lang}")}

    return {
        "id": f"{element['type']}/{element['id']}",
        "name": name,
        "local_name": local_name,
        "names": names,
        "kind": kind,
        "category": category,
        "lat": round(lat, 6),
        "lon": round(lon, 6),
        "distance_km": round(distance_from_center_km(lat, lon), 2),
        "zone": zone_of(lat, lon),
        "wikidata": tags.get("wikidata"),
        "popularity": popularity(tags),
        "tags": {key: value for key, value in tags.items() if key in KEPT_TAGS},
    }


# Serveurs de secours : les serveurs publics Overpass sont souvent surchargés (502, 504, 429)
BACKUP_OVERPASS_URLS = (
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)


def fetch_elements(settings, query: str | None = None) -> list[dict]:
    servers = list(dict.fromkeys([settings.overpass_url, *BACKUP_OVERPASS_URLS]))
    last_error = None
    for attempt in range(3):
        for url in servers:
            try:
                logger.info("Téléchargement depuis Overpass (%s)...", url)
                response = httpx.post(
                    url, data={"data": query or build_query()}, headers={"User-Agent": USER_AGENT},
                    timeout=240,
                )
                response.raise_for_status()
                try:
                    return response.json()["elements"]
                except (ValueError, KeyError):
                    # Serveur surchargé : page HTML ou réponse vide au lieu du JSON
                    snippet = " ".join(response.text.split())[:120] or "réponse vide"
                    raise ValueError(f"réponse inattendue ({snippet})")
            except (httpx.HTTPError, ValueError) as error:
                last_error = error
                logger.warning("Échec (%s) : %s", url, str(error).splitlines()[0])
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"Overpass indisponible, réessayez plus tard : {last_error}")


def add_places(settings, ids: list[str]) -> int:
    """Ajoute (ou met à jour) quelques lieux au catalogue existant, sans tout réimporter.

    python -m app.osm_import --add way/26724062 relation/123
    """
    selectors = []
    for place_id in ids:
        match = re.fullmatch(r"(node|way|relation)/(\d+)", place_id.strip())
        if not match:
            logger.error("Identifiant invalide : %s (attendu : node/123, way/123 ou relation/123)", place_id)
            return 1
        selectors.append(f"{match.group(1)}({match.group(2)});")
    query = f"[out:json][timeout:60];({''.join(selectors)});out center tags;"

    payload = json.loads(settings.places_path.read_text(encoding="utf-8"))
    by_id = {place["id"]: place for place in payload["places"]}

    for element in fetch_elements(settings, query):
        place = to_place(element)
        if place is None:
            logger.warning("Ignoré (sans nom ou type non géré) : %s/%s", element["type"], element["id"])
            continue
        logger.info("%s : %s (%s, %s)", "Mis à jour" if place["id"] in by_id else "Ajouté",
                    place["name"], place["kind"], place["category"])
        by_id[place["id"]] = place

    payload["places"] = sorted(by_id.values(), key=lambda place: (-place["popularity"], place["name"]))
    settings.places_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    logger.info("%d lieux dans %s", len(payload["places"]), settings.places_path)
    return 0


def run() -> int:
    settings = get_settings()
    elements = fetch_elements(settings)

    places, seen = [], set()
    for element in elements:
        place = to_place(element)
        if place and place["id"] not in seen:
            seen.add(place["id"])
            places.append(place)

    places.sort(key=lambda place: (-place["popularity"], place["name"]))

    settings.data_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "imported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "OpenStreetMap contributors (ODbL)",
        "bbox": IMPORT_BBOX,
        "places": places,
    }
    settings.places_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    by_kind: dict[str, int] = {}
    for place in places:
        by_kind[place["kind"]] = by_kind.get(place["kind"], 0) + 1
    logger.info("%d lieux enregistrés dans %s : %s", len(places), settings.places_path, by_kind)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description="Import des lieux depuis OpenStreetMap")
    parser.add_argument("--add", nargs="+", metavar="TYPE/ID",
                        help="ajouter seulement ces lieux au catalogue existant (ex. way/26724062)")
    args = parser.parse_args()
    sys.exit(add_places(get_settings(), args.add) if args.add else run())
