"""Accès aux données : PostgreSQL/PostGIS (références, catalogue des lieux) et S3 (images).

Ce module lit et écrit, sans règle de reconnaissance. Toute erreur PostgreSQL devient
DatabaseUnavailable, avec un message lisible ; les coordonnées d'origine ne sont jamais modifiées.
"""
import fcntl
import json
import re
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cache, cached_property
from math import asin, cos, radians, sin, sqrt

import psycopg
from psycopg.types.json import Jsonb

import config

IMAGE_PREFIX = "reference-images/"
SAME_SPOT_M = 1.0  # deux géotags à moins d'un mètre : même point posé à la main sur la carte
EARTH_RADIUS_M = 6_371_000


class DatabaseUnavailable(Exception):
    """PostgreSQL injoignable, mal configuré ou schéma incomplet."""


class StorageUnavailable(Exception):
    """S3 mal configuré ou injoignable."""


# ======================================================================== PostgreSQL

def connect() -> psycopg.Connection:
    db = config.settings().database
    if not db.name or not db.user:
        raise DatabaseUnavailable("DB_NAME et DB_USER manquent dans .env")
    try:
        return psycopg.connect(host=db.host, port=db.port, dbname=db.name, user=db.user,
                               password=db.password, connect_timeout=db.connect_timeout_s)
    except psycopg.Error as error:
        raise DatabaseUnavailable(_first_line(error)) from error


@contextmanager
def transaction() -> Iterator[psycopg.Cursor]:
    """Curseur dans une transaction, validée à la sortie, annulée en cas d'erreur."""
    try:
        with connect() as conn, conn.cursor() as cursor:
            yield cursor
    except psycopg.Error as error:
        raise DatabaseUnavailable(_first_line(error)) from error


def rows(sql: str, params=None) -> list[tuple]:
    with transaction() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def value(sql: str, params=None):
    result = rows(sql, params)
    return result[0][0] if result else None


def execute(sql: str, params=None) -> int:
    """Modification simple ; renvoie le nombre de lignes touchées."""
    with transaction() as cursor:
        cursor.execute(sql, params)
        return cursor.rowcount


def _first_line(error: Exception) -> str:
    return (str(error).strip().splitlines() or [type(error).__name__])[0]


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distance à vol d'oiseau entre deux points (latitude, longitude), en mètres."""
    (lat1, lon1), (lat2, lon2) = a, b
    phi1, phi2 = radians(lat1), radians(lat2)
    h = (sin((phi2 - phi1) / 2) ** 2
         + cos(phi1) * cos(phi2) * sin(radians(lon2 - lon1) / 2) ** 2)
    return 2 * EARTH_RADIUS_M * asin(sqrt(h))


# ======================================================================== Références

@dataclass(frozen=True)
class Place:
    """Lieu du catalogue (places, OpenStreetMap) : identité et coordonnées vérifiées."""

    id: int
    name: str
    category: str
    latitude: float          # centre du lieu, pas la position d'une photo
    longitude: float
    source: str = "osm"
    external_id: str = ""
    names: dict = field(default_factory=dict)  # {"fr": "...", "en": "..."}
    alt_names: tuple[str, ...] = ()

    @property
    def point(self) -> tuple[float, float]:
        return self.latitude, self.longitude

    @property
    def label(self) -> str:
        """Nom lisible dans les logs (le nom principal OSM peut être en arabe)."""
        return self.names.get("fr") or self.names.get("en") or self.name

    @cached_property
    def name_words(self) -> tuple[frozenset[str], ...]:
        """Mots distinctifs de chacun de ses noms (un nom sans mot distinctif est ignoré)."""
        variants = dict.fromkeys([self.name, *self.names.values(), *self.alt_names])
        found = (frozenset(distinctive_words(variant)) for variant in variants)
        return tuple(words for words in found if words)

    @property
    def words(self) -> frozenset[str]:
        return frozenset().union(*self.name_words)


