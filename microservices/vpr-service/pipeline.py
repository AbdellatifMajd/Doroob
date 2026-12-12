"""Préparation et maintenance des données VPR, en une seule commande (aucune n'est appelée par le
service : aucune API externe n'intervient pendant une reconnaissance).

    python pipeline.py setup      # état des lieux, puis étapes manquantes dans l'ordre
    python pipeline.py collect    # références Mapillary et Flickr (zones déjà terminées ignorées)
    python pipeline.py upload     # images manquantes vers S3 (jamais celles déjà présentes)
    python pipeline.py enrich     # provenance Mapillary manquante (séquence, auteur)
    python pipeline.py places     # lieux OpenStreetMap et associations photo -> lieu par titre
    python pipeline.py embed      # embeddings manquants, puis actualisation de l'index
    python pipeline.py index      # reconstruction de l'index FAISS (flat ou ivfpq)
    python pipeline.py check      # contrôle des ressources avant un test depuis le téléphone

Chaque opération reprend après interruption et ne refait pas ce qui est fait. Une opération
coûteuse (API, S3, GPU) annonce son ampleur et demande confirmation (--yes pour l'accepter).
"""
import argparse
import faulthandler
import hashlib
import json
import random
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from io import BytesIO
from pathlib import Path

import numpy as np
import requests
from PIL import Image

import config
import repository

CONFIRM_ABOVE = 100           # au-delà de ce nombre d'éléments, confirmation demandée
MIN_FREE_MEMORY = 1.5e9         # mémoire disponible minimale pour charger MegaLoc
RETRY_STATUSES = {429, 500, 502, 503, 504}
USER_AGENT = "doroob-vpr-pipeline/2.0 (collecte ponctuelle, une requête par zone)"


class ApiError(Exception):
    """API externe inexploitable après plusieurs tentatives (ou erreur définitive)."""


# ======================================================================== Outils communs

def fetch_json(method: str, url: str, *, attempts: int = 4, timeout=60, check=None, **kwargs):
    """Appel d'API repris sur 429, 5xx, délai dépassé, JSON invalide ou incomplet.

    Respecte Retry-After, attend de plus en plus longtemps, abandonne après `attempts` essais.
    check(payload) renvoie la raison d'une réponse incomplète, ou None si elle est exploitable.
    """
    error = None
    for attempt in range(1, attempts + 1):
        response = None
        try:
            response = requests.request(method, url, timeout=timeout, **kwargs)
            if response.status_code in RETRY_STATUSES:
                raise ApiError(f"HTTP {response.status_code}")
            response.raise_for_status()
            payload = response.json()
            problem = check(payload) if check else None
            if problem:
                raise ApiError(problem)
            return payload
        except requests.HTTPError as definitive:  # 4xx autre que 429 : réessayer ne sert à rien
            raise ApiError(f"HTTP {response.status_code} sur {url}") from definitive
        except (requests.RequestException, ValueError, ApiError) as temporary:
            error = temporary
            if attempt < attempts:
                delay = retry_delay(response, attempt)
                print(f"   {url} : {error} -> nouvelle tentative dans {delay:.0f} s", flush=True)
                time.sleep(delay)
    raise ApiError(f"{url} : {error} ({attempts} tentatives)")


def retry_delay(response, attempt: int, cap_s: float = 120.0) -> float:
    header = response.headers.get("Retry-After") if response is not None else None
    if header:
        try:
            return min(cap_s, max(0.0, float(header)))
        except ValueError:
            try:
                wait = parsedate_to_datetime(header) - datetime.now(UTC)
                return min(cap_s, max(0.0, wait.total_seconds()))
            except (TypeError, ValueError):
                pass
    return min(cap_s, 2.0 ** attempt + random.uniform(0, 1))


