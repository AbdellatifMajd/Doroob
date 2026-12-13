"""Fiche détaillée d'un lieu : informations OpenStreetMap + Wikidata / Wikipedia + galerie.

- OpenStreetMap (toujours) : horaires, téléphone, site web, cuisine, étoiles… déjà dans places.json.
- Wikidata (lieux avec un lien wikidata, surtout les grands monuments) : description, date de
  construction, statut patrimonial, catégorie Commons, article Wikipedia.
- Wikipedia : résumé de l'article dans la langue de l'application (sinon anglais, puis français).
- Galerie : fichiers de la catégorie Commons du lieu ; à défaut, photos géolocalisées à moins de
  100 m (proches, pas forcément le lieu lui-même).

Textes Wikipedia et photos Commons sont sous licence CC BY-SA : la source (et pour les photos,
l'auteur et la licence) DOIT être affichée.

Résultats Wikimedia mis en cache dans data/details.json, par lieu et par langue.
"""

import asyncio
import json
import logging
import math
import re
from pathlib import Path

import httpx

from app.photos import COMMONS_API, PHOTO_EXTENSIONS, WIKIDATA_API, _image_infos

logger = logging.getLogger("uvicorn.error")

FALLBACK_LANGUAGES = ("en", "fr")
GALLERY_SIZE = 10
NEARBY_RADIUS_M = 100
# Distance maximale entre un lieu et l'élément Wikidata trouvé par son nom
MATCH_RADIUS_M = 300


def osm_info(tags: dict) -> dict:
    """Informations pratiques tirées des tags OpenStreetMap (champs absents = None)."""

    def text(key: str) -> str | None:
        value = str(tags.get(key) or "").strip()
        return value or None

    website = text("website") or text("contact:website")
    if website and not website.startswith(("http://", "https://")):
        website = f"https://{website}"

    cuisine = text("cuisine")
    stars = text("stars")
    rooms = text("rooms")

    # Entrée : fee=yes/no ; le prix est dans « charge » (ou parfois directement dans « fee »)
    fee_tag = (text("fee") or "").lower()
    fee = {"yes": True, "no": False}.get(fee_tag)
    charge = text("charge") or text("fee:amount") or (text("fee") if fee is None and any(c.isdigit() for c in fee_tag) else None)
    if charge and fee is None:
        fee = True
    return {
        "opening_hours": text("opening_hours"),
        "phone": text("phone") or text("contact:phone"),
        "website": website,
        "cuisine": [item.strip().replace("_", " ") for item in cuisine.split(";") if item.strip()]
                   if cuisine else [],
        "stars": int(stars) if stars and stars.isdigit() else None,
        "rooms": int(rooms) if rooms and rooms.isdigit() else None,
        "fee": fee,
        "charge": charge,
        "halal": {"yes": True, "only": True, "no": False}.get(text("diet:halal") or ""),
        "description": text("description"),
    }


class DetailsResolver:
    def __init__(self, cache_path: Path, user_agent: str | None, timeout_s: float = 15.0):
        self.cache_path = cache_path
        self.user_agent = user_agent
        self.timeout_s = timeout_s
        self._lock = asyncio.Lock()
        try:
            self._cache: dict = json.loads(cache_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            self._cache = {}

    async def get(self, place: dict, tags: dict, lang: str) -> dict | None:
        """{"wikipedia", "facts", "gallery"} ou None si Wikimedia est désactivé ou injoignable."""
        if not self.user_agent:
            return None

        # v2 : article Wikipedia complet (v1 n'avait que le résumé)
        key = f"{place['id']}|{lang}|v2"
        if key in self._cache:
            return self._cache[key]

        try:
            details = await self._resolve(place, tags, lang)
        except httpx.HTTPError as error:
            logger.warning("Détails Wikimedia indisponibles pour %s : %s", place["id"], error)
            return None

        async with self._lock:
            self._cache[key] = details
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self._cache, ensure_ascii=False, indent=1), encoding="utf-8")
        return details

    # ------------------------------------------------------------------

    async def _resolve(self, place: dict, tags: dict, lang: str) -> dict:
        languages = list(dict.fromkeys((lang, *FALLBACK_LANGUAGES)))

        async with httpx.AsyncClient(timeout=self.timeout_s, headers={"User-Agent": self.user_agent},
                                     follow_redirects=True) as client:
            qid = place.get("wikidata")
            if not qid and not place.get("wikidata_checked"):
                qid = await _find_qid(client, place, tags)
            entity = await _wikidata_entity(client, qid, languages)

            # Article Wikipedia : lien Wikidata dans la langue voulue, sinon tag OSM « en:Titre »
            article = _sitelink(entity, languages) or _osm_wikipedia(tags.get("wikipedia"))
            wikipedia = await _wikipedia_article(client, *article) if article else None

            category = _claim_value(entity, "P373") or _osm_category(tags.get("wikimedia_commons"))
            if category:
                files, source = await _category_files(client, category), "commons_category"
            else:
                files, source = await _nearby_files(client, place["lat"], place["lon"]), "commons_nearby"

            main_image = _claim_value(entity, "P18")
            if main_image and main_image.lower().endswith(PHOTO_EXTENSIONS):
                files = [f"File:{main_image}", *[f for f in files if f != f"File:{main_image}"]]
            files = files[:GALLERY_SIZE]

            infos = await _image_infos(client, files)
            heritage = await _labels(client, _claim_ids(entity, "P1435"), languages)

        return {
            "wikipedia": wikipedia,
            "facts": {
                "description": _localized(entity.get("descriptions"), languages),
                "inception": _inception(entity),
                "heritage": heritage,
                "url": f"https://www.wikidata.org/wiki/{qid}",
            } if entity else None,
            "gallery": [{**infos[f], "source": source} for f in files if f in infos],
        }