@dataclass(frozen=True)
class PlaceView:
    """Un lieu vu depuis le géotag d'une référence : calculé à chaque recherche, jamais stocké."""

    place: Place
    inside: bool                 # géotag dans le contour du lieu
    distance_m: float            # du géotag au contour (au point pour un lieu sans contour)
    edge: tuple[float, float]    # point du lieu le plus proche du géotag
    area_m2: float | None = None


@dataclass(frozen=True)
class Reference:
    id: int
    latitude: float       # géotag : position de l'appareil qui a pris la photo de référence
    longitude: float
    source: str
    external_id: str
    storage_key: str | None = None
    metadata: dict = field(default_factory=dict)
    same_spot_count: int | None = None  # photos du même auteur au même géotag (>= 2 : partagé)
    compass_angle: float | None = None  # cap de l'appareil (Mapillary), en degrés
    views: tuple[PlaceView, ...] = ()   # lieux du catalogue proches du géotag

    @property
    def point(self) -> tuple[float, float]:
        return self.latitude, self.longitude

    @property
    def heading(self) -> float | None:
        """Direction regardée par la caméra : celle recalculée par Mapillary (plus fiable que
        la boussole de l'appareil) sinon la boussole ; aucune pour un panorama 360°."""
        if self.metadata.get("is_pano"):
            return None
        computed = self.metadata.get("computed_compass_angle")
        return float(computed) if computed is not None else self.compass_angle


REFERENCES_QUERY = """
    SELECT r.id, r.latitude, r.longitude, r.source, r.external_id, r.storage_key,
           r.source_metadata,
           CASE WHEN r.source_metadata ? 'owner' THEN (
               SELECT COUNT(*) FROM reference_images s
               WHERE s.source = r.source
                 AND s.source_metadata->>'owner' = r.source_metadata->>'owner'
                 AND ST_DWithin(s.location, r.location, %(same_spot_m)s)
           ) END,
           r.compass_angle
    FROM reference_images r
    WHERE r.id = ANY(%(ids)s)
"""

# Lieux repères : catégorie qui se photographie (config.NAMING_CATEGORIES), contour connu ou
# nœud OSM (un chemin ou une relation sans contour, comme un rempart, n'a pas de position utile),
# contour pas trop vaste (une médina ne nomme rien)
def landmark_filter(alias: str) -> str:
    return (f"{alias}.category = ANY(%(categories)s)"
            f" AND ({alias}.area IS NOT NULL OR {alias}.external_id LIKE 'node/%%')"
            f" AND ({alias}.area IS NULL OR ST_Area({alias}.area) <= %(max_area)s)")


def landmark_params() -> dict:
    return {"categories": list(config.NAMING_CATEGORIES), "max_area": config.MAX_PLACE_AREA_M2}


PLACE_COLUMNS = ("p.id, p.name, p.category, p.latitude, p.longitude, p.source, p.external_id,"
                 " p.names, p.alt_names")

# Lieux repères dont le contour (ou le point) est à moins de %(radius)s m de chaque référence
VIEWS_QUERY = f"""
    SELECT r.id, {PLACE_COLUMNS},
           p.area IS NOT NULL AND ST_Covers(p.area, r.location),
           ST_Distance(COALESCE(p.area, p.location), r.location),
           ST_Y(e.point), ST_X(e.point), ST_Area(p.area)
    FROM reference_images r
    JOIN places p ON ST_DWithin(p.location, r.location, %(radius)s)
                  OR (p.area IS NOT NULL AND ST_DWithin(p.area, r.location, %(radius)s))
    CROSS JOIN LATERAL (
        SELECT CASE WHEN p.area IS NULL THEN p.location::geometry
                    ELSE ST_ClosestPoint(p.area::geometry, r.location::geometry) END AS point
    ) e
    WHERE r.id = ANY(%(ids)s) AND {landmark_filter("p")}
"""


