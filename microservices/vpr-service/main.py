"""Service VPR de Doroob : retrouve un lieu de Marrakech à partir d'une photo.

Lancement (environnement actif, depuis microservices/vpr-service) :
    uvicorn main:app --host 0.0.0.0 --port 8000
"""
import logging
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Annotated

import requests
from fastapi import APIRouter, FastAPI, File, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import Rules, Settings, load_settings
from database import get_connection
from decision import decide
from engine import Engine, load_engine
from references import (
    ReferencesUnavailable,
    find_candidates,
    reference_coverage,
    sample_storage_key,
    schema_status,
)
from request_log import RequestLog
from responses import debug_payload, preferred_language, to_payload
from upload import InvalidImage, UploadTooLarge, decode_image, read_upload

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
logger = logging.getLogger("vpr")

# Messages de chargement de FAISS et d'AWS : seuls leurs avertissements restent visibles
for library in ("faiss", "botocore", "urllib3"):
    logging.getLogger(library).setLevel(logging.WARNING)


@dataclass
class Services:
    """Dépendances du service, remplaçables par des doublures dans les tests."""

    engine: Engine | None
    find_candidates: Callable
    presign: Callable | None = None
    unavailable_reason: str | None = None
    checks: dict = field(default_factory=dict)  # état des contrôles de démarrage (/health)
    database_check: Callable | None = None      # remplaçable dans les tests


router = APIRouter()


@router.get("/health")
def health(request: Request):
    services: Services = request.app.state.services
    database = (services.database_check or _database_check)()
    ready = services.engine is not None and database["ok"]
    return {
        "status": "ok",
        "service": "vpr",
        "ready": ready,
        "indexedReferences": services.engine.size if services.engine else 0,
        "reason": services.unavailable_reason or (None if database["ok"] else database["detail"]),
        "checks": {**services.checks, "database": database},
    }


@router.get("/references/count")
def count_references():
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM reference_images")
            total = cursor.fetchone()[0]

    return {"total_references": total}


@router.post("/recognitions")
def recognize(request: Request, image: Annotated[UploadFile, File()]):
    settings: Settings = request.app.state.settings
    log = RequestLog(request.client.host if request.client else "inconnu",
                     details=not settings.production)
    language = preferred_language(request.headers.get("accept-language"))
    try:
        return _handle(image, request.app.state.services, settings, log, language)
    finally:
        log.timings()


def _handle(image, services: Services, settings: Settings, log: RequestLog, language: str):
    if services.engine is None:
        log.error("service non prêt : %s", services.unavailable_reason)
        return _error(503, "SERVICE_UNAVAILABLE", services.unavailable_reason)

    try:
        with log.step("prétraitement"):
            data = read_upload(image.file, settings.max_upload_bytes)
            photo = decode_image(data)
    except UploadTooLarge:
        log.warning("photo refusée : plus de %d Mo", settings.max_upload_bytes // (1024 * 1024))
        return _error(413, "IMAGE_TOO_LARGE")
    except InvalidImage:
        log.warning("photo illisible : INVALID_IMAGE")
        return {"status": "INVALID_IMAGE"}

    log.photo(len(data), photo.size)
    try:
        return _recognize(photo, services, settings, log, language)
    except ReferencesUnavailable as error:
        log.error("PostgreSQL indisponible : %s", error)
        return _error(503, "SERVICE_UNAVAILABLE", "Base de données indisponible")


# Photo -> références les plus ressemblantes -> décision -> réponse JSON
def _recognize(photo, services: Services, settings: Settings, log: RequestLog, language: str):
    results, candidates, duplicates = _search(photo, services, settings, log)
    if results and not candidates:
        log.error("aucun ID FAISS n'existe dans reference_images : index et base désynchronisés")
        return _error(503, "SERVICE_UNAVAILABLE", "Index FAISS et PostgreSQL désynchronisés")

    decision = decide(candidates, settings.rules, duplicates)
    payload = to_payload(decision, services.presign, language)
    log.sources(decision)
    log.decision(decision, settings.rules)
    log.reference_image(decision, payload, settings.image_url_ttl_s)

    if settings.debug:
        payload["debug"] = debug_payload(candidates, decision)
    return payload


# Étapes chronométrées : descripteur MegaLoc, voisins FAISS, références PostgreSQL
def _search(photo, services: Services, settings: Settings, log: RequestLog):
    engine = services.engine
    with log.step("MegaLoc"):
        vector = engine.embed(photo)
    with log.step("FAISS"):
        results = engine.nearest(vector, settings.top_k)
        ids = [reference_id for reference_id, _ in results]
        duplicates = engine.near_duplicates(ids, settings.rules.duplicate_similarity)
    with log.step("PostgreSQL"):
        candidates = services.find_candidates(results)

    log.top(results, candidates)
    return results, candidates, duplicates


def _error(status_code: int, code: str, detail: str | None = None) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"code": code, "detail": detail})


# ------------------------------------------------------------------ démarrage

# Charge MegaLoc, FAISS, le catalogue et S3 ; le service démarre même si un élément manque
def load_services(settings: Settings) -> Services:
    _log_rules(settings.rules)
    engine, reason = _load_engine(settings)
    checks = {"engine": _engine_check(engine, reason)}

    schema = _schema_check()
    checks["places"] = _places_check(schema)
    if engine:
        checks["index"] = _index_check(engine)

    presign, checks["s3"] = _load_presign(settings, engine)
    find = partial(find_candidates, with_places=checks["places"]["ok"])
    return Services(engine, find, presign, reason, checks)


