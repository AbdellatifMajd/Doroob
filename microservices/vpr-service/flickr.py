
import duckdb
from random import Random

DATASET = "hf://datasets/do-me/Flickr-Geo/*.parquet"
LICENSES = (4, 5, 9, 11, 12)
VARIANTS = ["z", "c", "l", "h", "k", "3k", "4k", "5k", "6k"]


def get_flickr_images(zone, max_files=None):
    west, south, east, north = zone

    conn = duckdb.connect()
    conn.execute("LOAD httpfs")

    conditions = [
        f"""
        WHEN NULLIF(TRIM(url_{v}), '') IS NOT NULL
             AND width_{v} >= 640
             AND height_{v} >= 640
        THEN url_{v}
        """
        for v in VARIANTS
    ]

    conditions.append("""
        WHEN NULLIF(TRIM(url_o), '') IS NOT NULL
             AND o_width >= 640
             AND o_height >= 640
        THEN url_o
    """)

    image_case = "CASE " + " ".join(conditions) + " END"

    query = f"""
        SELECT *
        FROM (
            SELECT
                id,
                owner,
                TRY_CAST(latitude AS DOUBLE) AS latitude,
                TRY_CAST(longitude AS DOUBLE) AS longitude,
                accuracy,
                license,
                title,
                datetaken,
                {image_case} AS image_url
            FROM read_parquet(?)
            WHERE TRY_CAST(latitude AS DOUBLE) BETWEEN ? AND ?
              AND TRY_CAST(longitude AS DOUBLE) BETWEEN ? AND ?
              AND TRY_CAST(accuracy AS INTEGER) = 16
              AND media = 'photo'
              AND license IN {LICENSES}
              AND NULLIF(TRIM(id), '') IS NOT NULL
        )
        WHERE image_url IS NOT NULL
    """

    errors = 0

    try:
        files = sorted({
            row[0] for row in conn.execute(
                "SELECT file FROM glob(?)", [DATASET]
            ).fetchall()
        })

        print(f"Fichiers disponibles : {len(files)}", flush=True)

        if max_files is not None:
            files = Random(42).sample(
                files, min(max_files, len(files))
            )

        print(f"Fichiers à analyser : {len(files)}", flush=True)

        for number, file in enumerate(files, 1):
            try:
                rows = conn.execute(
                    query, [file, south, north, west, east]
                ).fetchall()

            except Exception as error:
                errors += 1
                print(f"[ERREUR] {number}/{len(files)} : {error}",
                      flush=True)
                continue

            images = [
                {
                    "external_id": row[0],
                    "latitude": row[2],
                    "longitude": row[3],
                    "image_url": row[8],
                    "captured_at": None,
                    "compass_angle": None,
                    "source_metadata": {
                        "owner": row[1],
                        "accuracy": row[4],
                        "license": row[5],
                        "title": row[6],
                        "datetaken_raw": row[7],
                        "source_url": (
                            f"https://www.flickr.com/photos/"
                            f"{row[1]}/{row[0]}"
                        ),
                    },
                }
                for row in rows
            ]

            yield number, len(files), images

    finally:
        print(f"Fichiers en erreur : {errors}", flush=True)
        conn.close()