def confirm(question: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print(f"{question} -> non (relancer avec --yes pour l'accepter)")
        return False
    return input(f"{question} [o/N] ").strip().lower() in ("o", "oui", "y", "yes")


def hold_lock(settings, name: str):
    handle = repository.try_lock(settings.lock_path(name))
    if handle is None:
        raise SystemExit(f"Arrêt : « {name} » tourne déjà dans un autre terminal")
    return handle


def refuse_if_service_runs(settings, force: bool) -> None:
    """MegaLoc et l'index tiennent déjà la mémoire du service : pas de second chargement."""
    if repository.is_locked(settings.lock_path("service")) and not force:
        raise SystemExit("Le service VPR tourne : arrête-le avant (mémoire limitée), ou --force")


def load_state(settings) -> dict:
    path = settings.data_dir / "pipeline-state.json"
    return json.loads(path.read_text()) if path.exists() else {}


def save_state(settings, state: dict) -> None:
    path = settings.data_dir / "pipeline-state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=1))
    temp.replace(path)


def split_zone(bbox, n: int):
    west, south, east, north = bbox
    dx, dy = (east - west) / n, (north - south) / n
    for x in range(n):
        for y in range(n):
            yield (west + x * dx, south + y * dy, west + (x + 1) * dx, south + (y + 1) * dy)


def zone_key(zone) -> str:
    return ",".join(f"{value:.5f}" for value in zone)


# ======================================================================== collect et enrich

MAPILLARY_API = "https://graph.mapillary.com/images"
MAPILLARY_LIMIT = 2000      # plafond d'une réponse de l'API : au-delà, la zone est découpée
MAX_SPLIT_DEPTH = 5
MAPILLARY_PAUSE_S = 0.5
PROVENANCE_FIELDS = "id,sequence,creator,computed_geometry,computed_compass_angle,is_pano"
COLLECT_FIELDS = ("id,geometry,computed_geometry,thumb_1024_url,captured_at,compass_angle,"
                  "computed_compass_angle,sequence,creator,is_pano")
# Version des métadonnées Mapillary : 2 ajoute le cap recalculé (computed_compass_angle).
# enrich ne repasse que sur les références d'une version antérieure.
ENRICH_VERSION = 2


def mapillary_images(zone, fields: str) -> list[dict]:
    token = config.settings().mapillary_token
    if not token:
        raise SystemExit("MAPILLARY_TOKEN manquant dans .env")
    payload = fetch_json(
        "GET", MAPILLARY_API, headers={"Authorization": f"OAuth {token}"},
        params={"bbox": ",".join(map(str, zone)), "fields": fields, "limit": MAPILLARY_LIMIT},
        check=lambda body: None if isinstance(body, dict) and isinstance(body.get("data"), list)
        else "réponse sans liste data")
    time.sleep(MAPILLARY_PAUSE_S)
    return payload["data"]


def walk_zone(zone, fields: str, handle, depth: int = 0) -> Counter:
    """Une zone ; une réponse pleine est découpée en 4. Échec ou saturation : zone incomplète."""
    try:
        images = mapillary_images(zone, fields)
    except ApiError as error:
        print(f"   [ERREUR] zone {zone_key(zone)} : {error}")
        return Counter(failed=1)
    result = Counter(received=len(images)) + handle(images)
    if len(images) < MAPILLARY_LIMIT:
        return result
    if depth >= MAX_SPLIT_DEPTH:
        print(f"   [ATTENTION] zone encore saturée : {zone_key(zone)}")
        return result + Counter(saturated=1)
    for sub_zone in split_zone(zone, 2):
        result += walk_zone(sub_zone, fields, handle, depth + 1)
    return result


def provenance(image: dict) -> dict:
    """Séquence et auteur (sans eux, des images d'une même prise de vue se confirmeraient), cap
    recalculé par Mapillary (direction regardée par la caméra). Le géotag n'est jamais modifié."""
    metadata = {
        "sequence": image.get("sequence"),
        "creator_id": (image.get("creator") or {}).get("id"),
        "position_source": "computed" if image.get("computed_geometry") else "gps",
        "is_pano": image.get("is_pano"),
        "computed_compass_angle": image.get("computed_compass_angle"),
        "enrich_v": ENRICH_VERSION,
    }
    return {key: value for key, value in metadata.items() if value is not None}


def mapillary_row(image: dict) -> dict | None:
    geometry = image.get("computed_geometry") or image.get("geometry")
    if not geometry or not image.get("thumb_1024_url"):
        return None
    longitude, latitude = geometry["coordinates"]
    captured = image.get("captured_at")
    return {"external_id": image["id"], "latitude": latitude, "longitude": longitude,
            "image_url": image["thumb_1024_url"], "compass_angle": image.get("compass_angle"),
            "captured_at": (datetime.fromtimestamp(int(captured) / 1000, tz=UTC)
                            if captured is not None else None),
            "metadata": provenance(image)}


def collect_mapillary(settings, grid: int, refresh: bool) -> None:
    state = load_state(settings)
    done = set(state.get("mapillary_zones", []))
    zones = list(split_zone(settings.area_bbox, grid))
    totals = Counter()

    def insert(images) -> Counter:
        rows = [row for row in map(mapillary_row, images) if row]
        return Counter(inserted=repository.insert_references("mapillary", rows))

    print(f"\nMapillary : {len(zones)} zones, {len(done)} déjà terminées")
    for number, zone in enumerate(zones, 1):
        if zone_key(zone) in done and not refresh:
            totals["skipped"] += 1
            continue
        result = walk_zone(zone, COLLECT_FIELDS, insert)
        complete = not result["failed"] and not result["saturated"]
        totals += result + Counter(incomplete=int(not complete))
        if complete:
            done.add(zone_key(zone))
        else:
            done.discard(zone_key(zone))
        save_state(settings, {**state, "mapillary_zones": sorted(done)})
        print(f"[{number}/{len(zones)}] {'terminée' if complete else 'INCOMPLÈTE'}"
              f" | reçues {result['received']} | nouvelles {result['inserted']}", flush=True)
    print(f"Mapillary : {totals['inserted']} nouvelles références, {totals['received']} réponses,"
          f" {totals['incomplete']} zone(s) incomplète(s) à relancer")


FLICKR_DATASET = "hf://datasets/do-me/Flickr-Geo/*.parquet"
FLICKR_LICENSES = (4, 5, 9, 11, 12)  # CC BY, CC BY-SA et CC0 seulement
FLICKR_VARIANTS = ("z", "c", "l", "h", "k", "3k", "4k", "5k", "6k")


def flickr_query() -> str:
    variants = " ".join(f"WHEN NULLIF(TRIM(url_{v}), '') IS NOT NULL AND width_{v} >= 640"
                        f" AND height_{v} >= 640 THEN url_{v}" for v in FLICKR_VARIANTS)
    original = ("WHEN NULLIF(TRIM(url_o), '') IS NOT NULL AND o_width >= 640"
                " AND o_height >= 640 THEN url_o")
    return f"""
        SELECT * FROM (
            SELECT id, owner, TRY_CAST(latitude AS DOUBLE), TRY_CAST(longitude AS DOUBLE),
                   accuracy, license, title, datetaken, CASE {variants} {original} END AS url
            FROM read_parquet(?)
            WHERE TRY_CAST(latitude AS DOUBLE) BETWEEN ? AND ?
              AND TRY_CAST(longitude AS DOUBLE) BETWEEN ? AND ?
              AND TRY_CAST(accuracy AS INTEGER) = 16 AND media = 'photo'
              AND license IN {FLICKR_LICENSES} AND NULLIF(TRIM(id), '') IS NOT NULL
        ) WHERE url IS NOT NULL"""


def flickr_row(row) -> dict:
    photo_id, owner, latitude, longitude, accuracy, license_id, title, taken, url = row
    return {"external_id": photo_id, "latitude": latitude, "longitude": longitude,
            "image_url": url,
            "metadata": {"owner": owner, "accuracy": accuracy, "license": license_id,
                         "title": title, "datetaken_raw": taken,
                         "source_url": f"https://www.flickr.com/photos/{owner}/{photo_id}"}}


def collect_flickr(settings, max_files: int | None, refresh: bool) -> None:
    import duckdb

    state = load_state(settings)
    done = set(state.get("flickr_files", []))
    west, south, east, north = settings.area_bbox
    conn = duckdb.connect()
    try:
        conn.execute("LOAD httpfs")
        files = sorted({row[0] for row in conn.execute("SELECT file FROM glob(?)",
                                                       [FLICKR_DATASET]).fetchall()})
        if max_files:
            files = random.Random(42).sample(files, min(max_files, len(files)))
        todo = [file for file in files if refresh or file not in done]
        print(f"\nFlickr : {len(files)} fichiers, {len(files) - len(todo)} déjà lus")
        inserted = failed = 0
        for number, file in enumerate(todo, 1):
            try:
                rows = conn.execute(flickr_query(), [file, south, north, west, east]).fetchall()
            except duckdb.Error as error:
                failed += 1
                print(f"   [ERREUR] {file} : {error}")
                continue
            inserted += repository.insert_references("flickr", list(map(flickr_row, rows)))
            done.add(file)
            save_state(settings, {**load_state(settings), "flickr_files": sorted(done)})
            print(f"[{number}/{len(todo)}] {len(rows)} photos, {inserted} nouvelles au total",
                  flush=True)
    finally:
        conn.close()
    print(f"Flickr : {inserted} nouvelles références, {failed} fichier(s) en erreur à relancer")


def cmd_collect(args) -> None:
    settings = config.settings()
    if not confirm(f"Collecter ({args.source}) : appels aux API, soumis à leurs quotas ?",
                   args.yes):
        return
    with hold_lock(settings, "collect"):
        if args.source in ("mapillary", "all"):
            collect_mapillary(settings, args.grid, args.refresh)
        if args.source in ("flickr", "all"):
            collect_flickr(settings, args.max_files, args.refresh)
    print(f"Références en base : {repository.count_by_source()}")


def cmd_enrich(args) -> None:
    """Provenance et cap des références Mapillary déjà collectées ; une zone à jour est ignorée."""
    settings = config.settings()
    zones = list(split_zone(settings.area_bbox, args.grid))
    missing = sum(repository.count_missing_provenance(zone, ENRICH_VERSION) for zone in zones)
    print(f"Références Mapillary à compléter (provenance ou cap recalculé) : {missing}")
    if not missing or not confirm("Interroger Mapillary sur les zones concernées ?", args.yes):
        return
    enriched: set[str] = set()

    def save(images) -> Counter:
        changed = repository.merge_metadata("mapillary",
                                            [(image["id"], provenance(image)) for image in images])
        enriched.update(changed)
        return Counter(updated=len(changed))

    totals = Counter()
    with hold_lock(settings, "enrich"):
        for number, zone in enumerate(zones, 1):
            waiting = repository.count_missing_provenance(zone, ENRICH_VERSION)
            if not waiting:
                totals["skipped"] += 1
                continue
            result = walk_zone(zone, PROVENANCE_FIELDS, save)
            totals += result
            state = "INCOMPLÈTE" if result["failed"] or result["saturated"] else "terminée"
            print(f"[{number}/{len(zones)}] {state} | {waiting} à compléter"
                  f" | réponses {result['received']}", flush=True)
    print(f"Réponses reçues : {totals['received']} | références enrichies (uniques) :"
          f" {len(enriched)} | zones déjà complètes : {totals['skipped']}")


# ======================================================================== upload

SOURCE_PAUSES_S = {"flickr": 2.0, "mapillary": 0.5}
MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
MAX_FAILURES_IN_ROW = 5
_next_request: dict[str, float] = {}
_rate_lock = threading.Lock()


def _wait_turn(source: str, extra_pause: float = 0.0) -> None:
    """Rythme global par source, partagé par tous les téléchargements en parallèle."""
    with _rate_lock:
        now = time.monotonic()
        allowed = max(now, _next_request.get(source, now)) + extra_pause
        _next_request[source] = allowed + SOURCE_PAUSES_S.get(source, 1.0)
    time.sleep(max(0.0, allowed - now))


def download(url: str, source: str, attempts: int = 3) -> bytes:
    """Téléchargement avec curl : Flickr refuse les requêtes de la bibliothèque requests."""
    status, pause = 0, 0.0
    for attempt in range(1, attempts + 1):
        _wait_turn(source, pause)
        result = subprocess.run(["curl", "-s", "-L", "--max-time", "40", "-w",
                                 "%{stderr}%{http_code}", url], capture_output=True)
        status, body = int(result.stderr.decode().strip() or 0), result.stdout
        if status == 200:
            if len(body) > MAX_DOWNLOAD_BYTES:
                raise ValueError("image trop volumineuse")
            return body
        if status in (404, 410):
            raise FileNotFoundError(f"HTTP {status}")
        if status and status < 500 and status != 429:
            raise RuntimeError(f"HTTP {status}")
        pause = 10.0 * 2 ** attempt if status == 429 else 2.0 ** attempt
    raise RuntimeError(f"{'HTTP ' + str(status) if status else 'connexion échouée'}"
                       f" après {attempts} tentatives")


def to_jpeg(data: bytes) -> bytes:
    with Image.open(BytesIO(data)) as image:
        output = BytesIO()
        image.convert("RGB").save(output, format="JPEG", quality=95)
        return output.getvalue()


def transfer(reference, existing: set[str]) -> str:
    reference_id, url, source = reference
    key = repository.storage_key(reference_id)
    try:
        if key not in existing:
            repository.put_image(to_jpeg(download(url, source)), key)
        repository.set_storage_key(reference_id, key)
        return "déjà dans S3" if key in existing else "stockées"
    except FileNotFoundError:
        repository.set_embedding_status([reference_id], "unavailable")
        return "indisponibles"
    except Exception as error:  # réseau, S3, image corrompue : réessayé au prochain lancement
        print(f"   réf {reference_id} ({source}) : {error}")
        return "échecs"


def cmd_upload(args) -> None:
    settings = config.settings()
    pending = repository.count_pending_uploads()
    print(f"Images de référence absentes de S3 : {pending}")
    if not pending:
        return
    if pending > CONFIRM_ABOVE and not confirm(
            f"Télécharger jusqu'à {pending} images (Flickr, Mapillary) et les envoyer dans S3 ?",
            args.yes):
        return
    with hold_lock(settings, "upload"):
        existing = repository.stored_keys()
        print(f"Images déjà présentes dans le bucket : {len(existing)} (jamais retéléchargées)")
        totals, in_a_row, last_id = Counter(), 0, 0
        with ThreadPoolExecutor(max_workers=min(4, settings.fetch_workers)) as pool:
            while batch := repository.pending_uploads(last_id, 200):
                last_id = batch[-1][0]
                for status in pool.map(lambda reference: transfer(reference, existing), batch):
                    totals[status] += 1
                    in_a_row = in_a_row + 1 if status == "échecs" else 0
                if in_a_row >= MAX_FAILURES_IN_ROW:
                    print("Trop d'échecs consécutifs (réseau, quota ?) : arrêt")
                    break
                print(f"   {sum(totals.values())}/{pending} | {dict(totals)}", flush=True)
    print(f"Résultat : {dict(totals)}")


# ======================================================================== places

OSM_LICENSE = "ODbL-1.0"
NAME_LANGUAGES = ("fr", "en", "es", "it", "de", "ar")
ALT_NAME_TAGS = ("alt_name", "old_name", "official_name", "short_name", "loc_name", "int_name")
# (clé OSM, valeur ou "*", catégorie Doroob) : la première règle qui s'applique l'emporte
CATEGORY_RULES = (
    ("building", "mosque", "mosque"), ("historic", "city_gate", "gate"),
    ("historic", "tomb", "tomb"), ("historic", "palace", "palace"),
    ("building", "palace", "palace"), ("tourism", "museum", "museum"),
    ("leisure", "garden", "garden"), ("leisure", "park", "park"),
    ("place", "square", "square"), ("amenity", "marketplace", "market"),
    ("amenity", "restaurant", "restaurant"), ("amenity", "cafe", "cafe"),
    ("tourism", "hotel", "hotel"), ("tourism", "guest_house", "guest_house"),
    ("amenity", "fountain", "fountain"), ("historic", "*", "monument"),
    ("tourism", "viewpoint", "viewpoint"), ("tourism", "attraction", "attraction"),
    ("tourism", "artwork", "attraction"),
)
AREA_RELATIONS = ("multipolygon", "boundary")  # seules relations qui décrivent une surface


def overpass_query(bbox) -> str:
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
out geom;"""


def _overpass_problem(payload) -> str | None:
    if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
        return "champ elements absent"
    if payload.get("remark"):  # dépassement de temps ou de mémoire : réponse tronquée
        return f"réponse incomplète : {payload['remark']}"
    return None


def osm_payload(settings, from_file: str | None, refresh: bool) -> dict:
    """Réponse Overpass gardée dans data/places/ : réimport hors ligne et provenance."""
    if from_file:
        return json.loads(Path(from_file).read_text())
    folder = settings.data_dir / "places"
    cached = sorted(folder.glob("osm-*.json"))
    if cached and not refresh:
        payload = json.loads(cached[-1].read_text())
        if has_outlines(payload):
            print(f"Réponse OpenStreetMap réutilisée : {cached[-1]} (--refresh pour la renouveler)")
            return payload
        print(f"{cached[-1].name} date d'avant les contours (out center) : nouvelle requête")
    errors = []
    for url in settings.overpass_urls:
        print(f"Requête Overpass : {url}")
        try:
            payload = fetch_json("POST", url, data={"data": overpass_query(settings.area_bbox)},
                                 headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                                 timeout=(15, 240), attempts=2, check=_overpass_problem)
        except ApiError as error:
            errors.append(str(error))
            continue
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"osm-{datetime.now():%Y%m%d-%H%M%S}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False))
        print(f"{len(payload['elements'])} éléments, copie : {path}")
        return payload
    raise SystemExit("Tous les serveurs Overpass ont échoué :\n - " + "\n - ".join(errors))


def osm_category(tags: dict) -> str | None:
    if tags.get("amenity") == "place_of_worship":
        return "mosque" if tags.get("religion") == "muslim" else "place_of_worship"
    for key, value, category in CATEGORY_RULES:
        if key in tags and value in ("*", tags[key]):
            is_riad = category in ("guest_house", "hotel") and "riad" in tags["name"].lower()
            return "riad" if is_riad else category
    return None


def has_outlines(payload: dict) -> bool:
    """Réponse « out geom » : chaque chemin ou relation a son emprise (bounds)."""
    return all("bounds" in element for element in payload.get("elements", [])
               if element.get("type") in ("way", "relation"))


def osm_outline(element: dict) -> dict | None:
    """Lignes du contour (GeoJSON MultiLineString) ; PostGIS en fait une surface, ou rien si
    elles ne se referment pas. Un mur ou un rempart fermé n'est pas une surface."""
    tags = element.get("tags", {})
    if (element["type"] == "node" or tags.get("area") == "no" or "barrier" in tags
            or tags.get("historic") == "citywalls"):
        return None
    if element["type"] == "way":
        parts = [element.get("geometry") or []]
    elif tags.get("type") in AREA_RELATIONS:
        parts = [member.get("geometry") or [] for member in element.get("members", [])
                 if member.get("type") == "way"]
    else:
        return None
    lines = [[[point["lon"], point["lat"]] for point in part if point] for part in parts]
    lines = [line for line in lines if len(line) >= 2]
    return {"type": "MultiLineString", "coordinates": lines} if lines else None


def osm_point(element: dict) -> dict | None:
    """Position d'un nœud ; centre de l'emprise d'un chemin ou d'une relation (comme out center)."""
    if "lat" in element:
        return element
    if "bounds" in element:
        box = element["bounds"]
        return {"lat": (box["minlat"] + box["maxlat"]) / 2,
                "lon": (box["minlon"] + box["maxlon"]) / 2}
    return element.get("center")


def osm_place(element: dict) -> dict | None:
    """Lieu nommé, de catégorie connue, avec son contour quand c'est une surface."""
    tags = element.get("tags", {})
    point = osm_point(element)
    category = osm_category(tags) if tags.get("name") else None
    if not point or not category:
        return None
    alt_names = [part.strip() for key in ALT_NAME_TAGS
                 for part in tags.get(key, "").split(";") if part.strip()]
    alt_names += [value for key, value in tags.items()
                  if key.startswith("name:") and key[5:] not in NAME_LANGUAGES]
    return {"name": tags["name"], "category": category, "latitude": float(point["lat"]),
            "longitude": float(point["lon"]), "source": "osm",
            "external_id": f"{element['type']}/{element['id']}",
            "names": {lang: tags[f"name:{lang}"] for lang in NAME_LANGUAGES
                      if tags.get(f"name:{lang}")},
            "alt_names": list(dict.fromkeys(alt_names)), "wikidata_id": tags.get("wikidata"),
            "license": OSM_LICENSE, "tags": tags, "outline": osm_outline(element)}


def cmd_places(args) -> None:
    """Lieux OpenStreetMap avec leur contour. Aucune association n'est stockée : le lieu que
    montre une référence se calcule à chaque reconnaissance (titre, géotag, cap, contour)."""
    settings = config.settings()
    payload = osm_payload(settings, args.from_file, args.refresh)
    places = [place for place in map(osm_place, payload.get("elements", [])) if place]
    categories = Counter(place["category"] for place in places)
    print(f"Lieux retenus (nommés, catégorie connue) : {len(places)} | "
          + ", ".join(f"{name} {count}" for name, count in categories.most_common()))
    print(f"Contours candidats (chemins et relations surfaciques) :"
          f" {sum(1 for place in places if place['outline'])}")
    if args.dry_run:
        print("--dry-run : rien n'est écrit")
        return
    print(f"Lieux importés ou mis à jour : {repository.upsert_places(places)}")
    status = repository.schema_status()
    print(f"Catalogue : {status['places']} lieux, {status['outlines']} avec contour,"
          f" {status['without_outline']} lignes ou contours non fermés (ignorés pour nommer)")


# ======================================================================== embed et index

LEGACY = (None, None)  # fichier d'embeddings écrit avant le suivi des versions
LEGACY_MIN_SIMILARITY = 0.99


def stored_ids(folder: Path) -> set[int]:
    ids: set[int] = set()
    for path in folder.glob("*.npz"):
        with np.load(path) as data:
            ids.update(data["ids"].tolist())
    return ids


def vector_problem(vectors: np.ndarray, count: int) -> str | None:
    if vectors.shape != (count, config.EMBEDDING_DIM):
        return f"dimensions {vectors.shape}, attendu ({count}, {config.EMBEDDING_DIM})"
    if not np.isfinite(vectors).all():
        return "valeurs NaN ou infinies"
    if not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=config.NORM_TOLERANCE):
        return "vecteurs non normalisés (similarité cosinus impossible)"
    return None