# ----------------------------------------------------------------------
# Wikidata
# ----------------------------------------------------------------------

async def _find_qid(client: httpx.AsyncClient, place: dict, tags: dict) -> str | None:
    """Élément Wikidata d'un lieu qu'OpenStreetMap ne relie pas à Wikidata.

    1. Tag OSM « wikipedia » → élément lié à l'article (exact).
    2. Sinon, recherche du nom sur Wikidata (anglais, français, arabe) ; un résultat n'est retenu
       que si ses coordonnées (P625) sont à moins de MATCH_RADIUS_M du lieu, pour ne pas
       confondre deux lieux homonymes.
    """
    article = _osm_wikipedia(tags.get("wikipedia"))
    if article:
        qid = await _qid_from_wikipedia(client, *article)
        if qid:
            return qid

    names = place.get("names") or {}
    queries = dict.fromkeys(
        (language, name.strip())
        for language, name in (("en", names.get("en") or place["name"]), ("fr", names.get("fr")),
                               ("ar", names.get("ar")))
        if name and name.strip()
    )
    candidates: list[str] = []
    for language, name in queries:
        response = await client.get(WIKIDATA_API, params={
            "action": "wbsearchentities", "search": name, "language": language, "uselang": language,
            "type": "item", "limit": 7, "format": "json",
        })
        response.raise_for_status()
        candidates += [item["id"] for item in response.json().get("search", []) if item["id"] not in candidates]
    if not candidates:
        return None

    response = await client.get(WIKIDATA_API, params={
        "action": "wbgetentities", "ids": "|".join(candidates[:50]), "props": "claims", "format": "json",
    })
    response.raise_for_status()
    best: tuple[float, str] | None = None
    for qid, entity in response.json().get("entities", {}).items():
        for value in _claims(entity, "P625"):
            if isinstance(value, dict) and "latitude" in value:
                distance = _distance_m(place["lat"], place["lon"], value["latitude"], value["longitude"])
                if distance <= MATCH_RADIUS_M and (best is None or distance < best[0]):
                    best = (distance, qid)
    return best[1] if best else None


async def _qid_from_wikipedia(client: httpx.AsyncClient, language: str, title: str) -> str | None:
    response = await client.get(f"https://{language}.wikipedia.org/w/api.php", params={
        "action": "query", "prop": "pageprops", "ppprop": "wikibase_item", "titles": title,
        "redirects": 1, "format": "json",
    })
    response.raise_for_status()
    for page in response.json().get("query", {}).get("pages", {}).values():
        qid = page.get("pageprops", {}).get("wikibase_item")
        if qid:
            return qid
    return None


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (lat1, lon1, lat2, lon2))
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(a))


async def _wikidata_entity(client: httpx.AsyncClient, qid: str | None, languages: list[str]) -> dict:
    if not qid or not re.fullmatch(r"Q\d+", qid):
        return {}
    response = await client.get(WIKIDATA_API, params={
        "action": "wbgetentities", "ids": qid, "props": "sitelinks|descriptions|claims",
        "languages": "|".join(languages), "format": "json",
    })
    response.raise_for_status()
    return response.json().get("entities", {}).get(qid, {})


async def _labels(client: httpx.AsyncClient, qids: list[str], languages: list[str]) -> list[str]:
    if not qids:
        return []
    response = await client.get(WIKIDATA_API, params={
        "action": "wbgetentities", "ids": "|".join(qids[:20]), "props": "labels",
        "languages": "|".join(languages), "format": "json",
    })
    response.raise_for_status()
    entities = response.json().get("entities", {})
    labels = [_localized(entities.get(qid, {}).get("labels"), languages) for qid in qids]
    return [label for label in labels if label]


def _localized(values: dict | None, languages: list[str]) -> str | None:
    for language in languages:
        value = (values or {}).get(language, {}).get("value")
        if value:
            return value
    return None


def _claims(entity: dict, prop: str) -> list:
    return [
        claim.get("mainsnak", {}).get("datavalue", {}).get("value")
        for claim in entity.get("claims", {}).get(prop, [])
        if claim.get("rank") != "deprecated"
    ]


def _claim_value(entity: dict, prop: str) -> str | None:
    return next((value for value in _claims(entity, prop) if isinstance(value, str)), None)


def _claim_ids(entity: dict, prop: str) -> list[str]:
    return [value["id"] for value in _claims(entity, prop) if isinstance(value, dict) and "id" in value]