def load_references(ids: list[int], views_m: float | None) -> dict[int, Reference]:
    """Références retrouvées par FAISS ; avec views_m, les lieux repères à cette distance de
    leur géotag (contours compris)."""
    if not ids:
        return {}
    params = {"ids": list(ids), "same_spot_m": SAME_SPOT_M}
    with transaction() as cursor:
        cursor.execute(REFERENCES_QUERY, params)
        found = cursor.fetchall()
        views = _views(cursor, list(ids), views_m) if views_m else {}
    return {row[0]: _reference(row, views.get(row[0], ())) for row in found}


def landmarks() -> list[Place]:
    """Tous les lieux repères, sans géométrie : leurs noms suffisent pour lire un titre."""
    return [_place(row) for row in rows(
        f"SELECT {PLACE_COLUMNS} FROM places p WHERE {landmark_filter('p')}", landmark_params())]


def catalog_version() -> tuple:
    """Change dès qu'un lieu est ajouté, modifié ou supprimé (python pipeline.py places)."""
    return tuple(rows("SELECT COUNT(*), MAX(updated_at) FROM places")[0])


def ids_near(latitude: float, longitude: float, radius_m: float) -> list[int]:
    """Références prises à moins de radius_m d'un point (index GIST sur location)."""
    return [row[0] for row in rows(
        "SELECT id FROM reference_images WHERE ST_DWithin(location,"
        " ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography, %(radius)s)",
        {"lat": latitude, "lon": longitude, "radius": radius_m})]


def storage_keys(ids: list[int]) -> dict[int, str]:
    return dict(rows("SELECT id, storage_key FROM reference_images"
                     " WHERE id = ANY(%s) AND storage_key IS NOT NULL", (list(ids),)))


def index_coverage(ids: list[int]) -> tuple[int, int]:
    """Parmi les IDs de l'index : combien existent dans PostgreSQL, combien ont une image S3."""
    found, with_image = rows("SELECT COUNT(*), COUNT(storage_key) FROM reference_images"
                             " WHERE id = ANY(%s)", (list(ids),))[0]
    return found, with_image


