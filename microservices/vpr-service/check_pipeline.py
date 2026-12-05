"""Vérifie la vraie chaîne de reconnaissance avant un test depuis le téléphone.

Mêmes fonctions que le service, aucune doublure, aucune écriture (ni base, ni index, ni S3) :
  1. configuration (.env) valide
  2. PostgreSQL, PostGIS et catalogue des lieux
  3. index FAISS existant + MegaLoc (device, OpenMP, version et empreinte du modèle, dimension)
  4. IDs de l'index présents dans reference_images
  5. cohérence fichiers d'embeddings / index
  6. images de référence lues par URL S3 signée, comme dans l'app
  7. ces images, passées dans la chaîne du service, retrouvent leur vecteur de l'index
  8. adresse du service à mettre dans mobile/.env.local

À lancer avant le service, pas en même temps : il charge lui aussi l'index en mémoire.
    python check_pipeline.py [--samples 3]
"""
import argparse
import random
import re
import socket
import sys
import time

import numpy as np
import requests

from config import ConfigError, load_settings
from decision import decide
from engine import load_engine
from references import ReferencesUnavailable, find_candidates, reference_coverage, schema_status
from request_log import TOP_LOGGED, describe_result, explain
from upload import decode_image

PORT = 8000
SAMPLE_POOL = 50
# Une référence repassée dans la chaîne doit retrouver (presque) son propre vecteur :
# au-dessous, le service ne calcule pas les vecteurs comme generate_embeddings.py
SAME_IMAGE_MIN_SIMILARITY = 0.95


class CheckFailed(Exception):
    pass


def main() -> int:
    args = parse_args()
    try:
        settings = check_config()
        schema = check_database()
        engine = check_engine(settings)
        references = check_ids(engine, args.samples, schema["places"])
        check_consistency(engine, settings)
        for reference in references:
            data = check_s3(reference)
            check_self_recognition(engine, data, reference, settings, schema["places"])
    except CheckFailed as error:
        print(f"\n❌ {error}")
        return 1

    print_phone_setup()
    return 0


def check_config():
    title("1. Configuration (.env)")
    try:
        settings = load_settings()
    except ConfigError as error:
        raise CheckFailed(str(error)) from error

    ok(f"device demandé : {settings.device} | environnement : {settings.environment}"
       f" | index : {settings.index_path}")
    return settings


def check_database() -> dict:
    title("2. PostgreSQL, PostGIS et catalogue des lieux")
    try:
        schema = schema_status()
    except ReferencesUnavailable as error:
        raise CheckFailed(f"PostgreSQL injoignable : {error} (vérifie DB_* dans .env)") from error

    if not schema["postgis"]:
        raise CheckFailed("PostGIS absent : applique les migrations (CREATE EXTENSION postgis)")
    ok(f"PostGIS {schema['postgis']}")
    if schema["places"]:
        ok(f"catalogue : {schema['placeCount']} lieux, {schema['linkCount']} associations")
    else:
        warn("tables places absentes : aucun lieu ne sera nommé (migrations, import_places.py)")
    return schema


def check_engine(settings):
    title("3. Index FAISS existant + MegaLoc")
    try:
        engine = load_engine(settings.index_path)
    except Exception as error:
        raise CheckFailed(f"Moteur indisponible : {error}") from error

    ok(f"{settings.index_path} : {engine.size} vecteurs de dimension {engine.dimension}")
    ok(f"MegaLoc sur {engine.device}, une seule bibliothèque OpenMP, même dimension que l'index")
    for warning in engine.warnings:
        warn(warning)
    return engine


# Fichiers .npz, index et base doivent décrire les mêmes références
def check_consistency(engine, settings) -> None:
    title("5. Cohérence fichiers d'embeddings / index")
    indexed = set(engine.reference_ids())
    stored = _ids_in_files(settings.embeddings_dir)
    report = ok if stored == indexed else warn
    report(f"{len(stored)} embeddings dans {settings.embeddings_dir.name}/,"
           f" {len(indexed)} dans l'index")
    if stored - indexed:
        warn(f"{len(stored - indexed)} embeddings pas encore indexés : relance build_index.py")
    if indexed - stored:
        warn(f"{len(indexed - stored)} vecteurs de l'index sans fichier d'embeddings")


