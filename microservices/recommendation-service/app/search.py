"""Recherche de lieux (onglet « Search » de l'application).

Deux sources :
  1. le catalogue des lieux (OpenStreetMap, enrichi par Wikidata / Wikivoyage) : recherche
     plein texte tolérante (accents, majuscules, petites fautes de frappe), dans les noms
     (toutes langues) et par type de lieu (« museum », « jardin », « riad »...) ;
  2. Wikimedia Commons : photos correspondant à la recherche ; une photo géolocalisée à moins
     de 150 m d'un lieu du catalogue est rattachée à ce lieu (pour ouvrir sa fiche).
"""

import logging
import re
import unicodedata
from collections import OrderedDict
from difflib import SequenceMatcher

import httpx

from app.geo import distance_km
from app.photos import COMMONS_API, PHOTO_EXTENSIONS, _plain_text

logger = logging.getLogger("uvicorn.error")

# Mots qui désignent un type de lieu (anglais, français, espagnol, italien) → catégories du catalogue
CATEGORY_WORDS: dict[str, tuple[str, ...]] = {
    "museum": ("museum", "museums", "musee", "musees", "museo", "museos", "gallery", "galerie"),
    "monument": ("monument", "monuments", "palace", "palais", "palacio", "palazzo", "mosque", "mosquee",
                 "mezquita", "moschea", "tomb", "tombeau", "tombeaux", "madrasa", "medersa", "kasbah",
                 "historic", "historique", "heritage"),
    "garden": ("garden", "gardens", "jardin", "jardins", "giardino", "park", "parc", "parque", "parco"),
    "nature": ("nature", "mountain", "montagne", "valley", "vallee", "waterfall", "cascade", "desert"),
    "viewpoint": ("viewpoint", "view", "panorama", "belvedere", "mirador"),
    "souk": ("souk", "souks", "market", "marche", "mercado", "mercato", "bazaar"),
    "shop": ("shop", "shops", "boutique", "shopping", "tienda", "negozio", "craft", "artisanat"),
    "hammam_spa": ("hammam", "spa", "bath", "bain"),
    "restaurant": ("restaurant", "restaurants", "restaurante", "ristorante", "food", "eat", "manger",
                   "dinner", "lunch", "diner", "dejeuner", "tajine"),
    "cafe": ("cafe", "cafes", "coffee", "caffe", "tea"),
    "bar": ("bar", "bars", "pub"),
    "hotel": ("hotel", "hotels", "hostal", "albergo", "sleep", "dormir"),
    "riad": ("riad", "riads"),
    "guest_house": ("guesthouse", "guest", "maison", "dhote"),
    "hostel": ("hostel", "auberge", "ostello"),
    "camping": ("camping", "camp", "bivouac"),
    "attraction": ("attraction", "attractions", "sight", "sights", "visit", "visiter"),
    "zoo": ("zoo",),
}
WORD_TO_CATEGORIES: dict[str, set[str]] = {}
for _category, _words in CATEGORY_WORDS.items():
    for _word in _words:
        WORD_TO_CATEGORIES.setdefault(_word, set()).add(_category)

# Mots ignorés dans la requête (« le musée de Marrakech » → « musee »)
STOP_WORDS = {
    "the", "a", "an", "of", "in", "at", "and", "le", "la", "les", "l", "de", "du", "des", "d", "en",
    "et", "el", "los", "las", "del", "il", "lo", "di", "e", "y", "marrakech", "marrakesh", "near",
}

COMMONS_RADIUS_KM = 0.15


def normalize(text: str) -> str:
    """minuscules, sans accents ni ponctuation (l'arabe et le tifinagh sont conservés)."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(char for char in text if not unicodedata.combining(char)).lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def _similar(a: str, b: str) -> bool:
    """Petite faute de frappe tolérée (« koutubia » ≈ « koutoubia ») sur les mots d'au moins 4 lettres."""
    return len(a) >= 4 and abs(len(a) - len(b)) <= 2 and SequenceMatcher(None, a, b).ratio() >= 0.8