def schema_status() -> dict:
    """PostGIS, références et lieux (les migrations Laravel les créent), contours des lieux."""
    with transaction() as cursor:
        cursor.execute("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
        postgis = cursor.fetchone()
        cursor.execute("SELECT to_regclass('public.reference_images') IS NOT NULL,"
                       " to_regclass('public.places') IS NOT NULL")
        references, catalog = cursor.fetchone()
        cursor.execute("SELECT 1 FROM information_schema.columns WHERE table_schema = 'public'"
                       " AND table_name = 'places' AND column_name = 'area'")
        outlines = catalog and cursor.fetchone() is not None
        counts = (0, 0, 0)
        if outlines:
            cursor.execute("""SELECT COUNT(*), COUNT(area), COUNT(*) FILTER (
                                  WHERE area IS NULL AND external_id NOT LIKE 'node/%')
                              FROM places""")
            counts = cursor.fetchone()
    return {"postgis": postgis[0] if postgis else None, "references": references,
            "catalog": bool(outlines), "places": counts[0], "outlines": counts[1],
            "without_outline": counts[2]}


def _views(cursor, ids: list[int], radius_m: float) -> dict[int, tuple[PlaceView, ...]]:
    cursor.execute(VIEWS_QUERY, {"ids": ids, "radius": radius_m, **landmark_params()})
    places: dict[int, Place] = {}  # un même lieu partagé par toutes les références
    views: dict[int, list[PlaceView]] = {}
    for row in cursor.fetchall():
        reference_id, place_row = row[0], row[1:10]
        inside, distance, edge_lat, edge_lon, area = row[10:]
        place = places.setdefault(place_row[0], _place(place_row))
        views.setdefault(reference_id, []).append(PlaceView(
            place, bool(inside), float(distance), (float(edge_lat), float(edge_lon)),
            float(area) if area is not None else None))
    return {reference_id: tuple(found) for reference_id, found in views.items()}


def _place(row) -> Place:
    place_id, name, category, lat, lon, source, external_id, names, alt_names = row
    return Place(place_id, name, category, float(lat), float(lon), source, external_id,
                 names or {}, tuple(alt_names or ()))


def _reference(row, views) -> Reference:
    reference_id, lat, lon, source, external_id, key, metadata, same_spot, compass = row
    return Reference(reference_id, float(lat), float(lon), source, external_id, key,
                     metadata or {}, same_spot, None if compass is None else float(compass),
                     views)


# ======================================================================== Pipeline : écritures

def count_by_source() -> dict[str, int]:
    return dict(rows("SELECT source, COUNT(*) FROM reference_images GROUP BY source"))


def insert_references(source: str, images: list[dict]) -> int:
    """Nouvelles références ; une photo déjà connue (source, external_id) est ignorée."""
    inserted = 0
    with transaction() as cursor:
        for image in images:
            cursor.execute("""
                INSERT INTO reference_images (source, external_id, latitude, longitude, image_url,
                                              captured_at, compass_angle, source_metadata)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (source, external_id) DO NOTHING
            """, (source, str(image["external_id"]), image["latitude"], image["longitude"],
                  image["image_url"], image.get("captured_at"), image.get("compass_angle"),
                  Jsonb(image["metadata"]) if image.get("metadata") else None))
            inserted += cursor.rowcount
    return inserted


PENDING_UPLOAD = """storage_key IS NULL AND image_url IS NOT NULL
                    AND COALESCE(embedding_status, 'pending') <> 'unavailable'"""


def count_pending_uploads() -> int:
    return value(f"SELECT COUNT(*) FROM reference_images WHERE {PENDING_UPLOAD}")


def pending_uploads(after_id: int, limit: int) -> list[tuple[int, str, str]]:
    return rows(f"SELECT id, image_url, source FROM reference_images WHERE {PENDING_UPLOAD}"
                " AND id > %s ORDER BY id LIMIT %s", (after_id, limit))


def set_storage_key(reference_id: int, key: str) -> None:
    execute("UPDATE reference_images SET storage_key = %s, updated_at = NOW() WHERE id = %s",
            (key, reference_id))


def set_embedding_status(ids: list[int], status: str) -> None:
    if ids:
        execute("UPDATE reference_images SET embedding_status = %s, updated_at = NOW()"
                " WHERE id = ANY(%s)", (status, list(ids)))


def references_to_embed(include_unavailable: bool) -> list[tuple[int, str]]:
    query = "SELECT id, storage_key FROM reference_images WHERE storage_key IS NOT NULL"
    if not include_unavailable:
        query += " AND COALESCE(embedding_status, 'pending') <> 'unavailable'"
    return rows(query + " ORDER BY id")


def sync_embedding_statuses(done: set[int]) -> tuple[int, int]:
    """Statuts alignés sur les fichiers : calculées -> completed, interrompues -> pending."""
    ids = sorted(done)
    with transaction() as cursor:
        cursor.execute("UPDATE reference_images SET embedding_status = 'completed',"
                       " updated_at = NOW() WHERE id = ANY(%s)"
                       " AND embedding_status IS DISTINCT FROM 'completed'", (ids,))
        completed = cursor.rowcount
        cursor.execute("UPDATE reference_images SET embedding_status = 'pending',"
                       " updated_at = NOW() WHERE embedding_status = 'processing'"
                       " AND NOT (id = ANY(%s))", (ids,))
        return completed, cursor.rowcount


def count_missing_provenance(bbox, version: int) -> int:
    """Références Mapillary d'une zone enrichies par une version antérieure, ou jamais."""
    west, south, east, north = bbox
    return value("SELECT COUNT(*) FROM reference_images WHERE source = 'mapillary'"
                 " AND COALESCE(source_metadata->>'enrich_v', '0') <> %s"
                 " AND longitude BETWEEN %s AND %s AND latitude BETWEEN %s AND %s",
                 (str(version), west, east, south, north))


def merge_metadata(source: str, items: list[tuple[str, dict]]) -> set[str]:
    """Complète source_metadata ; renvoie les external_id réellement modifiés."""
    changed = set()
    with transaction() as cursor:
        for external_id, patch in items:
            cursor.execute("""
                UPDATE reference_images
                SET source_metadata = COALESCE(source_metadata, '{}'::jsonb) || %(patch)s,
                    updated_at = NOW()
                WHERE source = %(source)s AND external_id = %(external_id)s
                  AND NOT COALESCE(source_metadata, '{}'::jsonb) @> %(patch)s
            """, {"patch": Jsonb(patch), "source": source, "external_id": str(external_id)})
            if cursor.rowcount:
                changed.add(str(external_id))
    return changed


def data_report() -> dict:
    """Ce que la base permet de juger : provenance, géotags partagés, distance photo -> lieu."""
    with transaction() as cursor:
        cursor.execute("""
            SELECT source, COUNT(*), COUNT(storage_key),
                   COUNT(*) FILTER (WHERE source_metadata ? 'owner'),
                   COUNT(*) FILTER (WHERE source_metadata ? 'sequence'),
                   COUNT(*) FILTER (WHERE source_metadata ? 'creator_id')
            FROM reference_images GROUP BY source ORDER BY source""")
        report = {"sources": cursor.fetchall()}
        cursor.execute("SELECT COALESCE(embedding_status, 'pending'), COUNT(*)"
                       " FROM reference_images GROUP BY 1 ORDER BY 2 DESC")
        report["statuses"] = cursor.fetchall()
        cursor.execute("""
            SELECT COUNT(*), COALESCE(SUM(n), 0) FROM (
                SELECT COUNT(*) AS n FROM reference_images WHERE source = 'flickr'
                GROUP BY source_metadata->>'owner', latitude, longitude HAVING COUNT(*) >= 2
            ) shared""")
        report["shared_geotags"] = cursor.fetchone()
        cursor.execute("""
            SELECT COUNT(*) FILTER (WHERE source = 'flickr' AND COALESCE(
                       source_metadata->>'accuracy', '') ~ '^[0-9]+$'
                       AND (source_metadata->>'accuracy')::int < %s),
                   COUNT(*) FILTER (WHERE source = 'mapillary' AND COALESCE(
                       (source_metadata->>'is_pano')::boolean, false)),
                   COUNT(*) FILTER (WHERE source = 'mapillary' AND compass_angle IS NULL
                       AND NOT COALESCE(source_metadata, '{}') ? 'computed_compass_angle'),
                   COUNT(*) FILTER (WHERE source = 'mapillary'
                       AND COALESCE(source_metadata, '{}') ? 'computed_compass_angle')
            FROM reference_images""", (config.FLICKR_MIN_ACCURACY,))
        report["quality"] = cursor.fetchone()
    return report


# ======================================================================== Catalogue des lieux

# Mots génériques : ils décrivent un type de lieu, pas un lieu précis
GENERIC_WORDS = {
    "the", "of", "and", "at", "in", "a", "an", "le", "la", "les", "l", "de", "du", "des", "d",
    "et", "el", "al", "y", "del", "los", "las", "il", "lo", "di", "della", "e", "der", "die",
    "das", "und", "von", "ou", "sur", "en", "to", "from", "with", "on", "view", "vue",
    "marrakech", "marrakesh", "marrakesch", "marraquech", "marrakeche", "marrakeck", "maroc",
    "morocco", "marokko", "marruecos", "marocco", "medina", "ville", "city",
    "mosque", "mosquee", "mezquita", "moschea", "moschee", "masjid", "jamaa", "minaret",
    "minarete", "palace", "palais", "palacio", "palazzo", "palast", "garden", "gardens",
    "jardin", "jardins", "jardines", "giardino", "giardini", "garten", "museum", "musee",
    "museo", "square", "place", "plaza", "piazza", "platz", "gate", "porte", "puerta", "porta",
    "tor", "bab", "tomb", "tombs", "tombeaux", "tombeau", "tumbas", "tombe", "souk", "souks",
    "market", "marche", "mercado", "mercato", "restaurant", "ristorante", "restaurante", "cafe",
    "caffe", "coffee", "hotel", "riad", "dar", "hammam", "fountain", "fontaine", "fuente",
    "fontana", "park", "parc", "parque", "parco", "street", "rue", "calle", "via", "derb",
}
# Mots génériques qui annoncent une catégorie : départagent deux lieux de même nom
CATEGORY_WORDS = {
    "mosque": {"mosque", "mosquee", "mezquita", "moschea", "moschee", "masjid", "jamaa",
               "minaret", "minarete"},
    "garden": {"garden", "gardens", "jardin", "jardins", "jardines", "giardino", "garten"},
    "park": {"park", "parc", "parque", "parco"},
    "palace": {"palace", "palais", "palacio", "palazzo", "palast"},
    "museum": {"museum", "musee", "museo"},
    "square": {"square", "place", "plaza", "piazza", "platz"},
    "gate": {"gate", "porte", "puerta", "porta", "tor", "bab"},
    "tomb": {"tomb", "tombs", "tombeaux", "tombeau", "tumbas", "tombe"},
    "market": {"souk", "souks", "market", "marche", "mercado", "mercato"},
    "fountain": {"fountain", "fontaine", "fuente", "fontana"},
}


def normalize(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", ascii_text.lower()).strip()


def distinctive_words(text: str) -> tuple[str, ...]:
    return tuple(word for word in normalize(text).split()
                 if word not in GENERIC_WORDS and len(word) >= 3 and not word.isdigit())


def category_hints(text: str) -> set[str]:
    present = set(normalize(text).split())
    return {category for category, hints in CATEGORY_WORDS.items() if present & hints}


# Contour d'un chemin ou d'une relation OSM (GeoJSON MultiLineString) : PostGIS ferme les
# anneaux et forme les trous ; une ligne ouverte ne donne aucun contour (NULL)
AREA_FROM_OUTLINE = """(
    SELECT CASE WHEN g IS NULL OR ST_IsEmpty(g) THEN NULL ELSE ST_Multi(g)::geography END
    FROM (SELECT ST_CollectionExtract(ST_MakeValid(ST_BuildArea(
              ST_SetSRID(ST_GeomFromGeoJSON(%(outline)s), 4326))), 3) AS g) built)"""


def upsert_places(places: list[dict]) -> int:
    """Lieux importés ou mis à jour (même source et même identifiant d'origine : pas de doublon,
    même id interne) ; le contour d'un chemin ou d'une relation est recalculé à chaque import."""
    imported_at = datetime.now(UTC)
    with transaction() as cursor:
        cursor.executemany(f"""
            INSERT INTO places (name, names, alt_names, category, latitude, longitude, source,
                                external_id, wikidata_id, license, source_tags, imported_at, area)
            VALUES (%(name)s, %(names)s, %(alt_names)s, %(category)s, %(latitude)s,
                    %(longitude)s, %(source)s, %(external_id)s, %(wikidata_id)s, %(license)s,
                    %(tags)s, %(imported_at)s, {AREA_FROM_OUTLINE})
            ON CONFLICT (source, external_id) DO UPDATE SET
                name = EXCLUDED.name, names = EXCLUDED.names, alt_names = EXCLUDED.alt_names,
                category = EXCLUDED.category, latitude = EXCLUDED.latitude,
                longitude = EXCLUDED.longitude, wikidata_id = EXCLUDED.wikidata_id,
                license = EXCLUDED.license, source_tags = EXCLUDED.source_tags,
                imported_at = EXCLUDED.imported_at, area = EXCLUDED.area, updated_at = NOW()
        """, [{**place, "names": Jsonb(place["names"]), "alt_names": Jsonb(place["alt_names"]),
               "tags": Jsonb(place["tags"]), "imported_at": imported_at,
               "outline": json.dumps(place["outline"]) if place.get("outline") else None}
              for place in places])
    return len(places)


def coverage_by_place(indexed_ids, radius_m: float) -> list[tuple]:
    """Pour chaque lieu repère : références prises dans son contour ou à moins de radius_m,
    avec image S3, avec embedding calculé, présentes dans l'index chargé."""
    with transaction() as cursor:
        cursor.execute("CREATE TEMP TABLE indexed_ids (id bigint PRIMARY KEY) ON COMMIT DROP")
        with cursor.copy("COPY indexed_ids (id) FROM STDIN") as copy:
            for reference_id in indexed_ids:
                copy.write_row((int(reference_id),))
        cursor.execute(f"""
            SELECT p.id, COALESCE(p.names->>'fr', p.names->>'en', p.name), p.name, p.category,
                   COUNT(r.id), COUNT(r.storage_key),
                   COUNT(*) FILTER (WHERE r.embedding_status = 'completed'),
                   COUNT(i.id), p.area IS NOT NULL
            FROM places p
            LEFT JOIN reference_images r
                   ON ST_DWithin(COALESCE(p.area, p.location), r.location, %(radius)s)
            LEFT JOIN indexed_ids i ON i.id = r.id
            WHERE {landmark_filter("p")}
            GROUP BY p.id ORDER BY COUNT(r.id) DESC""", {"radius": radius_m, **landmark_params()})
        return cursor.fetchall()


def references_at_place(place_id: int, radius_m: float) -> list[int]:
    """Références prises dans le contour d'un lieu, ou à moins de radius_m de lui."""
    return [row[0] for row in rows("""
        SELECT r.id FROM places p JOIN reference_images r
          ON ST_DWithin(COALESCE(p.area, p.location), r.location, %(radius)s)
        WHERE p.id = %(id)s""", {"id": place_id, "radius": radius_m})]


# ======================================================================== S3

@cache
def s3():
    import boto3
    from botocore.config import Config

    return boto3.client("s3", config=Config(
        max_pool_connections=16, connect_timeout=10, read_timeout=60,
        retries={"max_attempts": 5, "mode": "standard"}))


def bucket() -> str:
    name = config.settings().s3_bucket
    if not name:
        raise StorageUnavailable("AWS_S3_BUCKET manquant dans .env")
    return name


def storage_key(reference_id: int) -> str:
    return f"{IMAGE_PREFIX}{reference_id}.jpg"


def put_image(data: bytes, key: str) -> None:
    s3().put_object(Bucket=bucket(), Key=key, Body=data, ContentType="image/jpeg")


def get_image(key: str) -> bytes:
    response = s3().get_object(Bucket=bucket(), Key=key)
    with response["Body"] as body:
        return body.read()


def stored_keys() -> set[str]:
    """Images déjà présentes dans le bucket : elles ne sont jamais retéléchargées."""
    pages = s3().get_paginator("list_objects_v2").paginate(Bucket=bucket(), Prefix=IMAGE_PREFIX)
    return {item["Key"] for page in pages for item in page.get("Contents", [])}


def presigned_url(key: str, ttl_s: int) -> str:
    return s3().generate_presigned_url("get_object", Params={"Bucket": bucket(), "Key": key},
                                       ExpiresIn=ttl_s)


def is_missing_object(error: Exception) -> bool:
    """L'image n'existe pas dans le bucket : réessayer ne servira à rien."""
    response = getattr(error, "response", None) or {}
    return response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound")


# ======================================================================== Verrous locaux

def try_lock(path):
    """Verrou exclusif gardé tant que le fichier renvoyé reste ouvert ; None s'il est déjà pris."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def is_locked(path) -> bool:
    """Une autre opération (service, embed...) tient-elle ce verrou en ce moment ?"""
    if not path.exists():
        return False
    handle = try_lock(path)
    if handle:
        handle.close()
    return handle is None