def _inception(entity: dict) -> str | None:
    """« +1147-00-00T00:00:00Z » → « 1147 » ; siècle si la précision est le siècle."""
    for value in _claims(entity, "P571"):
        if not isinstance(value, dict) or "time" not in value:
            continue
        match = re.match(r"([+-])0*(\d+)-", value["time"])
        if not match:
            continue
        year = int(match.group(2))
        if value.get("precision", 9) <= 7:          # 7 = siècle
            century = (year - 1) // 100 + 1
            label = f"{century}th century"
        else:
            label = str(year)
        return f"{label} BC" if match.group(1) == "-" else label
    return None


def _sitelink(entity: dict, languages: list[str]) -> tuple[str, str] | None:
    sitelinks = entity.get("sitelinks", {})
    for language in languages:
        title = sitelinks.get(f"{language}wiki", {}).get("title")
        if title:
            return language, title
    return None


# ----------------------------------------------------------------------
# Wikipedia
# ----------------------------------------------------------------------

def _osm_wikipedia(value) -> tuple[str, str] | None:
    """Tag OSM « en:Jemaa el-Fnaa » → ("en", "Jemaa el-Fnaa")."""
    match = re.fullmatch(r"([a-z]{2,3}):(.+)", str(value or "").strip())
    return (match.group(1), match.group(2)) if match else None


# Sections sans intérêt pour un voyageur (en, fr, es, it)
SKIPPED_SECTIONS = {
    "see also", "references", "notes", "external links", "further reading", "bibliography", "sources",
    "gallery", "citations", "footnotes", "notes and references",
    "voir aussi", "références", "notes et références", "liens externes", "bibliographie",
    "articles connexes", "galerie", "annexes",
    "véase también", "referencias", "enlaces externos", "bibliografía", "notas", "galería",
    "voci correlate", "note", "collegamenti esterni", "bibliografia", "altri progetti", "galleria",
}
MAX_ARTICLE_CHARS = 15_000
HEADING = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$")


async def _wikipedia_article(client: httpx.AsyncClient, language: str, title: str) -> dict | None:
    """Texte complet de l'article : introduction + sections (sans références ni liens externes)."""
    response = await client.get(f"https://{language}.wikipedia.org/w/api.php", params={
        "action": "query", "prop": "extracts|info|pageprops", "explaintext": 1,
        "exsectionformat": "wiki", "inprop": "url", "ppprop": "disambiguation",
        "titles": title, "redirects": 1, "format": "json", "formatversion": 2,
    })
    response.raise_for_status()
    pages = response.json().get("query", {}).get("pages", [])
    page = pages[0] if pages else {}
    if page.get("missing") or "disambiguation" in page.get("pageprops", {}) or not page.get("extract"):
        return None

    intro, sections, current, skipping = [], [], None, False
    for line in page["extract"].splitlines():
        heading = HEADING.match(line)
        if heading:
            level, name = len(heading.group(1)), heading.group(2)
            if level == 2:
                skipping = name.strip().lower() in SKIPPED_SECTIONS
            if skipping:
                current = None
                continue
            current = {"title": name, "level": level, "text": []}
            sections.append(current)
        elif line.strip() and not skipping:
            (current["text"] if current else intro).append(line.strip())

    # Sections non vides, dans la limite de MAX_ARTICLE_CHARS
    kept, total = [], sum(len(p) for p in intro)
    for section in sections:
        text = "\n\n".join(section["text"])
        if not text or total + len(text) > MAX_ARTICLE_CHARS:
            continue
        total += len(text)
        kept.append({"title": section["title"], "level": section["level"], "text": text})

    if not intro and not kept:
        return None
    return {
        "title": page.get("title") or title,
        "language": language,
        "extract": "\n\n".join(intro),
        "sections": kept,
        "url": page.get("fullurl"),
        "license": "CC BY-SA 4.0",
    }


# ----------------------------------------------------------------------
# Galerie Commons
# ----------------------------------------------------------------------

def _osm_category(value) -> str | None:
    match = re.match(r"Category:(.+)", str(value or "").strip())
    return match.group(1) if match else None


async def _category_files(client: httpx.AsyncClient, category: str) -> list[str]:
    response = await client.get(COMMONS_API, params={
        "action": "query", "list": "categorymembers", "cmtitle": f"Category:{category}",
        "cmtype": "file", "cmlimit": 40, "format": "json",
    })
    response.raise_for_status()
    members = response.json().get("query", {}).get("categorymembers", [])
    return [m["title"] for m in members if m["title"].lower().endswith(PHOTO_EXTENSIONS)]


async def _nearby_files(client: httpx.AsyncClient, lat: float, lon: float) -> list[str]:
    response = await client.get(COMMONS_API, params={
        "action": "query", "list": "geosearch", "gscoord": f"{lat}|{lon}",
        "gsradius": NEARBY_RADIUS_M, "gsnamespace": 6, "gslimit": 30, "format": "json",
    })
    response.raise_for_status()
    items = response.json().get("query", {}).get("geosearch", [])
    return [item["title"] for item in items if item["title"].lower().endswith(PHOTO_EXTENSIONS)]
