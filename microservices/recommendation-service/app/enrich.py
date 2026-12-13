"""Enrichissement du catalogue (data/places.json → data/enrichment.json), sans scraping :
uniquement les API officielles de Wikimedia.

À lancer après « python -m app.osm_import », puis de temps en temps :

    $env:WIKIMEDIA_CONTACT = "https://github.com/<votre-depot>"
    python -m app.enrich              # complète ce qui manque (reprend là où il s'est arrêté)
    python -m app.enrich --refresh    # recommence tout

1. Liens Wikidata : pour les lieux qu'OpenStreetMap ne relie pas à Wikidata (lien Wikipedia d'OSM,
   sinon recherche du nom avec vérification de la distance, voir details._find_qid).
2. Guide Wikivoyage (anglais et français) : chaque fiche du guide de Marrakech (description,
   prix, horaires, accès) est associée à un lieu du catalogue.

Le service lit data/enrichment.json au démarrage : relancez-le après ce script.
"""

import argparse
import asyncio
import json
import logging
import re
import sys
import unicodedata
from datetime import datetime, timezone
from difflib import SequenceMatcher

import httpx

from app.config import get_settings
from app.details import _distance_m, _find_qid

logger = logging.getLogger(__name__)

# Les recherches par nom ne visent que les lieux à visiter : restaurants et hôtels sont
# rarement sur Wikidata (ceux qui y sont arrivent par le lien Wikidata de Wikivoyage).
SEARCH_KINDS = {"visit"}
CONCURRENCY = 4

WIKIVOYAGE_PAGES = {"en": "Marrakech", "fr": "Marrakech"}
# Type de fiche (nom du modèle, ou paramètre « type » de {{listing}}) → kind du catalogue
LISTING_KINDS = {
    "see": "visit", "do": "visit", "buy": "visit", "voir": "visit", "faire": "visit", "acheter": "visit",
    "eat": "eat", "drink": "eat", "manger": "eat", "sortir": "eat", "boire": "eat",
    "sleep": "stay", "se loger": "stay", "dormir": "stay", "loger": "stay",
}
LISTING_TEMPLATES = {*LISTING_KINDS, "go", "listing"}
# Noms des paramètres des fiches (anglais / français)
FIELDS = {
    "name": ("name", "nom"),
    "alt": ("alt",),
    "lat": ("lat", "latitude"),
    "long": ("long", "lon", "longitude"),
    "wikidata": ("wikidata",),
    "address": ("address", "adresse"),
    "directions": ("directions", "direction"),
    "phone": ("phone", "téléphone", "tel"),
    "hours": ("hours", "horaire", "horaires"),
    "price": ("price", "prix"),
    "content": ("content", "description"),
}
MATCH_RADIUS_M = 200
MIN_NAME_SIMILARITY = 0.6


# ----------------------------------------------------------------------
# Wikitext : fiches {{see|name=...|lat=...|content=...}}
# ----------------------------------------------------------------------

LISTING_START = re.compile(
    r"\{\{\s*(" + "|".join(sorted((re.escape(t) for t in LISTING_TEMPLATES), key=len, reverse=True))
    + r")\s*(?=[|}\n])",
    re.IGNORECASE,
)


def listing_bodies(text: str) -> list[str]:
    """Contenu (sans les accolades) de chaque fiche {{see|...}}, {{voir|...}}...

    Chaque fiche est lue à partir de son propre début : une fiche mal formée (accolade jamais
    refermée, fréquent dans les guides) ne fait perdre qu'elle-même, pas le reste de la page.
    """
    starts = [match.start() for match in LISTING_START.finditer(text)]
    bodies = []
    for index, start in enumerate(starts):
        # La fiche s'arrête au plus tard au début de la suivante
        limit = starts[index + 1] if index + 1 < len(starts) else len(text)
        depth, i = 0, start
        while i < limit - 1:
            pair = text[i:i + 2]
            if pair == "{{":
                depth += 1
                i += 2
            elif pair == "}}":
                depth -= 1
                i += 2
                if depth == 0:
                    break
            else:
                i += 1
        end = i - 2 if depth == 0 else limit
        bodies.append(text[start + 2:end])
    return bodies


def split_params(body: str) -> list[str]:
    """Sépare « a|b=[[x|y]]|c={{t|u}} » sur les « | » de premier niveau."""
    parts, depth, current, i = [], 0, [], 0
    while i < len(body):
        pair = body[i:i + 2]
        if pair in ("{{", "[["):
            depth += 1
            current.append(pair)
            i += 2
        elif pair in ("}}", "]]"):
            depth = max(depth - 1, 0)
            current.append(pair)
            i += 2
        elif body[i] == "|" and depth == 0:
            parts.append("".join(current))
            current = []
            i += 1
        else:
            current.append(body[i])
            i += 1
    parts.append("".join(current))
    return parts


