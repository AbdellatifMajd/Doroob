"""Vérifie la vraie chaîne de reconnaissance avant le premier test depuis le téléphone.

Mêmes fonctions que le service, aucune doublure, aucune écriture (ni base, ni index, ni S3) :
  1. PostgreSQL répond et contient les références
  2. l'index FAISS existant se charge avec MegaLoc (IDs, similarité cosinus, dimension)
  3. les IDs de l'index existent dans reference_images
  4. une image de référence se télécharge par son URL S3 signée, comme dans l'app
  5. cette image, passée dans la chaîne du service, retrouve son vecteur de l'index
  6. adresse du service à mettre dans mobile/.env.local

À lancer avant le service, pas en même temps : il charge lui aussi l'index en mémoire.
    python check_pipeline.py
"""
import random
import re
import socket
import sys
import time

import requests

from config import load_settings
from database import get_connection
from decision import decide
from engine import load_engine
from references import ReferencesUnavailable, find_candidates, reference_coverage
from request_log import TOP_LOGGED, describe_result, explain
from upload import decode_image

PORT = 8000
SAMPLE_SIZE = 20
# Une référence repassée dans la chaîne doit retrouver (presque) son propre vecteur :
# au-dessous, le service ne calcule pas les vecteurs comme generate_embeddings.py
SAME_IMAGE_MIN_SIMILARITY = 0.95


class CheckFailed(Exception):
    pass


def main() -> int:
    settings = load_settings()
    try:
        check_database()
        engine = check_engine(settings)
        reference = check_ids(engine)
        data = check_s3(reference)
        check_self_recognition(engine, data, reference, settings)
    except CheckFailed as error:
        print(f"\n❌ {error}")
        return 1

    print_phone_setup()
    return 0


def check_database() -> None:
    title("1. PostgreSQL")
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT COUNT(*), COUNT(storage_key) FROM reference_images")
                total, stored = cursor.fetchone()
    except Exception as error:
        raise CheckFailed(f"PostgreSQL injoignable : {error} (vérifie DB_* dans .env)") from error

    ok(f"{total} références, dont {stored} avec une image dans S3")


def check_engine(settings):
    title("2. Index FAISS existant + MegaLoc")
    try:
        engine = load_engine(settings.index_path)
    except Exception as error:
        raise CheckFailed(f"Moteur indisponible : {error}") from error

    ok(f"{settings.index_path} : {engine.size} vecteurs de dimension {engine.dimension}")
    ok(f"MegaLoc sur {engine.device}, même dimension que l'index")
    return engine


def check_ids(engine):
    title("3. IDs FAISS dans reference_images")
    ids = engine.reference_ids()
    try:
        found, with_image = reference_coverage(ids)
        reference = pick_reference(ids)
    except ReferencesUnavailable as error:
        raise CheckFailed(f"PostgreSQL injoignable : {error}") from error

    if found == 0:
        raise CheckFailed("Aucun ID de l'index n'existe dans reference_images : autre base ?")
    report = ok if found == len(ids) else warn
    report(f"{found} / {len(ids)} IDs retrouvés, dont {with_image} avec une image S3")
    return reference


# Une référence indexée au hasard, avec son image dans S3
def pick_reference(ids: list[int]):
    sample = random.sample(ids, min(SAMPLE_SIZE, len(ids)))
    for candidate in find_candidates([(reference_id, 1.0) for reference_id in sample]):
        if candidate.storage_key:
            return candidate
    raise CheckFailed("Aucune référence de l'échantillon n'a d'image S3 (storage_key vide)")


def check_s3(reference) -> bytes:
    title("4. Image de référence par URL S3 signée (comme dans l'app)")
    try:
        from storage import presigned_url, s3
    except Exception as error:
        message = f"Configuration S3 incomplète : {error!r} (vérifie AWS_* dans .env)"
        raise CheckFailed(message) from error

    response = requests.get(presigned_url(reference.storage_key, 300), timeout=30)
    if response.status_code != 200:
        raise CheckFailed(s3_error(response, s3.meta.region_name))

    size_kb = len(response.content) // 1024
    ok(f"{reference.storage_key} : {size_kb} Ko reçus (région {s3.meta.region_name})")
    return response.content