def check_ids(engine, samples: int, with_places: bool):
    title("4. IDs FAISS dans reference_images")
    ids = engine.reference_ids()
    try:
        found, with_image = reference_coverage(ids)
        references = pick_references(ids, samples, with_places)
    except ReferencesUnavailable as error:
        raise CheckFailed(f"PostgreSQL injoignable : {error}") from error

    if found == 0:
        raise CheckFailed("Aucun ID de l'index n'existe dans reference_images : autre base ?")
    report = ok if found == len(ids) else warn
    report(f"{found} / {len(ids)} IDs retrouvés, dont {with_image} avec une image S3")
    return references


# Références indexées au hasard, avec leur image dans S3
def pick_references(ids: list[int], samples: int, with_places: bool):
    pool = random.sample(ids, min(SAMPLE_POOL, len(ids)))
    found = find_candidates([(reference_id, 1.0) for reference_id in pool], with_places)
    stored = [candidate for candidate in found if candidate.storage_key]
    if not stored:
        raise CheckFailed("Aucune référence de l'échantillon n'a d'image S3 (storage_key vide)")
    return stored[:samples]


def check_s3(reference) -> bytes:
    title(f"6. Image de référence {reference.reference_id} par URL S3 signée (comme dans l'app)")
    try:
        from storage import presigned_url, s3
        url = presigned_url(reference.storage_key, 300)
    except Exception as error:
        message = f"Configuration S3 incomplète : {error!r} (vérifie AWS_* dans .env)"
        raise CheckFailed(message) from error

    response = requests.get(url, timeout=30)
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


def check_self_recognition(engine, data: bytes, reference, settings, with_places: bool) -> None:
    title("7. Auto-reconnaissance : cette image passe dans la chaîne du service")
    started = time.perf_counter()
    vector = engine.embed(decode_image(data))
    embedded = time.perf_counter()
    results = engine.nearest(vector, settings.top_k)
    print(f"   MegaLoc {_ms(started, embedded)} ms | FAISS {_ms(embedded, time.perf_counter())} ms")

    candidates = find_candidates(results, with_places)
    ids = [reference_id for reference_id, _ in results]
    duplicates = engine.near_duplicates(ids, settings.rules.duplicate_similarity)
    decision = decide(candidates, settings.rules, duplicates)
    print_results(results, candidates)
    print(f"   décision : {explain(decision, settings.rules)}")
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
    title("8. Test depuis le téléphone (même Wi-Fi que l'ordinateur)")
    ip = lan_ip() or "<IP de l'ordinateur>"
    print(f"   Service   : uvicorn main:app --host 0.0.0.0 --port {PORT}")
    print(f"   Téléphone : ouvre http://{ip}:{PORT}/health dans le navigateur (\"ready\": true)")
    print("   mobile/.env.local :")
    print(f"     EXPO_PUBLIC_VPR_API_URL=http://{ip}:{PORT}/recognitions")
    print("     EXPO_PUBLIC_VPR_MOCK=false")
    print("   puis, dans mobile : npx expo start --clear")
    print("   (VPN actif ou mauvaise IP ? sur Mac, l'adresse Wi-Fi : ipconfig getifaddr en0)")


# Adresse de l'ordinateur sur le réseau local (aucun paquet envoyé : simple choix de route UDP)
def lan_ip() -> str | None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
        except OSError:
            return None


def _ids_in_files(folder) -> set[int]:
    ids: set[int] = set()
    for path in folder.glob("*.npz"):
        with np.load(path) as data:
            ids.update(data["ids"].tolist())
    return ids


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


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--samples", type=int, default=3,
                        help="références testées de bout en bout (défaut : 3)")
    return parser.parse_args()


if __name__ == "__main__":
    sys.exit(main())
