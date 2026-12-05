"""Audit en lecture seule des références et des métadonnées réellement disponibles dans PostgreSQL.

Utilisation (environnement actif, depuis microservices/vpr-service) :
    python audit_references.py

À lancer avant tout nouvel appel d'API : il montre ce qui permet déjà de juger l'indépendance
des sources (auteur, séquence), la fiabilité des géotags (arrondis, géotags partagés) et, une fois
le catalogue importé, l'écart réel entre le géotag d'une photo et le lieu qu'elle montre.
"""
from collections import Counter

from database import get_connection
from place_catalog.names import distinctive_words

METADATA_KEYS = ("owner", "title", "license", "accuracy", "sequence", "creator_id",
                 "position_source", "tags")


def main() -> None:
    with get_connection() as conn:
        with conn.cursor() as cursor:
            totals(cursor)
            metadata_coverage(cursor)
            flickr_authors(cursor)
            geotag_quality(cursor)
            title_words(cursor)
            if catalog_exists(cursor):
                catalog(cursor)
            else:
                print("\nCatalogue des lieux : tables absentes (migrations à appliquer)")


def totals(cursor) -> None:
    section("Références")
    cursor.execute("""
        SELECT source, COUNT(*), COUNT(storage_key), COUNT(*) FILTER (WHERE storage_key IS NULL)
        FROM reference_images GROUP BY source ORDER BY source
    """)
    for source, total, stored, missing in cursor.fetchall():
        print(f"   {source:<10} {total:>8} références | image S3 : {stored}"
              f" | sans image : {missing}")

    cursor.execute("SELECT embedding_status, COUNT(*) FROM reference_images"
                   " GROUP BY 1 ORDER BY 2 DESC")
    statuses = ", ".join(f"{status or 'NULL'} {count}" for status, count in cursor.fetchall())
    print(f"   statuts d'embedding : {statuses}")


def metadata_coverage(cursor) -> None:
    section("Métadonnées présentes (source_metadata et colonnes)")
    counts = ", ".join(f"COUNT(*) FILTER (WHERE source_metadata ? '{key}')"
                       for key in METADATA_KEYS)
    cursor.execute(f"""
        SELECT source, COUNT(*), {counts},
               COUNT(captured_at), COUNT(compass_angle)
        FROM reference_images GROUP BY source ORDER BY source
    """)
    for source, total, *present in cursor.fetchall():
        names = [*METADATA_KEYS, "captured_at", "compass_angle"]
        pairs = zip(names, present, strict=True)
        found = ", ".join(f"{name} {_share(count, total)}" for name, count in pairs if count)
        print(f"   {source:<10} {found or 'aucune'}")
    print("   (Mapillary sans sequence ni creator_id : lancer backfill_mapillary.py)")


def flickr_authors(cursor) -> None:
    section("Auteurs Flickr")
    cursor.execute("""
        SELECT source_metadata->>'owner', COUNT(*) FROM reference_images
        WHERE source = 'flickr' GROUP BY 1 ORDER BY 2 DESC
    """)
    rows = cursor.fetchall()
    total = sum(count for _, count in rows)
    print(f"   {len(rows)} auteurs pour {total} photos")
    for owner, count in rows[:10]:
        print(f"   {count:>6} photos  {owner}")

    cursor.execute("""
        SELECT source_metadata->>'accuracy', COUNT(*) FROM reference_images
        WHERE source = 'flickr' GROUP BY 1 ORDER BY 1
    """)
    accuracies = ", ".join(f"{value}: {count}" for value, count in cursor.fetchall())
    print(f"   précision Flickr (accuracy) : {accuracies}")


def geotag_quality(cursor) -> None:
    section("Qualité des géotags")
    cursor.execute("""
        SELECT COUNT(*), SUM(n) FROM (
            SELECT COUNT(*) AS n FROM reference_images
            WHERE source = 'flickr'
            GROUP BY source_metadata->>'owner', latitude, longitude HAVING COUNT(*) >= 2
        ) shared
    """)
    groups, photos = cursor.fetchone()
    print(f"   géotags partagés (même auteur, mêmes coordonnées) : {groups or 0} points,"
          f" {photos or 0} photos")

    cursor.execute("""
        SELECT COUNT(*) FROM (
            SELECT 1 FROM reference_images WHERE source = 'flickr'
            GROUP BY latitude, longitude HAVING COUNT(DISTINCT source_metadata->>'owner') >= 2
        ) common
    """)
    print(f"   coordonnées identiques chez plusieurs auteurs : {cursor.fetchone()[0]} points")

    cursor.execute("""
        SELECT source, COUNT(*) FROM reference_images
        WHERE round(latitude::numeric, 3) = latitude::numeric
           OR round(longitude::numeric, 3) = longitude::numeric
        GROUP BY source
    """)
    for source, count in cursor.fetchall():
        print(f"   {source} : {count} coordonnées arrondies (3 décimales ou moins)")


def title_words(cursor) -> None:
    section("Mots distinctifs les plus fréquents dans les titres Flickr")
    cursor.execute("""
        SELECT source_metadata->>'title' FROM reference_images
        WHERE source = 'flickr' AND COALESCE(source_metadata->>'title', '') <> ''
    """)
    counter = Counter()
    for (title,) in cursor:
        counter.update(set(distinctive_words(title)))
    print("   " + ", ".join(f"{word} ({count})" for word, count in counter.most_common(30)))


def catalog_exists(cursor) -> bool:
    cursor.execute("SELECT to_regclass('public.places') IS NOT NULL"
                   " AND to_regclass('public.reference_place_links') IS NOT NULL")
    return cursor.fetchone()[0]


# Écart géotag -> lieu nommé dans le titre : la base de calibrage de max_place_distance_m
def catalog(cursor) -> None:
    section("Catalogue des lieux")
    cursor.execute("SELECT category, COUNT(*) FROM places GROUP BY 1 ORDER BY 2 DESC")
    print("   " + ", ".join(f"{category} {count}" for category, count in cursor.fetchall()))

    cursor.execute("""
        SELECT l.method, l.confidence, l.status, COUNT(*),
               percentile_cont(0.5) WITHIN GROUP (ORDER BY ST_Distance(r.location, p.location)),
               percentile_cont(0.9) WITHIN GROUP (ORDER BY ST_Distance(r.location, p.location))
        FROM reference_place_links l
        JOIN reference_images r ON r.id = l.reference_image_id
        JOIN places p ON p.id = l.place_id
        GROUP BY 1, 2, 3 ORDER BY 1, 2, 3
    """)
    for method, confidence, status, count, median, p90 in cursor.fetchall():
        print(f"   {method} {confidence} {status} : {count} liens | distance géotag -> lieu :"
              f" médiane {median:.0f} m, 90 % sous {p90:.0f} m")


def section(title: str) -> None:
    print(f"\n{title}")


def _share(count: int, total: int) -> str:
    return f"{count / total:.0%}" if total else "0%"


if __name__ == "__main__":
    main()
