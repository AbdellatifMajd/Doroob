import time
import json
import argparse

from database import get_connection
from mapillary import get_mapillary_images
from flickr import get_flickr_images

MARRAKECH = [-8.03, 31.60, -7.95, 31.67]

GRID_SIZE = 10
API_MAX = 2000      # plafond imposé par l'API Mapillary pour une requête
MAX_DEPTH = 5       # nombre maximal de subdivisions d'une zone saturée
DELAY = 0.5         # pause entre deux requêtes (secondes)


def split_zone(bbox, n):
    west, south, east, north = bbox
    dx = (east - west) / n
    dy = (north - south) / n

    for x in range(n):
        for y in range(n):
            yield [
                west + x * dx,
                south + y * dy,
                west + (x + 1) * dx,
                south + (y + 1) * dy,
            ]


def count_references(source):
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM reference_images
                WHERE source = %s
                """,
                (source,),
            )

            return cursor.fetchone()[0]


def save_images(images, source):
    inserted = 0

    with get_connection() as conn:
        with conn.cursor() as cursor:

            for image in images:
                external_id = (
                    image.get("external_id")
                    or image.get("mapillary_id")
                )

                if not external_id or not image.get("image_url"):
                    continue

                metadata = image.get("source_metadata")

                cursor.execute(
                    """
                    INSERT INTO reference_images (
                        source,
                        external_id,
                        latitude,
                        longitude,
                        image_url,
                        captured_at,
                        compass_angle,
                        source_metadata,
                        created_at,
                        updated_at
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s::jsonb,
                        NOW(), NOW()
                    )
                    ON CONFLICT (source, external_id)
                    DO NOTHING
                    """,
                    (
                        source,
                        str(external_id),
                        image["latitude"],
                        image["longitude"],
                        image["image_url"],
                        image.get("captured_at"),
                        image.get("compass_angle"),
                        json.dumps(metadata) if metadata else None,
                    ),
                )

                inserted += cursor.rowcount

            conn.commit()

    return inserted


# Récupère toutes les images d'une zone.
# Si l'API renvoie son maximum, la zone contient sûrement davantage
# d'images : on la découpe en 4 et on recommence sur chaque morceau.
def collect_zone(zone, depth=0):
    try:
        images = get_mapillary_images(zone, API_MAX)
    except Exception as error:
        print(f"[ERREUR] Zone {zone} : {error}")
        return 0, 0

    retrieved = len(images)
    inserted = save_images(images, "mapillary")

    time.sleep(DELAY)

    if retrieved < API_MAX:
        return retrieved, inserted

    if depth >= MAX_DEPTH:
        print(f"[ATTENTION] Zone saturée au niveau max : {zone}")
        return retrieved, inserted

    for sub_zone in split_zone(zone, 2):
        sub_retrieved, sub_inserted = collect_zone(sub_zone, depth + 1)
        retrieved += sub_retrieved
        inserted += sub_inserted

    return retrieved, inserted


def collect_mapillary(grid_size=GRID_SIZE):
    existing = count_references("mapillary")
    retrieved = 0
    inserted = 0

    print("\n===== COLLECTE MAPILLARY =====")
    print(f"Références existantes : {existing}")

    for number, zone in enumerate(split_zone(MARRAKECH, grid_size), 1):
        zone_retrieved, zone_inserted = collect_zone(zone)

        retrieved += zone_retrieved
        inserted += zone_inserted

        print(
            f"[OK] Zone {number}/{grid_size ** 2} | "
            f"Récupérées : {zone_retrieved} | "
            f"Nouvelles : +{zone_inserted} | "
            f"Total BD : {existing + inserted}",
            flush=True,
        )

    print("\n===== RÉSULTATS MAPILLARY =====")
    print(f"Références récupérées : {retrieved}")
    print(f"Nouvelles références : {inserted}")
    print(f"Total BD : {existing + inserted}")


def collect_flickr(max_files=None):
    source = "flickr"
    existing = count_references(source)
    inserted = 0
    retrieved = 0

    print("\n===== COLLECTE FLICKR-GEO =====")
    print(f"Références existantes : {existing}")

    for number, total, images in get_flickr_images(
        MARRAKECH, max_files
    ):
        retrieved += len(images)

        new = save_images(images, source)
        inserted += new

        print(
            f"[OK] [{number}/{total}] | "
            f"Récupérées : {len(images)} | "
            f"Nouvelles : +{new} | "
            f"Total BD : {existing + inserted}",
            flush=True,
        )

    print("\n===== RÉSULTATS FLICKR =====")
    print(f"Références récupérées : {retrieved}")
    print(f"Nouvelles références : {inserted}")
    print(f"Total BD : {existing + inserted}")


def show_statistics():
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT source, COUNT(*)
                FROM reference_images
                GROUP BY source
                ORDER BY source
            """)

            print("\n===== STATISTIQUES POSTGRESQL =====")

            for source, count in cursor.fetchall():
                print(f"{source} : {count} références")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--source",
        choices=["mapillary", "flickr", "all"],
        default="mapillary",
    )

    parser.add_argument(
        "--grid",
        type=int,
        default=GRID_SIZE,
    )

    parser.add_argument(
        "--max-files",
        type=int,
        default=None,
    )

    args = parser.parse_args()

    if args.source in ("mapillary", "all"):
        collect_mapillary(args.grid)

    if args.source in ("flickr", "all"):
        collect_flickr(args.max_files)

    show_statistics()