def save_batch(folder: Path, ids: list[int], vectors: np.ndarray, stamp: dict) -> None:
    """Écriture atomique, avec la version du prétraitement et l'empreinte du modèle."""
    path = folder / f"batch_{ids[0]}_{ids[-1]}_{time.time_ns()}.npz"
    temp = path.with_suffix(".tmp")
    with temp.open("wb") as file:
        np.savez(file, ids=np.array(ids, dtype=np.int64), embeddings=vectors,
                 embedding_version=np.array(stamp["version"]),
                 model_fingerprint=np.array(stamp["fingerprint"]))
    temp.replace(path)


def read_stamp(path: Path) -> tuple:
    """(version du prétraitement, empreinte du modèle), sans lire les vecteurs."""
    with np.load(path) as data:
        if "embedding_version" not in data.files:
            return LEGACY
        return str(data["embedding_version"]), str(data["model_fingerprint"])


def read_batch(path: Path) -> tuple[np.ndarray, np.ndarray, tuple]:
    with np.load(path) as data:
        ids, vectors = data["ids"].astype(np.int64), data["embeddings"].astype(np.float32)
    return ids, vectors, read_stamp(path)


def preflight(settings, done: int, count: int, assume_yes: bool) -> bool:
    """Ampleur annoncée avant tout calcul : S3, GPU, disque, mémoire."""
    import psutil

    needed = count * (config.EMBEDDING_DIM * 4 + 200)
    free = shutil.disk_usage(settings.embeddings_dir).free
    memory = psutil.virtual_memory()
    bytes_per_value = {"flat": 4, "flat16": 2}.get(settings.index_type)
    print(f"Ampleur : {count} images lues dans S3 (transfert sortant facturé par AWS),"
          f" {count} calculs MegaLoc sur {settings.device}")
    print(f"Disque : {needed / 1e9:.1f} Go nécessaires, {free / 1e9:.1f} Go libres"
          f" | mémoire disponible : {memory.available / 1e9:.1f} Go sur {memory.total / 1e9:.0f}")
    if bytes_per_value:
        index_gb = (done + count) * config.EMBEDDING_DIM * bytes_per_value / 1e9
        print(f"Index {settings.index_type} final : {index_gb:.1f} Go de mémoire pour le service"
              + (" (index plus compact conseillé : README, « Index FAISS »)"
                 if index_gb > memory.total * 0.4 / 1e9 else ""))
    if needed > free * 0.9:
        print("Espace disque insuffisant : arrêt")
        return False
    if memory.available < MIN_FREE_MEMORY:
        print("Moins de 2 Go de mémoire disponible : ferme des applications ou réduis"
              " --batch-size, puis relance")
        return False
    return count <= CONFIRM_ABOVE or confirm("Lancer le calcul ?", assume_yes)