def parse_listings(wikitext: str) -> list[dict]:
    listings = []
    for body in listing_bodies(wikitext):
        parts = split_params(body)
        template = parts[0].strip().lower()
        if template not in LISTING_TEMPLATES:
            continue
        raw = {}
        for part in parts[1:]:
            key, sep, value = part.partition("=")
            if sep:
                raw[key.strip().lower()] = value.strip()
        listing = {field: next((raw[k] for k in keys if raw.get(k)), None) for field, keys in FIELDS.items()}
        listing["name"] = clean(listing["name"])
        # None = type inconnu (« go », {{listing}} sans type) : tous les kinds sont acceptés
        listing["kind"] = LISTING_KINDS.get(template) or LISTING_KINDS.get((raw.get("type") or "").lower())
        if listing["name"]:
            listings.append(listing)
    return listings


def clean(text: str | None) -> str | None:
    """Wikitext → texte simple : liens, gras/italique, modèles et balises retirés."""
    if not text:
        return None
    text = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", text, flags=re.S)
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)            # [[a|b]] → b
    text = re.sub(r"\[https?://\S+ ([^\]]+)\]", r"\1", text)                 # [url texte] → texte
    text = re.sub(r"\[https?://\S+\]", "", text)
    text = re.sub(r"\{\{\s*s\s*\|\s*([IVXLC]+)\s*\}\}", r"\1e", text)        # {{s|XI}} → XIe (siècle)
    for _ in range(3):                                                        # modèles imbriqués
        text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"'{2,}", "", text)
    text = re.sub(r"\s+", " ", text).strip(" ;,-")
    return text or None


def to_float(value: str | None) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None


# ----------------------------------------------------------------------
# Association fiche Wikivoyage → lieu du catalogue
# ----------------------------------------------------------------------

GENERIC_WORDS = {
    "the", "le", "la", "les", "l", "de", "du", "des", "d", "et", "and", "of", "el", "al",
    "restaurant", "cafe", "hotel", "riad", "dar", "maison", "palace", "palais", "museum", "musee",
    "garden", "gardens", "jardin", "jardins", "marrakech", "marrakesh",
}


def normalize(name: str) -> str:
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", name).split())