class PlaceSearch:
    def __init__(self, places: list[dict]):
        self.places = places
        self._index = [self._index_entry(place) for place in places]

    @staticmethod
    def _index_entry(place: dict) -> tuple[dict, str, set[str]]:
        names = [place["name"], place.get("local_name") or "", *place.get("names", {}).values(),
                 *place.get("includes", [])]   # « berber museum » → Jardin Majorelle
        text = normalize(" ".join(names))
        return place, text, set(text.split())

    def search(self, query: str, limit: int = 20) -> list[dict]:
        terms = [term for term in normalize(query).split() if term not in STOP_WORDS]
        if not terms:
            return []
        phrase = " ".join(terms)

        scored = []
        for place, text, words in self._index:
            score = 0.0
            for term in terms:
                if term in words:
                    score += 20                                   # mot exact du nom
                elif any(word.startswith(term) for word in words) and len(term) >= 2:
                    score += 14                                   # début de mot (« kout » → Koutoubia)
                elif len(term) >= 4 and term in text:
                    score += 10                                   # morceau de nom
                elif place["category"] in WORD_TO_CATEGORIES.get(term, ()):
                    score += 8                                    # type de lieu (« museum »)
                elif any(_similar(term, word) for word in words):
                    score += 9                                    # faute de frappe
                else:
                    score = 0                                     # chaque mot doit correspondre
                    break
            if score == 0:
                continue
            if text == phrase:
                score += 40                                       # nom exact
            elif text.startswith(phrase):
                score += 15
            scored.append((score + place["popularity"] * 1.5, place))

        scored.sort(key=lambda item: (-item[0], item[1]["name"]))
        return [place for _, place in scored[:limit]]


class CommonsSearch:
    """Photos Wikimedia Commons pour une recherche, mises en cache en mémoire."""

    def __init__(self, user_agent: str | None, places: list[dict], cache_size: int = 200):
        self.user_agent = user_agent
        self.places = places
        self._cache: OrderedDict[str, list[dict]] = OrderedDict()
        self._cache_size = cache_size

    async def search(self, query: str, limit: int = 12) -> list[dict]:
        key = normalize(query)
        if not self.user_agent or len(key) < 3:
            return []
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key][:limit]

        try:
            photos = await self._fetch(query)
        except httpx.HTTPError as error:
            logger.warning("Recherche Commons indisponible : %s", error)
            return []

        self._cache[key] = photos
        if len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return photos[:limit]

    async def _fetch(self, query: str) -> list[dict]:
        async with httpx.AsyncClient(timeout=15, headers={"User-Agent": self.user_agent}) as client:
            response = await client.get(COMMONS_API, params={
                "action": "query", "format": "json",
                "generator": "search", "gsrnamespace": 6, "gsrlimit": 20,
                "gsrsearch": f"{query} Marrakech filetype:bitmap",
                "prop": "imageinfo|coordinates", "iiprop": "url|extmetadata", "iiurlwidth": 400,
            })
            response.raise_for_status()
        pages = sorted(response.json().get("query", {}).get("pages", {}).values(),
                       key=lambda page: page.get("index", 0))

        photos = []
        for page in pages:
            info = (page.get("imageinfo") or [None])[0]
            if not info or not page["title"].lower().endswith(PHOTO_EXTENSIONS):
                continue
            meta = info.get("extmetadata", {})
            coordinates = (page.get("coordinates") or [None])[0]
            place = self._nearest_place(coordinates["lat"], coordinates["lon"]) if coordinates else None
            photos.append({
                "title": page["title"].removeprefix("File:").rsplit(".", 1)[0],
                "url": info.get("url"),
                "thumb_url": info.get("thumburl") or info.get("url"),
                "page_url": info.get("descriptionurl"),
                "author": _plain_text(meta.get("Artist", {}).get("value")),
                "license": _plain_text(meta.get("LicenseShortName", {}).get("value")),
                "license_url": meta.get("LicenseUrl", {}).get("value"),
                "source": "commons_search",
                "place_id": place["id"] if place else None,
                "place_name": place["name"] if place else None,
            })
        return photos

    def _nearest_place(self, lat: float, lon: float) -> dict | None:
        best, best_km = None, COMMONS_RADIUS_KM
        for place in self.places:
            km = distance_km(lat, lon, place["lat"], place["lon"])
            if km <= best_km:
                best, best_km = place, km
        return best
