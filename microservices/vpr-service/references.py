"""Références retrouvées par FAISS, lues dans PostgreSQL : position, provenance, lieux."""
import psycopg

from candidates import Candidate, PlaceLink
from database import get_connection

SAME_SPOT_M = 1.0  # deux géotags à moins d'un mètre : même point posé sur la carte

# same_spot_count : photos du même auteur Flickr au même géotag (index GIST sur location)
REFERENCES_QUERY = """
    SELECT r.id, r.latitude, r.longitude, r.source, r.external_id, r.storage_key,
           r.source_metadata, r.compass_angle,
           CASE WHEN r.source_metadata ? 'owner' THEN (
               SELECT COUNT(*) FROM reference_images s
               WHERE s.source = r.source
                 AND s.source_metadata->>'owner' = r.source_metadata->>'owner'
                 AND ST_DWithin(s.location, r.location, %(same_spot_m)s)
           ) END AS same_spot_count
    FROM reference_images r
    WHERE r.id = ANY(%(ids)s)
"""

PLACES_QUERY = """
    SELECT l.reference_image_id, p.id, p.name, p.category, p.latitude, p.longitude,
           p.source, p.external_id, p.names, l.method, l.confidence, l.status
    FROM reference_place_links l
    JOIN places p ON p.id = l.place_id
    WHERE l.reference_image_id = ANY(%(ids)s) AND l.status <> 'rejected'
"""

COVERAGE_QUERY = """
    SELECT COUNT(*), COUNT(storage_key)
    FROM reference_images
    WHERE id = ANY(%(ids)s)
"""


class ReferencesUnavailable(Exception):
    """PostgreSQL ne répond pas ou le schéma est incomplet : le service renvoie 503."""


# Associe chaque résultat FAISS (id, score) à sa référence, dans l'ordre du classement
def find_candidates(results: list[tuple[int, float]], with_places: bool = False) -> list[Candidate]:
    if not results:
        return []

    params = {"ids": [reference_id for reference_id, _ in results], "same_spot_m": SAME_SPOT_M}

    def read(cursor):
        cursor.execute(REFERENCES_QUERY, params)
        rows = {row[0]: row for row in cursor.fetchall()}
        links = _links(cursor, params) if with_places else {}
        return rows, links

    rows, links = _run(read)
    return [
        _to_candidate(rows[reference_id], score, links.get(reference_id, ()))
        for reference_id, score in results
        if reference_id in rows
    ]


# Parmi les IDs de l'index : combien existent dans PostgreSQL, et combien ont une image S3
def reference_coverage(ids: list[int]) -> tuple[int, int]:
    def read(cursor):
        cursor.execute(COVERAGE_QUERY, {"ids": ids})
        return cursor.fetchone()

    found, with_image = _run(read)
    return found, with_image


# Une image de référence indexée, pour vérifier l'accès S3 au démarrage
def sample_storage_key(ids: list[int]) -> str | None:
    def read(cursor):
        cursor.execute(
            "SELECT storage_key FROM reference_images"
            " WHERE id = ANY(%(ids)s) AND storage_key IS NOT NULL LIMIT 1",
            {"ids": ids[:1000]},
        )
        row = cursor.fetchone()
        return row[0] if row else None

    return _run(read)


# Version de PostGIS (None si l'extension manque) et présence du catalogue des lieux
def schema_status() -> dict:
    def read(cursor):
        cursor.execute("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
        postgis = cursor.fetchone()
        cursor.execute(
            "SELECT to_regclass('public.places') IS NOT NULL"
            " AND to_regclass('public.reference_place_links') IS NOT NULL"
        )
        places = cursor.fetchone()[0]
        counts = _place_counts(cursor) if places else (0, 0)
        return {"postgis": postgis[0] if postgis else None, "places": places,
                "placeCount": counts[0], "linkCount": counts[1]}

    return _run(read)


def _place_counts(cursor) -> tuple[int, int]:
    cursor.execute(
        "SELECT (SELECT COUNT(*) FROM places),"
        " (SELECT COUNT(*) FROM reference_place_links WHERE status <> 'rejected')"
    )
    return cursor.fetchone()


def _links(cursor, params) -> dict[int, tuple[PlaceLink, ...]]:
    cursor.execute(PLACES_QUERY, params)
    links: dict[int, list[PlaceLink]] = {}
    for reference_id, *place in cursor.fetchall():
        links.setdefault(reference_id, []).append(_to_link(*place))
    return {reference_id: tuple(found) for reference_id, found in links.items()}


def _run(read):
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                return read(cursor)
    except psycopg.Error as error:
        raise ReferencesUnavailable(str(error).strip()) from error


def _to_candidate(row, score: float, places) -> Candidate:
    (reference_id, latitude, longitude, source, external_id, storage_key,
     metadata, compass_angle, same_spot_count) = row
    return Candidate(
        reference_id=reference_id,
        score=score,
        latitude=float(latitude),
        longitude=float(longitude),
        source=source,
        external_id=external_id,
        storage_key=storage_key,
        metadata=metadata,
        compass_angle=compass_angle,
        same_spot_count=same_spot_count,
        places=places,
    )


def _to_link(place_id, name, category, latitude, longitude, source, external_id, names,
             method, confidence, status) -> PlaceLink:
    return PlaceLink(
        place_id=place_id,
        name=name,
        category=category,
        latitude=float(latitude),
        longitude=float(longitude),
        source=source,
        external_id=external_id,
        names=names or {},
        method=method,
        confidence=confidence,
        status=status,
    )