def fetch_reference(item):
    import engine

    reference_id, key = item
    try:
        return reference_id, engine.decode_reference(repository.get_image(key)), None
    except Exception as error:  # absente de S3, réseau, image corrompue : classée par l'appelant
        return reference_id, None, error


def embed_batch(batch, pool, model, settings, stamp: dict) -> Counter:
    ids = [reference_id for reference_id, _ in batch]
    print(f"lot {ids[0]}..{ids[-1]}", flush=True)  # dernière ligne visible avant un plantage natif
    repository.set_embedding_status(ids, "processing")
    images, ready, outcome = [], [], Counter()
    for reference_id, image, error in pool.map(fetch_reference, batch):
        if error is None:
            images.append(image)
            ready.append(reference_id)
            continue
        status = "unavailable" if repository.is_missing_object(error) else "failed"
        repository.set_embedding_status([reference_id], status)
        outcome[status] += 1
        print(f"   réf {reference_id} ({status}) : {error}")
    if not images:
        return outcome
    try:
        vectors = model.embed(images, len(images))
        problem = vector_problem(vectors, len(ready))
        if problem:
            raise ValueError(problem)
        save_batch(settings.embeddings_dir, ready, vectors, stamp)
    except Exception as error:  # lot entier réessayé au prochain lancement
        repository.set_embedding_status(ready, "failed")
        print(f"   lot {ready[0]}..{ready[-1]} en échec : {error}")
        return outcome + Counter(failed=len(ready))
    repository.set_embedding_status(ready, "completed")
    return outcome + Counter(completed=len(ready))