def _load_engine(settings: Settings):
    started = time.perf_counter()
    try:
        engine = load_engine(settings.index_path)
    except Exception as error:
        logger.exception("Moteur VPR indisponible")
        return None, str(error)

    logger.info(
        "Index FAISS existant : %s (%s) | %d références, dimension %d"
        " | MegaLoc sur %s | prêt en %.1f s",
        settings.index_path, _file_info(settings.index_path), engine.size, engine.dimension,
        engine.device, time.perf_counter() - started,
    )
    for warning in engine.warnings:
        logger.warning("Index : %s", warning)
    return engine, None


def _engine_check(engine: Engine | None, reason: str | None) -> dict:
    if engine is None:
        return {"ok": False, "detail": reason}
    return {"ok": True, "device": engine.device, "warnings": engine.warnings}


def _schema_check() -> dict | None:
    try:
        schema = schema_status()
    except ReferencesUnavailable as error:
        logger.warning("PostgreSQL injoignable au démarrage : %s", error)
        return None

    if not schema["postgis"]:
        logger.error("PostGIS absent : lance les migrations (CREATE EXTENSION postgis)")
    return schema


def _places_check(schema: dict | None) -> dict:
    if schema is None:
        return {"ok": False, "detail": "PostgreSQL injoignable au démarrage"}
    if not schema["places"]:
        logger.warning("Catalogue des lieux absent (migrations places) : aucun lieu ne sera nommé")
        return {"ok": False, "detail": "tables places / reference_place_links absentes"}

    logger.info("Catalogue des lieux : %d lieux, %d associations", schema["placeCount"],
                schema["linkCount"])
    return {"ok": True, "places": schema["placeCount"], "links": schema["linkCount"]}


# Les IDs de l'index doivent être ceux de reference_images (build_index.py les y a copiés)
def _index_check(engine: Engine) -> dict:
    ids = engine.reference_ids()
    try:
        found, with_image = reference_coverage(ids)
    except ReferencesUnavailable as error:
        logger.warning("IDs FAISS non vérifiés, PostgreSQL injoignable : %s", error)
        return {"ok": False, "references": len(ids), "detail": str(error)}

    logger.log(
        _coverage_level(found, len(ids)),
        "IDs FAISS présents dans reference_images : %d / %d (avec image S3 : %d)",
        found, len(ids), with_image,
    )
    return {"ok": found == len(ids), "references": len(ids), "inDatabase": found,
            "withImage": with_image}


def _coverage_level(found: int, total: int) -> int:
    if found == total:
        return logging.INFO
    return logging.WARNING if found else logging.ERROR


def _load_presign(settings: Settings, engine: Engine | None):
    try:
        from storage import BUCKET, presigned_url, s3
    except Exception as error:
        logger.warning("S3 indisponible (%r) : pas d'image de référence dans les réponses", error)
        return None, {"ok": False, "detail": f"configuration S3 incomplète : {error!r}"}
    if not BUCKET:
        logger.warning("AWS_S3_BUCKET manquant dans .env : pas d'image de référence")
        return None, {"ok": False, "detail": "AWS_S3_BUCKET manquant dans .env"}

    def presign(storage_key: str):
        try:
            return presigned_url(storage_key, settings.image_url_ttl_s)
        except Exception:
            logger.warning("URL S3 impossible pour %s", storage_key)
            return None

    region = s3.meta.region_name
    check = _s3_access(presign, engine)
    log = logger.info if check["ok"] else logger.warning
    log("S3 : bucket %s, région %s, URLs signées valables %d s | %s", BUCKET, region,
        settings.image_url_ttl_s, check["detail"])
    return presign, {**check, "bucket": BUCKET, "region": region}


# Une vraie image de référence, lue par URL signée comme le fera l'app (1 octet suffit)
def _s3_access(presign, engine: Engine | None) -> dict:
    try:
        key = sample_storage_key(engine.reference_ids()) if engine else None
    except ReferencesUnavailable:
        key = None
    if not key:
        return {"ok": False, "detail": "aucune image indexée à tester"}

    url = presign(key)
    try:
        response = requests.get(url, headers={"Range": "bytes=0-0"}, timeout=5) if url else None
    except requests.RequestException as error:
        return {"ok": False, "detail": f"S3 injoignable : {error.__class__.__name__}"}
    if response is None or response.status_code not in (200, 206):
        status = response.status_code if response is not None else "URL non signée"
        return {"ok": False, "detail": f"{key} refusée ({status}) : vérifie AWS_DEFAULT_REGION"}
    return {"ok": True, "detail": f"{key} accessible"}


def _database_check() -> dict:
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
    except Exception as error:
        return {"ok": False, "detail": f"PostgreSQL injoignable : {str(error).strip()}"}
    return {"ok": True, "detail": None}


def _log_rules(rules: Rules) -> None:
    logger.info(
        "Règles provisoires, à calibrer (VPR_* dans .env) : NO_MATCH < %.2f | MEDIUM >= %.2f"
        " | HIGH >= %.2f avec %d sources indépendantes | marge %.2f | même endroit <= %.0f m"
        " | zone max %.0f m | lieu à <= %.0f m de la prise de vue | doublon >= %.2f",
        rules.no_match_score, rules.medium_score, rules.high_score, rules.min_support_high,
        rules.score_margin, rules.place_radius_m, rules.max_area_radius_m,
        rules.max_place_distance_m, rules.duplicate_similarity,
    )


def _file_info(path: Path) -> str:
    stat = path.stat()
    modified = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
    return f"{stat.st_size / 1e9:.2f} Go, modifié le {modified}"


def create_app(services: Services | None = None, settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.services = services or load_services(settings)
        yield

    app = FastAPI(title="Doroob VPR Service", lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
