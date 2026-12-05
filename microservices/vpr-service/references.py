"""Lecture des références retrouvées par FAISS (position, source, crédits) dans PostgreSQL."""
import psycopg

from database import get_connection
from decision import Candidate

QUERY = """
    SELECT id, latitude, longitude, source, external_id, storage_key, source_metadata
    FROM reference_images
    WHERE id = ANY(%s)
"""

COVERAGE_QUERY = """
    SELECT COUNT(*), COUNT(storage_key)
    FROM reference_images
    WHERE id = ANY(%s)
"""


class ReferencesUnavailable(Exception):
    """PostgreSQL ne répond pas : le service renvoie 503."""


# Associe chaque résultat FAISS (id, score) à sa référence, dans l'ordre du classement
def find_candidates(results: list[tuple[int, float]]) -> list[Candidate]:
    if not results:
        return []

    rows = _fetch_rows([reference_id for reference_id, _ in results])
    return [
        _to_candidate(rows[reference_id], score)
        for reference_id, score in results
        if reference_id in rows
    ]


# Parmi les IDs de l'index : combien existent dans PostgreSQL, et combien ont une image S3
def reference_coverage(ids: list[int]) -> tuple[int, int]:
    found, with_image = _run(COVERAGE_QUERY, ids, lambda cursor: cursor.fetchone())
    return found, with_image


def _fetch_rows(ids: list[int]) -> dict:
    return _run(QUERY, ids, lambda cursor: {row[0]: row for row in cursor.fetchall()})


def _run(query: str, ids: list[int], read):
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(query, (ids,))
                return read(cursor)
    except psycopg.Error as error:
        raise ReferencesUnavailable(str(error)) from error


def _to_candidate(row, score: float) -> Candidate:
    reference_id, latitude, longitude, source, external_id, storage_key, metadata = row
    return Candidate(
        reference_id=reference_id,
        score=score,
        latitude=latitude,
        longitude=longitude,
        source=source,
        external_id=external_id,
        storage_key=storage_key,
        metadata=metadata,
    )
