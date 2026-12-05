"""Complète les références Mapillary existantes avec leur provenance : séquence et auteur.

Sans séquence, plusieurs images d'une même prise de vue ne peuvent pas être distinguées de
confirmations indépendantes (decision.py les compte alors pour une seule).

Utilisation (environnement actif, MAPILLARY_TOKEN dans .env) :
    python backfill_mapillary.py [--grid 10]

Mêmes zones que collect.py, une requête par zone (les zones saturées sont découpées) : pas un
appel par image. Ne modifie ni les coordonnées ni les images, seulement source_metadata.
"""
import argparse
import time

from psycopg.types.json import Jsonb

from collect import API_MAX, DELAY, GRID_SIZE, MARRAKECH, MAX_DEPTH, split_zone
from database import get_connection
from mapillary import get_mapillary_provenance

UPDATE = """
    UPDATE reference_images
    SET source_metadata = COALESCE(source_metadata, '{}'::jsonb) || %(metadata)s,
        updated_at = NOW()
    WHERE source = 'mapillary' AND external_id = %(external_id)s
"""


def save(provenance: list[tuple[str, dict]]) -> int:
    rows = [{"external_id": str(external_id), "metadata": Jsonb(metadata)}
            for external_id, metadata in provenance if metadata]
    with get_connection() as conn:
        with conn.cursor() as cursor:
            updated = 0
            for row in rows:
                cursor.execute(UPDATE, row)
                updated += cursor.rowcount
        conn.commit()
    return updated


def backfill_zone(zone, depth=0) -> tuple[int, int]:
    try:
        provenance = get_mapillary_provenance(zone, API_MAX)
    except Exception as error:
        print(f"[ERREUR] Zone {zone} : {error}")
        return 0, 0

    retrieved, updated = len(provenance), save(provenance)
    time.sleep(DELAY)

    if retrieved < API_MAX or depth >= MAX_DEPTH:
        return retrieved, updated

    for sub_zone in split_zone(zone, 2):
        sub_retrieved, sub_updated = backfill_zone(sub_zone, depth + 1)
        retrieved += sub_retrieved
        updated += sub_updated
    return retrieved, updated


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--grid", type=int, default=GRID_SIZE)
    args = parser.parse_args()

    total_retrieved = total_updated = 0
    zones = list(split_zone(MARRAKECH, args.grid))
    for number, zone in enumerate(zones, 1):
        retrieved, updated = backfill_zone(zone)
        total_retrieved += retrieved
        total_updated += updated
        print(f"[OK] Zone {number}/{len(zones)} | reçues : {retrieved} | complétées : {updated}",
              flush=True)

    print(f"\nImages reçues : {total_retrieved} | références complétées : {total_updated}")


if __name__ == "__main__":
    main()
