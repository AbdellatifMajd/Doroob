"""Lecture et écriture du catalogue des lieux (tables places, reference_place_links).

Les décisions humaines sont protégées : un lien validé ou rejeté n'est jamais réécrit par un script.
"""
import json
from datetime import UTC, datetime

from psycopg.types.json import Jsonb

from database import get_connection
from place_catalog.linking import CatalogPlace, Link, TitledReference
from place_catalog.osm import Place

UPSERT_PLACE = """
    INSERT INTO places (name, names, alt_names, category, latitude, longitude, source,
                        external_id, wikidata_id, license, source_tags, imported_at)
    VALUES (%(name)s, %(names)s, %(alt_names)s, %(category)s, %(latitude)s, %(longitude)s,
            %(source)s, %(external_id)s, %(wikidata_id)s, %(license)s, %(tags)s, %(imported_at)s)
    ON CONFLICT (source, external_id) DO UPDATE SET
        name = EXCLUDED.name, names = EXCLUDED.names, alt_names = EXCLUDED.alt_names,
        category = EXCLUDED.category, latitude = EXCLUDED.latitude,
        longitude = EXCLUDED.longitude, wikidata_id = EXCLUDED.wikidata_id,
        license = EXCLUDED.license, source_tags = EXCLUDED.source_tags,
        imported_at = EXCLUDED.imported_at, updated_at = NOW()
"""

UPSERT_LINK = """
    INSERT INTO reference_place_links (reference_image_id, place_id, method, confidence, score,
                                       evidence)
    VALUES (%(reference_id)s, %(place_id)s, %(method)s, %(confidence)s, %(score)s, %(evidence)s)
    ON CONFLICT (reference_image_id, place_id, method) DO UPDATE SET
        confidence = EXCLUDED.confidence, score = EXCLUDED.score,
        evidence = EXCLUDED.evidence, updated_at = NOW()
    WHERE reference_place_links.status = 'auto'
"""

DELETE_AUTO_LINKS = "DELETE FROM reference_place_links WHERE method = %s AND status = 'auto'"


def upsert_places(places: list[Place]) -> int:
    imported_at = datetime.now(UTC)
    rows = [_place_row(place, imported_at) for place in places]
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.executemany(UPSERT_PLACE, rows)
        conn.commit()
    return len(rows)


def load_catalog() -> list[CatalogPlace]:
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, name, category, latitude, longitude, names, alt_names FROM places"
            )
            return [_catalog_place(*row) for row in cursor.fetchall()]


# Références Flickr dont le titre peut nommer un lieu, par lots (curseur côté serveur)
def titled_references(batch_size: int = 5000):
    with get_connection() as conn:
        with conn.cursor(name="titled_references") as cursor:
            cursor.itersize = batch_size
            cursor.execute("""
                SELECT id, source_metadata->>'title', latitude, longitude
                FROM reference_images
                WHERE source = 'flickr' AND COALESCE(source_metadata->>'title', '') <> ''
                ORDER BY id
            """)
            for row in cursor:
                yield TitledReference(*row)


def save_links(links: list[Link], replace_method: str | None = None) -> int:
    with get_connection() as conn:
        with conn.cursor() as cursor:
            if replace_method:
                cursor.execute(DELETE_AUTO_LINKS, (replace_method,))
            cursor.executemany(UPSERT_LINK, [_link_row(link) for link in links])
        conn.commit()
    return len(links)


def _place_row(place: Place, imported_at) -> dict:
    return {
        "name": place.name,
        "names": Jsonb(place.names),
        "alt_names": Jsonb(list(place.alt_names)),
        "category": place.category,
        "latitude": place.latitude,
        "longitude": place.longitude,
        "source": place.source,
        "external_id": place.external_id,
        "wikidata_id": place.wikidata_id,
        "license": place.license,
        "tags": Jsonb(place.tags),
        "imported_at": imported_at,
    }


def _catalog_place(place_id, name, category, latitude, longitude, names, alt_names):
    variants = [name, *(names or {}).values(), *(_as_list(alt_names))]
    return CatalogPlace(place_id, name, category, float(latitude), float(longitude),
                        tuple(dict.fromkeys(variants)))


def _link_row(link: Link) -> dict:
    return {
        "reference_id": link.reference_id,
        "place_id": link.place_id,
        "method": link.method,
        "confidence": link.confidence,
        "score": link.score,
        "evidence": Jsonb(link.evidence),
    }


def _as_list(value) -> list:
    if isinstance(value, str):
        value = json.loads(value)
    return list(value or [])
