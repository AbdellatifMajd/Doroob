"""Photos des lieux, par ordre de préférence (cascade) :

  1. photo indiquée dans OpenStreetMap (tags wikimedia_commons / image) ;
  2. image principale Wikidata (propriété P18) ;
  3. photo géolocalisée sur Wikimedia Commons à moins de 100 m du lieu (« nearby » :
     proche, mais pas forcément le lieu lui-même) ;
  4. aucune → photo = null (l'application affiche une image de la catégorie).

Les photos Commons sont sous licence libre (souvent CC BY-SA) : l'auteur et la licence
sont renvoyés et DOIVENT être affichés sous la photo.

Résultats mis en cache dans data/photos.json (y compris « pas de photo »).
"""

import asyncio
import json
import logging
import re
from pathlib import Path
from urllib.parse import unquote

import httpx

logger = logging.getLogger("uvicorn.error")

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
THUMB_WIDTH = 800
NEARBY_RADIUS_M = 100
PHOTO_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")


class PhotoResolver:
    def __init__(self, cache_path: Path, user_agent: str | None, timeout_s: float = 20.0,
                 max_wait_s: float = 20.0):
        self.cache_path = cache_path
        self.user_agent = user_agent
        self.timeout_s = timeout_s
        # Temps d'attente maximal d'une requête : au-delà, la réponse part sans les photos
        # manquantes, qui continuent d'être cherchées en arrière-plan (visibles au prochain appel).
        self.max_wait_s = max_wait_s
        self._lock = asyncio.Lock()
        self._in_progress: set[str] = set()      # lieux dont la photo est en cours de recherche
        self._background: set[asyncio.Task] = set()
        try:
            self._cache: dict = json.loads(cache_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            self._cache = {}

    async def attach(self, places: list[dict], raw_tags: dict[str, dict]) -> None:
        """Ajoute place["photo"] à chaque lieu (dict ou None), en max_wait_s secondes au plus."""
        missing = [
            place for place in places
            if place["id"] not in self._cache and place["id"] not in self._in_progress
        ]
        if missing and self.user_agent:
            self._in_progress.update(place["id"] for place in missing)
            task = asyncio.create_task(self._resolve_and_store(missing, raw_tags))
            self._background.add(task)
            task.add_done_callback(self._background.discard)
            done, _ = await asyncio.wait({task}, timeout=self.max_wait_s)
            if not done:
                logger.info("Photos : %d lieu(x) encore en recherche en arrière-plan.", len(missing))

        for place in places:
            place["photo"] = self._cache.get(place["id"])

    async def _resolve_and_store(self, places: list[dict], raw_tags: dict[str, dict]) -> None:
        try:
            found = await self._resolve(places, raw_tags)
            async with self._lock:
                self._cache.update(found)
                self._save()
        except httpx.HTTPError as error:
            logger.warning("Photos indisponibles (Wikimedia) : %s", error)
        except Exception:
            logger.exception("Erreur pendant la recherche des photos")
        finally:
            self._in_progress.difference_update(place["id"] for place in places)

    # ------------------------------------------------------------------

    async def _resolve(self, places: list[dict], raw_tags: dict[str, dict]) -> dict:
        headers = {"User-Agent": self.user_agent}
        async with httpx.AsyncClient(timeout=self.timeout_s, headers=headers) as client:
            file_by_place: dict[str, tuple[str, str]] = {}   # id -> (File:..., source)
            direct: dict[str, dict] = {}                     # photo OSM hors Commons

            # 1. OpenStreetMap
            for place in places:
                tags = raw_tags.get(place["id"], {})
                title = _commons_title(tags.get("wikimedia_commons")) or _commons_title(tags.get("image"))
                if title:
                    file_by_place[place["id"]] = (title, "openstreetmap")
                elif str(tags.get("image", "")).startswith("https://"):
                    direct[place["id"]] = {
                        "url": tags["image"], "thumb_url": tags["image"], "source": "openstreetmap",
                        "author": None, "license": None, "license_url": None, "page_url": None,
                    }

            # 2. Wikidata P18
            pending = [p for p in places if p["id"] not in file_by_place and p["id"] not in direct]
            p18 = await _wikidata_images(client, [p["wikidata"] for p in pending if p.get("wikidata")])
            for place in pending:
                title = p18.get(place.get("wikidata") or "")
                if title:
                    file_by_place[place["id"]] = (title, "wikidata")

            # 3. Commons, photos géolocalisées autour du lieu
            pending = [p for p in pending if p["id"] not in file_by_place]
            semaphore = asyncio.Semaphore(4)

            async def nearby(place: dict) -> None:
                async with semaphore:
                    title = await _nearby_commons_photo(client, place["lat"], place["lon"])
                if title:
                    file_by_place[place["id"]] = (title, "commons_nearby")

            await asyncio.gather(*(nearby(place) for place in pending))

            # URL, auteur et licence de chaque fichier Commons
            infos = await _image_infos(client, sorted({title for title, _ in file_by_place.values()}))

        resolved: dict[str, dict | None] = {place["id"]: None for place in places}
        resolved.update(direct)
        for place_id, (title, source) in file_by_place.items():
            info = infos.get(title)
            if info:
                resolved[place_id] = {**info, "source": source}
        return resolved

    def _save(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(self._cache, ensure_ascii=False, indent=1), encoding="utf-8")


# ----------------------------------------------------------------------
# Wikimedia
# ----------------------------------------------------------------------

def _commons_title(value) -> str | None:
    """« File:X.jpg », « https://commons.wikimedia.org/wiki/File:X.jpg » → « File:X.jpg »."""
    if not value:
        return None
    match = re.search(r"(?:^|/wiki/)(File:[^?#]+)", str(value))
    if not match:
        return None
    title = unquote(match.group(1)).replace("_", " ")
    return title if title.lower().endswith(PHOTO_EXTENSIONS) else None


async def _wikidata_images(client: httpx.AsyncClient, qids: list[str]) -> dict[str, str]:
    images: dict[str, str] = {}
    qids = sorted(set(qid for qid in qids if re.fullmatch(r"Q\d+", qid)))
    for start in range(0, len(qids), 50):
        response = await client.get(WIKIDATA_API, params={
            "action": "wbgetentities", "ids": "|".join(qids[start:start + 50]),
            "props": "claims", "format": "json",
        })
        response.raise_for_status()
        for qid, entity in response.json().get("entities", {}).items():
            for claim in entity.get("claims", {}).get("P18", []):
                filename = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
                if filename and filename.lower().endswith(PHOTO_EXTENSIONS):
                    images[qid] = f"File:{filename}"
                    break
    return images


async def _nearby_commons_photo(client: httpx.AsyncClient, lat: float, lon: float) -> str | None:
    response = await client.get(COMMONS_API, params={
        "action": "query", "list": "geosearch", "gscoord": f"{lat}|{lon}",
        "gsradius": NEARBY_RADIUS_M, "gsnamespace": 6, "gslimit": 10, "format": "json",
    })
    response.raise_for_status()
    for item in response.json().get("query", {}).get("geosearch", []):
        if item["title"].lower().endswith(PHOTO_EXTENSIONS):
            return item["title"]
    return None


async def _image_infos(client: httpx.AsyncClient, titles: list[str]) -> dict[str, dict]:
    infos: dict[str, dict] = {}
    for start in range(0, len(titles), 50):
        response = await client.get(COMMONS_API, params={
            "action": "query", "titles": "|".join(titles[start:start + 50]),
            "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": THUMB_WIDTH,
            "format": "json",
        })
        response.raise_for_status()
        query = response.json().get("query", {})
        # Commons renvoie le titre normalisé (« File:a_b.jpg » → « File:A b.jpg »)
        renamed = {item["to"]: item["from"] for item in query.get("normalized", [])}
        for page in query.get("pages", {}).values():
            imageinfo = (page.get("imageinfo") or [None])[0]
            if not imageinfo:
                continue
            meta = imageinfo.get("extmetadata", {})
            infos[renamed.get(page["title"], page["title"])] = {
                "url": imageinfo.get("url"),
                "thumb_url": imageinfo.get("thumburl") or imageinfo.get("url"),
                "page_url": imageinfo.get("descriptionurl"),
                "author": _plain_text(meta.get("Artist", {}).get("value")),
                "license": _plain_text(meta.get("LicenseShortName", {}).get("value")),
                "license_url": meta.get("LicenseUrl", {}).get("value"),
            }
    return infos


def _plain_text(html: str | None) -> str | None:
    if not html:
        return None
    text = re.sub(r"<[^>]+>", "", html)
    return re.sub(r"\s+", " ", text).strip() or None