def generate(settings, todo: list, batch_size: int, workers: int) -> None:
    import torch

    import engine

    faulthandler.enable(all_threads=True)  # plantage natif : pile Python de chaque thread
    model = engine.load_model(settings)
    stamp = {"version": config.EMBEDDING_VERSION, "fingerprint": model.fingerprint}
    print(f"MegaLoc {model.repo} sur {model.device}, empreinte {model.fingerprint}"
          f" | lots de {batch_size}, {workers} téléchargements en parallèle")
    totals = Counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for start in range(0, len(todo), batch_size):
            batch = todo[start:start + batch_size]
            totals += embed_batch(batch, pool, model, settings, stamp)
            print(f"[{start + len(batch)}/{len(todo)}] {dict(totals)}", flush=True)
    print(f"Résultat : {dict(totals)}")
    del model
    if torch.backends.mps.is_available():
        torch.mps.empty_cache()  # mémoire rendue avant la construction de l'index


def cmd_embed(args) -> None:
    settings = config.settings()
    refuse_if_service_runs(settings, args.force)
    settings.embeddings_dir.mkdir(parents=True, exist_ok=True)
    with hold_lock(settings, "embed"):
        done = stored_ids(settings.embeddings_dir)
        completed, interrupted = repository.sync_embedding_statuses(done)
        if completed or interrupted:
            print(f"Statuts resynchronisés : {completed} completed, {interrupted} -> pending")
        todo = [reference for reference in repository.references_to_embed(
            args.include_unavailable) if reference[0] not in done][:args.limit]
        print(f"Embeddings déjà calculés : {len(done)} | à calculer : {len(todo)}")
        if todo and preflight(settings, len(done), len(todo), args.yes):
            generate(settings, todo, args.batch_size, args.workers)
    if not args.no_index:
        update_index(settings, args.force)


def update_index(settings, force: bool) -> None:
    """Actualisation à la fin d'un calcul contrôlé, seulement si les fichiers ont changé."""
    manifest = (json.loads(settings.manifest_path.read_text())
                if settings.manifest_path.exists() else {})
    files = sorted(settings.embeddings_dir.glob("*.npz"))
    if (manifest.get("files_digest"), manifest.get("index_type")) == (
            files_digest(settings, files), settings.index_type):
        print("Index FAISS déjà à jour")
        return
    with hold_lock(settings, "index"):
        build_index(settings, settings.index_type, evaluate=0, allow_legacy=False)


def files_digest(settings, files: list[Path]) -> str:
    """Empreinte des lots d'embeddings et de la vérification des anciens : index à refaire ?"""
    digest = hashlib.sha256("\n".join(path.name for path in files).encode())
    verification = settings.embeddings_dir / "legacy-verification.json"
    if verification.exists():
        digest.update(verification.read_bytes())
    return digest.hexdigest()[:16]


def legacy_verification(settings) -> dict:
    path = settings.embeddings_dir / "legacy-verification.json"
    return json.loads(path.read_text()) if path.exists() else {}


def scan_files(settings, files: list[Path], allow_legacy: bool) -> dict:
    """Validation de tous les lots avant d'écrire quoi que ce soit : dimension, normes, IDs,
    même prétraitement et même modèle partout ; anciens fichiers seulement s'ils sont vérifiés."""
    verification = legacy_verification(settings)
    verified = verification.get("files", {})
    seen: set[int] = set()
    stamps: Counter = Counter()
    legacy = Counter()
    for path in files:
        ids, vectors, stamp = read_batch(path)
        problem = vector_problem(vectors, len(ids))
        if problem or len(np.unique(ids)) != len(ids) or seen.intersection(ids.tolist()):
            raise SystemExit(f"{path.name} : {problem or 'identifiants dupliqués'}")
        seen.update(ids.tolist())
        if stamp == LEGACY:
            ok = verified.get(path.name, {}).get("similarity", 0) >= LEGACY_MIN_SIMILARITY
            legacy["verified" if ok else "unverified"] += len(ids)
            stamp = (config.EMBEDDING_VERSION, verification.get("model_fingerprint")) if ok \
                else LEGACY
        stamps[stamp] += 1
    versioned = {stamp for stamp in stamps if stamp != LEGACY}
    if len(versioned) > 1:
        raise SystemExit(f"Embeddings incompatibles mélangés : {dict(stamps)}")
    version, fingerprint = next(iter(versioned), LEGACY)
    if version and version != config.EMBEDDING_VERSION:
        raise SystemExit(f"Prétraitement {version} différent de {config.EMBEDDING_VERSION}")
    if legacy["unverified"] and not allow_legacy:
        raise SystemExit(f"{legacy['unverified']} embeddings anciens sans empreinte, non vérifiés :"
                         " python pipeline.py check --verify-legacy (recalcul d'un échantillon),"
                         " ou --allow-unverified-legacy pour les accepter sciemment")
    return {"count": len(seen), "fingerprint": fingerprint, "legacy": legacy}


