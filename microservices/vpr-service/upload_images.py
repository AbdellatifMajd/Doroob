import subprocess
import time
import threading
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor, as_completed

from PIL import Image
from tqdm import tqdm

from database import get_connection
from storage import upload_image

BATCH_SIZE = 500
MAX_WORKERS = 4
MAX_RETRIES = 3
MAX_IN_A_ROW = 5
MAX_SIZE = 20 * 1024 * 1024

PENDING = """
    storage_key IS NULL
    AND image_url IS NOT NULL
    AND COALESCE(embedding_status, 'pending') <> 'unavailable'
"""

rate_lock = threading.Lock()

DELAYS = {
    "flickr": 2.0,
    "mapillary": 0.5
}

next_request = {}


# Télécharge une URL avec curl : Flickr refuse la bibliothèque requests
# Renvoie (code HTTP, contenu) ; le code vaut 0 si la connexion échoue
def curl_get(url):
    result = subprocess.run(
        ["curl", "-s", "-L", "--max-time", "40",
         "-w", "%{stderr}%{http_code}", url],
        capture_output=True,
    )

    return int(result.stderr.decode().strip() or 0), result.stdout


# Limite globalement les requêtes par source
def wait_source(source):
    with rate_lock:
        now = time.monotonic()
        allowed = max(now, next_request.get(source, now))
        next_request[source] = allowed + DELAYS.get(source, 1.0)

    time.sleep(max(0, allowed - now))


# Suspend les prochaines requêtes après une limitation
def pause_source(source, delay):
    with rate_lock:
        next_request[source] = max(
            next_request.get(source, 0),
            time.monotonic() + delay
        )


# Exécute une modification PostgreSQL
def execute(sql, params):
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql, params)
        conn.commit()


# Compte les références restantes
def count_remaining():
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(f"""
                SELECT COUNT(*)
                FROM reference_images
                WHERE {PENDING}
            """)

            return cursor.fetchone()[0]


# Récupère un lot de références
def fetch_batch(last_id):
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(f"""
                SELECT id, image_url, source
                FROM reference_images
                WHERE {PENDING}
                AND id > %s
                ORDER BY id
                LIMIT %s
            """, (last_id, BATCH_SIZE))

            return cursor.fetchall()


# Valide et convertit une image en JPEG
def to_jpeg(data):
    with Image.open(BytesIO(data)) as image:
        output = BytesIO()
        image.convert("RGB").save(
            output, format="JPEG", quality=95
        )
        return output.getvalue()


# Télécharge une image avec retry et rate limiting
def download(url, source):
    last_error = None

    for attempt in range(MAX_RETRIES):
        last_attempt = attempt == MAX_RETRIES - 1

        wait_source(source)
        status, body = curl_get(url)

        if status == 200:
            if len(body) > MAX_SIZE:
                raise ValueError("Image trop volumineuse")

            return to_jpeg(body)

        if status in (404, 410):
            raise FileNotFoundError(status)

        if 400 <= status < 500 and status != 429:
            raise RuntimeError(f"HTTP {status}")

        last_error = f"HTTP {status}" if status else "connexion échouée"

        if status == 429:
            # Le prochain wait_source() fera attendre ce thread
            pause_source(source, 10 * (2 ** attempt))

        elif not last_attempt:
            time.sleep(2 ** attempt * 2)

    raise RuntimeError(f"Trop de tentatives ({last_error})")


# Télécharge et stocke une référence dans S3
def process_image(reference):
    image_id, url, source = reference
    key = f"reference-images/{image_id}.jpg"

    try:
        start = time.perf_counter()

        image = download(url, source)

        download_time = time.perf_counter() - start

        start = time.perf_counter()

        upload_image(image, key)

        upload_time = time.perf_counter() - start

        start = time.perf_counter()

        execute("""
            UPDATE reference_images
            SET storage_key = %s,
                updated_at = NOW()
            WHERE id = %s
        """, (key, image_id))

        db_time = time.perf_counter() - start

        tqdm.write(
            f"ID {image_id} | "
            f"Source : {source} | "
            f"Download : {download_time:.2f}s | "
            f"S3 : {upload_time:.2f}s | "
            f"DB : {db_time:.2f}s"
        )

        return "stored", image_id, None

    except FileNotFoundError:
        execute("""
            UPDATE reference_images
            SET embedding_status = 'unavailable',
                updated_at = NOW()
            WHERE id = %s
        """, (image_id,))

        return "unavailable", image_id, None

    except Exception as error:
        return "failed", image_id, f"{source} : {error}"


# Affiche le bilan du traitement
def report(stored, unavailable, failed):
    print("\n===== RÉSULTATS =====")
    print(f"Stockées      : {stored}")
    print(f"Indisponibles : {unavailable}")
    print(f"Échecs        : {failed}")


# Transfère les références en parallèle par lots
def run():
    total = count_remaining()
    last_id = batch = 0
    stored = unavailable = failed = in_a_row = 0

    print(f"{total} images à transférer")
    print(f"Lots : {BATCH_SIZE} | Threads : {MAX_WORKERS}")

    try:
        with ThreadPoolExecutor(
            max_workers=MAX_WORKERS
        ) as executor:

            while images := fetch_batch(last_id):
                batch += 1
                last_id = images[-1][0]
                stored_before = stored
                stop = False

                print(f"\n===== LOT {batch} =====")

                with tqdm(
                    total=len(images),
                    desc="Images",
                    unit="img",
                    dynamic_ncols=True
                ) as bar:

                    for start in range(0, len(images), MAX_WORKERS):
                        group = images[start:start + MAX_WORKERS]

                        futures = [
                            executor.submit(process_image, reference)
                            for reference in group
                        ]

                        for future in as_completed(futures):
                            status, image_id, error = future.result()

                            if status == "stored":
                                stored += 1
                                in_a_row = 0

                            elif status == "unavailable":
                                unavailable += 1
                                in_a_row = 0

                            else:
                                failed += 1
                                in_a_row += 1

                                tqdm.write(f"ID {image_id} : {error}")

                            bar.update(1)

                            bar.set_postfix(
                                ok=stored,
                                indispo=unavailable,
                                echecs=failed
                            )

                            if in_a_row >= MAX_IN_A_ROW:
                                stop = True

                        if stop:
                            tqdm.write(
                                "Trop d'échecs consécutifs. "
                                "Arrêt du worker."
                            )
                            return

                done = stored + unavailable + failed

                print(
                    f"Lot {batch} : "
                    f"{stored - stored_before}/{len(images)} "
                    f"stockées | Total {done}/{total}"
                )

    except KeyboardInterrupt:
        print("\nTraitement interrompu.")

    finally:
        report(stored, unavailable, failed)


if __name__ == "__main__":
    run()