def s3_error(response, region: str) -> str:
    code = _xml_tag(response.text, "Code") or f"HTTP {response.status_code}"
    message = _xml_tag(response.text, "Message") or ""
    hint = " Mets la région du bucket dans AWS_DEFAULT_REGION." if "region" in message else ""
    return f"S3 refuse l'URL signée : {code} {message} (région utilisée : {region}).{hint}"


def check_self_recognition(engine, data: bytes, reference, settings) -> None:
    title("5. Auto-reconnaissance : l'image de référence passe dans la chaîne du service")
    started = time.perf_counter()
    vector = engine.embed(decode_image(data))
    embedded = time.perf_counter()
    results = engine.nearest(vector, settings.top_k)
    print(f"   MegaLoc {_ms(started, embedded)} ms | FAISS {_ms(embedded, time.perf_counter())} ms")

    candidates = find_candidates(results)
    decision = decide(candidates, settings.rules)
    print_results(results, candidates)
    print(f"   décision : {explain(decision, candidates, settings.rules)}")

    rank = _rank_of(reference.reference_id, results)
    check_same_vector(engine, vector, reference.reference_id, rank)


# Le vecteur calculé par le service doit être celui que generate_embeddings.py a indexé
def check_same_vector(engine, vector, reference_id: int, rank: int | None) -> None:
    similarity = float(engine.stored_vector(reference_id) @ vector[0])
    if similarity < SAME_IMAGE_MIN_SIMILARITY:
        raise CheckFailed(
            f"Réf. {reference_id} : similarité {similarity:.4f} avec son vecteur de l'index."
            " Soit cet ID désigne une autre image qu'à la construction de l'index"
            " (base recollectée ?), soit le modèle ou le prétraitement ont changé"
        )

    ok(f"réf. {reference_id} : similarité {similarity:.4f} avec son vecteur de l'index")
    print("   (1.0000 = identique ; au-delà de 1024 px, la réduction faite par le service")
    print("    crée un léger écart, sans conséquence)")
    if rank == 1:
        ok("elle arrive en tête des résultats")
    else:
        warn(f"elle arrive au rang {rank or 'hors top'} : une image quasi identique passe devant")


def print_results(results, candidates) -> None:
    found = {candidate.reference_id: candidate for candidate in candidates}
    best = candidates[0] if candidates else None
    for rank, (reference_id, score) in enumerate(results[:TOP_LOGGED], start=1):
        candidate = found.get(reference_id)
        print(f"   {describe_result(rank, reference_id, score, candidate, best)}")


def print_phone_setup() -> None:
    title("6. Test depuis le téléphone (même Wi-Fi que le Mac)")
    ip = lan_ip() or "<IP du Mac>"
    print(f"   Service   : uvicorn main:app --host 0.0.0.0 --port {PORT}")
    print(f"   Téléphone : ouvre http://{ip}:{PORT}/health dans le navigateur (\"ready\": true)")
    print("   mobile/.env.local :")
    print(f"     EXPO_PUBLIC_VPR_API_URL=http://{ip}:{PORT}/recognitions")
    print("     EXPO_PUBLIC_VPR_MOCK=false")
    print("   puis, dans mobile : npx expo start --clear")
    print("   (VPN actif ou mauvaise IP ? l'adresse Wi-Fi du Mac : ipconfig getifaddr en0)")


# Adresse du Mac sur le réseau local (aucun paquet envoyé : simple choix de route UDP)
def lan_ip() -> str | None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
        except OSError:
            return None


def _rank_of(reference_id: int, results: list[tuple[int, float]]) -> int | None:
    scores = dict(results)
    if reference_id not in scores:
        return None
    return 1 + sum(score > scores[reference_id] for _, score in results)  # ex aequo = même rang


def _xml_tag(text: str, tag: str) -> str | None:
    match = re.search(f"<{tag}>(.*?)</{tag}>", text)
    return match.group(1) if match else None


def _ms(start: float, end: float) -> int:
    return round((end - start) * 1000)


def title(text: str) -> None:
    print(f"\n{text}")


def ok(text: str) -> None:
    print(f"   ✅ {text}")


def warn(text: str) -> None:
    print(f"   ⚠️  {text}")


if __name__ == "__main__":
    sys.exit(main())