def name_similarity(a: str, b: str) -> float:
    a, b = normalize(a), normalize(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    words_a = set(a.split()) - GENERIC_WORDS
    words_b = set(b.split()) - GENERIC_WORDS
    if words_a and words_b and (words_a <= words_b or words_b <= words_a):
        return 0.9
    return SequenceMatcher(None, a, b).ratio()


def place_names(place: dict) -> list[str]:
    return [n for n in (place["name"], place.get("local_name"), *place.get("names", {}).values()) if n]


def match_listing(listing: dict, places: list[dict], by_qid: dict[str, dict]) -> dict | None:
    if listing["wikidata"] and listing["wikidata"] in by_qid:
        return by_qid[listing["wikidata"]]

    names = [n for n in (listing["name"], clean(listing["alt"])) if n]
    lat, lon = to_float(listing["lat"]), to_float(listing["long"])

    best, best_score = None, 0.0
    for place in places:
        if listing["kind"] and place["kind"] != listing["kind"]:
            continue
        if lat is not None and lon is not None:
            if _distance_m(lat, lon, place["lat"], place["lon"]) > MATCH_RADIUS_M:
                continue
            threshold = MIN_NAME_SIMILARITY
        else:
            threshold = 0.95          # sans coordonnées : nom (presque) identique uniquement
        score = max(name_similarity(a, b) for a in names for b in place_names(place))
        if score >= threshold and score > best_score:
            best, best_score = place, score
    return best


# ----------------------------------------------------------------------
# Étapes
# ----------------------------------------------------------------------

async def link_wikidata(client: httpx.AsyncClient, places: list[dict], links: dict, refresh: bool) -> None:
    todo = [
        p for p in places
        if not p.get("wikidata") and (refresh or p["id"] not in links)
        and (p["kind"] in SEARCH_KINDS or p.get("tags", {}).get("wikipedia"))
    ]
    logger.info("Liens Wikidata : %d lieu(x) à chercher...", len(todo))
    semaphore = asyncio.Semaphore(CONCURRENCY)
    done = 0

    async def one(place: dict) -> None:
        nonlocal done
        async with semaphore:
            try:
                links[place["id"]] = await _find_qid(client, place, place.get("tags", {}))
            except httpx.HTTPError as error:
                logger.warning("  %s : %s", place["name"], error)
                return
        done += 1
        if done % 50 == 0:
            logger.info("  %d / %d", done, len(todo))

    await asyncio.gather(*(one(place) for place in todo))


async def wikivoyage_listings(client: httpx.AsyncClient, language: str, root: str) -> list[dict]:
    api = f"https://{language}.wikivoyage.org/w/api.php"
    response = await client.get(api, params={
        "action": "query", "list": "allpages", "apprefix": f"{root}/", "apnamespace": 0,
        "aplimit": 50, "format": "json",
    })
    response.raise_for_status()
    pages = [root, *[p["title"] for p in response.json().get("query", {}).get("allpages", [])]]

    listings = []
    for title in pages:
        response = await client.get(api, params={
            "action": "parse", "page": title, "prop": "wikitext", "redirects": 1,
            "format": "json", "formatversion": 2,
        })
        response.raise_for_status()
        wikitext = response.json().get("parse", {}).get("wikitext", "")
        found = parse_listings(wikitext)
        page_url = f"https://{language}.wikivoyage.org/wiki/{title.replace(' ', '_')}"
        listings += [{**listing, "language": language, "page_url": page_url} for listing in found]
        logger.info("Wikivoyage %s « %s » : %d fiche(s)", language, title, len(found))
    return listings


async def enrich(refresh: bool) -> int:
    settings = get_settings()
    if not settings.wikimedia_user_agent:
        logger.error("Définissez WIKIMEDIA_CONTACT (URL ou e-mail de l'équipe) : Wikimedia l'exige.")
        return 1

    places = json.loads(settings.places_path.read_text(encoding="utf-8"))["places"]
    try:
        previous = json.loads(settings.enrichment_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        previous = {}
    links: dict[str, str | None] = {} if refresh else previous.get("wikidata", {})

    async with httpx.AsyncClient(timeout=30, headers={"User-Agent": settings.wikimedia_user_agent},
                                 follow_redirects=True) as client:
        await link_wikidata(client, places, links, refresh)

        listings = []
        for language, root in WIKIVOYAGE_PAGES.items():
            try:
                listings += await wikivoyage_listings(client, language, root)
            except httpx.HTTPError as error:
                logger.warning("Wikivoyage %s indisponible : %s", language, error)

    by_qid = {}
    for place in places:
        qid = place.get("wikidata") or links.get(place["id"])
        if qid:
            by_qid[qid] = place

    guide: dict[str, dict] = {}
    unmatched = []
    for listing in listings:
        place = match_listing(listing, places, by_qid)
        if place is None:
            unmatched.append(f"{listing['language']}: {listing['name']}")
            continue
        entry = {
            "name": listing["name"],
            "text": clean(listing["content"]),
            "price": clean(listing["price"]),
            "hours": clean(listing["hours"]),
            "directions": clean(listing["directions"]),
            "address": clean(listing["address"]),
            "phone": clean(listing["phone"]),
            "page_url": listing["page_url"],
        }
        if any(entry[k] for k in ("text", "price", "hours", "directions")):
            guide.setdefault(place["id"], {}).setdefault(listing["language"], entry)

    payload = {
        "enriched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": "Wikidata (CC0), Wikivoyage (CC BY-SA 4.0)",
        "wikidata": links,
        "wikivoyage": guide,
        "unmatched_listings": sorted(unmatched),
    }
    settings.enrichment_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    report(places, links, guide, len(listings), len(unmatched))
    return 0


def report(places: list[dict], links: dict, guide: dict, listings: int, unmatched: int) -> None:
    logger.info("")
    logger.info("%-6s %6s %10s %10s %10s", "type", "lieux", "wikidata", "+ ajoutés", "wikivoyage")
    for kind in ("visit", "eat", "stay"):
        subset = [p for p in places if p["kind"] == kind]
        logger.info(
            "%-6s %6d %10d %10d %10d", kind, len(subset),
            sum(1 for p in subset if p.get("wikidata")),
            sum(1 for p in subset if not p.get("wikidata") and links.get(p["id"])),
            sum(1 for p in subset if p["id"] in guide),
        )
    logger.info("Fiches Wikivoyage : %d, dont %d non associées (liste dans enrichment.json).",
                listings, unmatched)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)   # une ligne par requête sinon
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--refresh", action="store_true", help="recommencer toutes les recherches")
    sys.exit(asyncio.run(enrich(parser.parse_args().refresh)))