def training_sample(files: list[Path], count: int, size: int) -> np.ndarray:
    """Vecteurs régulièrement espacés dans tous les lots : déterministe, mémoire bornée."""
    step, position, chosen = max(1, count // size), 0, []
    for path in files:
        _, vectors, _ = read_batch(path)
        rows = [i for i in range(len(vectors)) if (position + i) % step == 0]
        chosen.append(vectors[rows])
        position += len(vectors)
    return np.concatenate(chosen)[:size]


def build_index(settings, kind: str, evaluate: int, allow_legacy: bool) -> None:
    import faiss

    files = sorted(settings.embeddings_dir.glob("*.npz"))
    if not files:
        raise SystemExit("Aucun embedding : python pipeline.py embed")
    scan = scan_files(settings, files, allow_legacy)
    print(f"Index {kind} : {scan['count']} embeddings dans {len(files)} fichiers")
    params = {}
    if kind == "flat":
        index = faiss.IndexIDMap2(faiss.IndexFlatIP(config.EMBEDDING_DIM))
    elif kind == "flat16":
        index = faiss.IndexIDMap2(faiss.IndexScalarQuantizer(
            config.EMBEDDING_DIM, faiss.ScalarQuantizer.QT_fp16, faiss.METRIC_INNER_PRODUCT))
    else:
        minimum = 39 * 2 ** settings.pq_nbits  # 39 vecteurs par centroïde (recommandation FAISS)
        if scan["count"] < minimum:
            raise SystemExit(f"IVF-PQ demande au moins {minimum} vecteurs ({scan['count']} ici) :"
                             " rester en flat ou baisser VPR_PQ_NBITS")
        nlist = max(1, min(settings.ivf_nlist, scan["count"] // 39))
        size = min(scan["count"], max(40 * nlist, minimum))
        params = {"nlist": nlist, "m": settings.pq_m, "nbits": settings.pq_nbits,
                  "train_size": size}
        print(f"Entraînement IVF-PQ ({params}) : peut prendre plusieurs minutes", flush=True)
        index = faiss.IndexIVFPQ(faiss.IndexFlatIP(config.EMBEDDING_DIM), config.EMBEDDING_DIM,
                                 nlist, settings.pq_m, settings.pq_nbits,
                                 faiss.METRIC_INNER_PRODUCT)
        index.train(training_sample(files, scan["count"], size))
    for path in files:
        ids, vectors, _ = read_batch(path)
        index.add_with_ids(vectors, ids)
    if kind == "ivfpq":
        index.set_direct_map_type(faiss.DirectMap.Hashtable)
    write_index(settings, index, {
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"), "index_type": kind,
        "metric": "inner_product", "dimension": config.EMBEDDING_DIM, "count": int(index.ntotal),
        "embedding_version": config.EMBEDDING_VERSION, "model_fingerprint": scan["fingerprint"],
        "files": len(files), "files_digest": files_digest(settings, files),
        "legacy_verified": scan["legacy"]["verified"],
        "legacy_unverified": scan["legacy"]["unverified"], "params": params,
        "faiss_version": faiss.__version__})
    print(f"Index écrit : {settings.index_path} ({index.ntotal} vecteurs,"
          f" {settings.index_path.stat().st_size / 1e9:.2f} Go)")
    if evaluate and kind == "ivfpq":
        evaluate_recall(settings, index, files, evaluate)


def write_index(settings, index, manifest: dict) -> None:
    """Index et manifeste écrits à côté, puis échangés ; les précédents restent en .bak."""
    import faiss

    pairs = [(settings.index_path, None), (settings.manifest_path, manifest)]
    settings.index_path.parent.mkdir(parents=True, exist_ok=True)
    for path, content in pairs:
        temp = path.with_name(path.name + ".tmp")
        if content is None:
            faiss.write_index(index, str(temp))
        else:
            temp.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n")
    for path, _ in pairs:
        if path.exists():
            path.replace(path.with_name(path.name + ".bak"))
            print(f"Version précédente gardée : {path.name}.bak")
    for path, _ in pairs:
        path.with_name(path.name + ".tmp").replace(path)


def evaluate_recall(settings, index, files: list[Path], queries: int, k: int = 10) -> None:
    """Rappel d'IVF-PQ face à la recherche exacte (calcul en flux, sans second gros index)."""
    import faiss

    sample = training_sample(files, index.ntotal, queries)
    exact_scores = np.full((len(sample), k + 1), -np.inf, dtype=np.float32)
    exact_ids = np.full((len(sample), k + 1), -1, dtype=np.int64)
    for path in files:
        ids, vectors, _ = read_batch(path)
        scores = np.concatenate([exact_scores, sample @ vectors.T], axis=1)
        all_ids = np.concatenate([exact_ids, np.broadcast_to(ids, (len(sample), len(ids)))], 1)
        order = np.argsort(-scores, axis=1)[:, :k + 1]
        exact_scores = np.take_along_axis(scores, order, 1)
        exact_ids = np.take_along_axis(all_ids, order, 1)
    params = faiss.SearchParametersIVF(nprobe=settings.ivf_nprobe)
    _, found = index.search(sample, k + 1, params=params)
    # La requête est elle-même dans l'index : son propre ID est écarté des deux côtés
    exact = [row[1:] for row in exact_ids]
    approx = [[i for i in row if i != own][:k] for row, own in zip(found, exact_ids[:, 0],
                                                                   strict=True)]
    recall = np.mean([len(set(a) & set(e)) / k for a, e in zip(approx, exact, strict=True)])
    top1 = np.mean([bool(a) and a[0] == e[0] for a, e in zip(approx, exact, strict=True)])
    print(f"Évaluation sur {len(sample)} requêtes (nprobe {settings.ivf_nprobe}) :"
          f" rappel@{k} {recall:.3f}, même 1er résultat {top1:.3f}")


def cmd_index(args) -> None:
    settings = config.settings()
    refuse_if_service_runs(settings, args.force)
    with hold_lock(settings, "index"):
        build_index(settings, args.type or settings.index_type, args.evaluate,
                    args.allow_unverified_legacy)


# ======================================================================== check

SELF_MIN_SIMILARITY = 0.95  # une référence repassée dans la chaîne doit retrouver son vecteur


def section(text: str) -> None:
    print(f"\n{text}")


def ok(text: str) -> None:
    print(f"   ✅ {text}")


def warn(text: str) -> None:
    print(f"   ⚠️  {text}")


def check_database() -> dict:
    section("1. PostgreSQL, PostGIS et données")
    schema = repository.schema_status()
    if not schema["postgis"] or not schema["references"]:
        raise SystemExit("   ❌ PostGIS ou reference_images absents : applique les migrations")
    if not schema["catalog"]:
        warn("table places ou colonne area absente : cd backend && php artisan migrate")
    else:
        (ok if schema["outlines"] else warn)(
            f"PostGIS {schema['postgis']} | catalogue : {schema['places']} lieux,"
            f" {schema['outlines']} avec contour, {schema['without_outline']} lignes ou contours"
            " non fermés (ignorés pour nommer)"
            + ("" if schema["outlines"] else " : python pipeline.py places"))
    report = repository.data_report()
    for source, total, stored, owner, sequence, creator in report["sources"]:
        print(f"   {source:<10} {total:>7} références | image S3 {stored} | auteur Flickr"
              f" {owner} | séquence {sequence} | auteur Mapillary {creator}")
    print("   statuts d'embedding : " + ", ".join(f"{s} {n}" for s, n in report["statuses"]))
    points, photos = report["shared_geotags"]
    print(f"   géotags Flickr partagés (même auteur, même point) : {points} points,"
          f" {photos} photos")
    imprecise, panoramas, no_heading, computed = report["quality"]
    print(f"   géotags Flickr plus vagues que la rue : {imprecise} | Mapillary : {panoramas}"
          f" panoramas 360°, {no_heading} sans cap, {computed} avec cap recalculé"
          + (" (python pipeline.py enrich pour le compléter)" if no_heading or not computed
             else ""))
    return schema


def check_files(settings) -> set[int]:
    section("2. Embeddings, manifeste et index")
    stored = stored_ids(settings.embeddings_dir)
    files = list(settings.embeddings_dir.glob("*.npz"))
    legacy = sum(1 for path in files if read_stamp(path) == LEGACY)
    verified = len(legacy_verification(settings).get("files", {}))
    ok(f"{len(stored)} embeddings dans {len(files)} fichiers ({legacy} fichiers anciens sans"
       f" empreinte, dont {verified} vérifiés)")
    if not settings.index_path.exists():
        raise SystemExit(f"   ❌ index absent : {settings.index_path} (python pipeline.py index)")
    return stored


def check_engine(settings, stored: set[int]):
    import engine

    section("3. MegaLoc, index FAISS et cohérence avec la base")
    problem = engine.openmp_problem()
    if problem:
        raise SystemExit(f"   ❌ {problem}")
    model = engine.load_model(settings)
    ok(f"MegaLoc {model.repo} sur {model.device}, empreinte {model.fingerprint}")
    try:
        index, warnings = engine.load_index(settings, model.fingerprint)
        engine.check_dimension(model, index)
    except engine.IndexUnavailable as error:
        raise SystemExit(f"   ❌ {error}") from error
    for warning in warnings:
        warn(warning)
    ids = set(index.ids().tolist())
    ok(f"index {index.kind} : {index.size} vecteurs de dimension {index.dimension}")
    if stored - ids:
        warn(f"{len(stored - ids)} embeddings pas encore indexés : python pipeline.py index")
    found, with_image = repository.index_coverage(list(ids))
    (ok if found == len(ids) else warn)(f"IDs de l'index dans reference_images : {found} /"
                                        f" {len(ids)} (avec image S3 : {with_image})")
    return engine, model, index


def check_samples(settings, engine, recognizer, samples: int) -> bool:
    """Images de référence lues par URL signée (comme l'app), puis passées dans la chaîne réelle
    du service : chacune doit retrouver son propre vecteur dans l'index."""
    section(f"4. {samples} référence(s) de bout en bout : S3 (URL signée) puis reconnaissance")
    model, index = recognizer.model, recognizer.index
    keys = repository.storage_keys(random.sample(index.ids().tolist(), min(50, index.size)))
    passed = True
    for reference_id, key in list(keys.items())[:samples]:
        try:
            response = requests.get(repository.presigned_url(key, 300), timeout=30)
        except requests.RequestException as error:  # message sans l'URL signée
            raise SystemExit(f"   ❌ S3 injoignable ({type(error).__name__})") from None
        if response.status_code != 200:
            raise SystemExit(f"   ❌ URL signée refusée ({response.status_code}) pour {key} :"
                             " vérifie AWS_DEFAULT_REGION et les droits du bucket")
        photo = engine.decode_photo(response.content)
        similarity = float(index.vectors([reference_id])[0] @ model.embed([photo], 1)[0])
        recognition = recognizer.recognize(photo, None)
        rank = next((n for n, c in enumerate(recognition.candidates, 1) if c.id == reference_id),
                    None)
        good = similarity >= SELF_MIN_SIMILARITY
        passed = passed and good
        (ok if good else warn)(f"réf {reference_id} : similarité {similarity:.4f} avec son vecteur,"
                               f" rang {rank or 'hors liste'} | {_ms(recognition.timings)}")
        print("      " + engine.explain(recognition.decision, settings.rules))
    if not passed:
        warn("vecteurs différents : autre modèle, autre prétraitement, ou ID réattribué")
    return passed


def verify_legacy(settings, engine, model) -> None:
    """Un vecteur par ancien fichier, recalculé avec le modèle chargé : même modèle si identique."""
    section("Vérification des embeddings anciens (un échantillon par fichier)")
    path = settings.embeddings_dir / "legacy-verification.json"
    result = legacy_verification(settings)
    if result.get("model_fingerprint") not in (None, model.fingerprint):
        result = {}
    existing = {path.name for path in settings.embeddings_dir.glob("*.npz")}
    files = {name: item for name, item in result.get("files", {}).items() if name in existing}
    result.update(files=files, model_fingerprint=model.fingerprint,
                  embedding_version=config.EMBEDDING_VERSION)
    legacy = [p for p in sorted(settings.embeddings_dir.glob("*.npz"))
              if p.name not in files and read_stamp(p) == LEGACY]
    print(f"   {len(legacy)} fichier(s) à vérifier ({len(legacy)} images lues dans S3)")
    for number, batch_path in enumerate(legacy, 1):
        ids, vectors, _ = read_batch(batch_path)
        key = repository.storage_keys([int(ids[0])]).get(int(ids[0]))
        if not key:
            continue
        image = engine.decode_reference(repository.get_image(key))
        similarity = float(model.embed([image], 1)[0] @ vectors[0])
        files[batch_path.name] = {"reference_id": int(ids[0]), "similarity": round(similarity, 5)}
        if number % 50 == 0 or similarity < LEGACY_MIN_SIMILARITY:
            print(f"   [{number}/{len(legacy)}] {batch_path.name} : {similarity:.4f}", flush=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(result, indent=1))
        temp.replace(path)
    bad = [name for name, item in files.items() if item["similarity"] < LEGACY_MIN_SIMILARITY]
    (warn if bad else ok)(f"{len(files) - len(bad)} fichier(s) conformes, {len(bad)} différents"
                          + (" : à recalculer (supprimer ces fichiers puis embed)" if bad else
                             " : python pipeline.py index pour les intégrer"))


THIN_COVERAGE = 20       # références indexées en dessous desquelles un lieu est mal couvert


def check_coverage(settings, index, focus: str | None) -> list[tuple]:
    """Références prises dans le contour de chaque lieu repère, ou à moins de place_radius_m."""
    radius = settings.rules.place_radius_m
    section(f"5. Couverture des lieux repères : références prises dans le contour ou à"
            f" {radius:.0f} m (un titre peut aussi nommer un lieu photographié de plus loin)")
    rows = repository.coverage_by_place(index.ids().tolist(), radius)
    if not rows:
        warn("aucun lieu repère : python pipeline.py places")
        return []
    empty = sum(1 for row in rows if not row[7])
    thin = sum(1 for row in rows if 0 < row[7] < THIN_COVERAGE)
    (ok if not empty else warn)(f"{len(rows)} lieux repères | {empty} sans aucune référence"
                                f" indexée | {thin} avec moins de {THIN_COVERAGE}")
    wanted = repository.normalize(focus or "")
    chosen = ([row for row in rows if wanted in repository.normalize(f"{row[1]} {row[2]}")]
              if focus else sorted(rows, key=lambda row: row[7])[:10])
    print("   indexées | embeddings | S3 | références | lieu" + ("" if focus else
                                                               " (les 10 moins couverts)"))
    for _, label, _, category, refs, stored, embedded, indexed, outline in chosen:
        shape = "contour" if outline else "point"
        print(f"   {indexed:>8} | {embedded:>10} | {stored:>4} | {refs:>10} | {label}"
              f" ({category}, {shape})")
    if focus and not chosen:
        warn(f"aucun lieu repère ne correspond à « {focus} »")
    return chosen if focus else []


def check_retrieval(settings, engine, recognizer, sample: list[int]) -> None:
    """Chaque référence sert de photo de test, sans elle-même ni sa provenance : ses voisines
    sont-elles prises au même endroit, et la décision nomme-t-elle le lieu qu'elle montre ?"""
    rules = settings.rules
    section(f"6. Pertinence de FAISS et de la décision : {len(sample)} références comme photos"
            " de test (sans elles-mêmes, leur auteur, leur séquence ni leurs doublons)")
    recognizer.refresh_titles()
    tally, firsts, misses = Counter(), [], Counter()
    for reference in recognizer.references(sample).values():
        if engine.doubtful_reason(reference, rules.min_coordinate_decimals):
            tally["géotag douteux, ignorée"] += 1
            continue
        candidates = neighbours(engine, recognizer, reference)
        if not candidates:
            tally["aucune voisine d'une autre provenance"] += 1
            continue
        firsts.append(candidates[0].score)
        tally.update(retrieval_outcome(engine, recognizer, reference, candidates, misses))
    print_retrieval(rules, tally, firsts, misses)


def neighbours(engine, recognizer, reference) -> list:
    """Voisines FAISS d'une référence, sans elle-même, sa provenance ni ses quasi-doublons."""
    settings, rules = recognizer.settings, recognizer.rules
    vector = recognizer.index.vectors([reference.id])
    hits = recognizer.index.search(vector, 4 * settings.top_k)[0]
    found = recognizer.references([i for i, _ in hits])
    own = engine.provenance_keys(reference)
    kept = [engine.Candidate(found[i], score, True, frozenset({1}),
                             recognizer.sighting(found[i]))
            for i, score in hits if i in found and i != reference.id
            and score < rules.duplicate_similarity
            and not engine.provenance_keys(found[i]) & own]
    return kept[:2 * settings.top_k]


def retrieval_outcome(engine, recognizer, reference, candidates, misses: Counter) -> list[str]:
    rules = recognizer.rules
    near = [repository.distance_m(c.point, reference.point) <= rules.place_radius_m
            for c in candidates[:5]]
    duplicates = recognizer.near_duplicates([candidate.id for candidate in candidates])
    decision = engine.decide(candidates, rules, duplicates)
    outcome = ["testée", decision.status] + ["1re au même endroit"] * near[0] \
        + ["une des 5 premières au même endroit"] * any(near)
    expected = recognizer.sighting(reference)
    if expected:
        found = decision.place.found
        verdict = ("lieu juste" if found and engine.same_place(found, expected.place, rules)
                   else "autre lieu" if found else "aucun lieu")
        outcome += ["lieu attendu", verdict]
        if verdict != "lieu juste":
            misses[(expected.place.label, verdict)] += 1
    return outcome


def print_retrieval(rules, tally: Counter, firsts: list[float], misses: Counter) -> None:
    tested = tally["testée"]
    for reason in ("géotag douteux, ignorée", "aucune voisine d'une autre provenance"):
        if tally[reason]:
            print(f"   {reason} : {tally[reason]}")
    if not tested:
        warn("aucune référence testable")
        return
    print(f"   références testées : {tested} | 1re voisine à moins de"
          f" {rules.place_radius_m:.0f} m : {_share(tally, '1re au même endroit', tested)}"
          f" | au moins une des 5 premières :"
          f" {_share(tally, 'une des 5 premières au même endroit', tested)}")
    p10, median = np.percentile(firsts, [10, 50])
    print(f"   score de la 1re voisine : médiane {median:.3f}, 10 % sous {p10:.3f}"
          f" (seuils actuels : MEDIUM {rules.medium_score:.2f}, HIGH {rules.high_score:.2f})")
    print("   décisions : " + ", ".join(f"{status} {_share(tally, status, tested)}" for status
                                         in ("MATCH_FOUND", "PARTIAL_MATCH", "NO_MATCH")))
    expected = tally["lieu attendu"]
    if expected:
        print(f"   références qui montrent un lieu : {expected} | " + ", ".join(
            f"{verdict} {_share(tally, verdict, expected)}"
            for verdict in ("lieu juste", "autre lieu", "aucun lieu")))
    for (label, verdict), count in misses.most_common(10):
        print(f"      {count:>4} x {label} : {verdict}")


def _share(tally: Counter, key: str, total: int) -> str:
    return f"{tally[key]} ({100 * tally[key] / total:.0f} %)"


def retrieval_sample(index, focus: list[tuple], count: int, radius_m: float) -> list[int]:
    """Tirage reproductible dans l'index, ou parmi les références des lieux demandés."""
    indexed = index.ids().tolist()
    if focus:
        near = set().union(*(repository.references_at_place(row[0], radius_m) for row in focus))
        indexed = [reference_id for reference_id in indexed if reference_id in near]
    return random.Random(7).sample(indexed, min(count, len(indexed)))


def print_phone_setup(settings) -> None:
    section("7. Test depuis le téléphone (même Wi-Fi que l'ordinateur)")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("8.8.8.8", 80))  # choix de route UDP, aucun paquet envoyé
            ip = probe.getsockname()[0]
        except OSError:
            ip = "<IP de l'ordinateur>"
    print(f"   Service : python main.py (écoute {settings.host}:{settings.port})")
    print(f"   Téléphone : http://{ip}:{settings.port}/health doit répondre \"ready\": true")
    print(f"   mobile/.env.local : EXPO_PUBLIC_VPR_API_URL=http://{ip}:{settings.port}/recognitions")
    print("                       EXPO_PUBLIC_VPR_MOCK=false   puis : npx expo start --clear")


def cmd_check(args) -> int:
    settings = config.settings()
    refuse_if_service_runs(settings, args.force)
    print(f"Configuration valide | device {settings.device} | index {settings.index_type}"
          f" | {settings.index_path}")
    schema = check_database()
    stored = check_files(settings)
    engine, model, index = check_engine(settings, stored)
    if args.verify_legacy:
        verify_legacy(settings, engine, model)
    with_places = schema["catalog"]
    recognizer = engine.Recognizer(model, index, settings, with_places)
    passed = check_samples(settings, engine, recognizer, args.samples)
    focus = check_coverage(settings, index, args.place) if with_places else []
    if args.retrieval and not (args.place and not focus):
        sample = retrieval_sample(index, focus, args.retrieval, settings.rules.place_radius_m)
        check_retrieval(settings, engine, recognizer, sample)
    print_phone_setup(settings)
    return 0 if passed else 1


def _ms(timings: dict[str, float]) -> str:
    return " | ".join(f"{name} {ms:.0f} ms" for name, ms in timings.items())


# ======================================================================== setup

def cmd_setup(args) -> None:
    """État des lieux, puis seulement les étapes manquantes, dans l'ordre, avec confirmation."""
    yes = ["--yes"] if args.yes else []
    schema = repository.schema_status()
    if not schema["postgis"] or not schema["references"] or not schema["catalog"]:
        raise SystemExit("Schéma incomplet : cd backend && php artisan migrate (PostGIS requis,"
                         " colonne places.area)")
    counts = repository.count_by_source()
    print(f"Références : {counts or 'aucune'}")
    if not counts:
        run(["collect", "--source", "all", *yes])
    if repository.count_pending_uploads():
        run(["upload", *yes])
    run(["enrich", *yes])
    if not schema["outlines"]:
        run(["places"])  # catalogue vide ou importé sans contours : requête Overpass (out geom)
    else:
        print(f"Catalogue : {schema['places']} lieux, {schema['outlines']} avec contour (gardés)")
    run(["embed", *yes])
    print("\nÉtapes à jour. Contrôle complet : python pipeline.py check")


# ======================================================================== Ligne de commande

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, handler, help_text: str, yes: bool = True) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text)
        sub.set_defaults(handler=handler)
        if yes:
            sub.add_argument("--yes", action="store_true", help="accepte les confirmations")
        return sub

    settings = config.settings()
    collect = command("collect", cmd_collect, "références Mapillary et Flickr")
    collect.add_argument("--source", choices=("mapillary", "flickr", "all"), default="mapillary")
    collect.add_argument("--grid", type=int, default=10, help="zones par côté (défaut 10)")
    collect.add_argument("--max-files", type=int, help="fichiers Flickr lus au plus")
    collect.add_argument("--refresh", action="store_true", help="repasse aussi les zones finies")
    command("upload", cmd_upload, "images manquantes vers S3")
    enrich = command("enrich", cmd_enrich, "provenance Mapillary manquante")
    enrich.add_argument("--grid", type=int, default=10)
    places = command("places", cmd_places, "lieux OpenStreetMap et leurs contours", yes=False)
    places.add_argument("--from-file", help="réponse Overpass déjà téléchargée")
    places.add_argument("--refresh", action="store_true", help="nouvelle requête Overpass")
    places.add_argument("--dry-run", action="store_true")
    embed = command("embed", cmd_embed, "embeddings manquants puis index")
    embed.add_argument("--batch-size", type=int, default=settings.batch_size)
    embed.add_argument("--workers", type=int, default=settings.fetch_workers)
    embed.add_argument("--limit", type=int, help="nombre maximal de références (essai)")
    embed.add_argument("--include-unavailable", action="store_true",
                       help="réessaie les images déclarées absentes de S3")
    embed.add_argument("--no-index", action="store_true", help="n'actualise pas l'index")
    embed.add_argument("--force", action="store_true", help="même si le service tourne")
    index = command("index", cmd_index, "reconstruction de l'index FAISS", yes=False)
    index.add_argument("--type", choices=config.INDEX_TYPES, help="défaut : VPR_INDEX_TYPE")
    index.add_argument("--evaluate", type=int, default=0, metavar="N",
                       help="ivfpq : rappel mesuré sur N requêtes face à la recherche exacte")
    index.add_argument("--allow-unverified-legacy", action="store_true")
    index.add_argument("--force", action="store_true", help="même si le service tourne")
    check = command("check", cmd_check, "contrôle des ressources", yes=False)
    check.add_argument("--samples", type=int, default=3)
    check.add_argument("--retrieval", type=int, default=100, metavar="N",
                       help="références testées comme photos (défaut 100, 0 : aucune)")
    check.add_argument("--place", help="couverture et test limités aux lieux de ce nom")
    check.add_argument("--verify-legacy", action="store_true",
                       help="recalcule un vecteur par ancien fichier d'embeddings")
    check.add_argument("--force", action="store_true", help="même si le service tourne")
    command("setup", cmd_setup, "étapes manquantes, dans l'ordre")
    return parser


def run(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    print(f"\n===== {args.command} =====")
    return args.handler(args) or 0


def main() -> int:
    try:
        config.settings()
        return run(sys.argv[1:])
    except config.ConfigError as error:
        print(error, file=sys.stderr)
        return 2
    except (repository.DatabaseUnavailable, repository.StorageUnavailable, ApiError) as error:
        print(f"Arrêt : {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrompu : relancer la même commande reprend là où elle s'est arrêtée")
        return 130


if __name__ == "__main__":
    sys.exit(main())
