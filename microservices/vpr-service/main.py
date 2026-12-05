"""Service VPR de Doroob : retrouve un lieu de Marrakech à partir d'une photo.

Lancement (venv actif, depuis microservices/vpr-service) :
    uvicorn main:app --host 0.0.0.0 --port 8000
"""
import logging
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, FastAPI, File, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import Rules, Settings, load_settings
from database import get_connection
from decision import decide
from engine import Engine, load_engine
from references import ReferencesUnavailable, find_candidates, reference_coverage
from request_log import RequestLog
from responses import debug_payload, to_payload
from upload import InvalidImage, UploadTooLarge, decode_image, read_upload

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
logger = logging.getLogger("vpr")

# Messages de chargement de FAISS et d'AWS : seuls leurs avertissements restent visibles
for library in ("faiss", "botocore"):
    logging.getLogger(library).setLevel(logging.WARNING)


@dataclass
class Services:
    """Dépendances du service, remplaçables par des doublures dans les tests."""

    engine: Engine | None
    find_candidates: Callable
    presign: Callable | None = None
    unavailable_reason: str | None = None


router = APIRouter()


@router.get("/health")
def health(request: Request):
    services: Services = request.app.state.services
    return {
        "status": "ok",
        "service": "vpr",
        "ready": services.engine is not None,
        "indexedReferences": services.engine.size if services.engine else 0,
        "reason": services.unavailable_reason,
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
    log = RequestLog(request.client.host if request.client else "inconnu")
    try:
        return _handle(image, request.app.state.services, request.app.state.settings, log)
    finally:
        log.timings()


def _handle(image: UploadFile, services: Services, settings: Settings, log: RequestLog):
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
        return _recognize(photo, services, settings, log)
    except ReferencesUnavailable as error:
        log.error("PostgreSQL indisponible : %s", error)
        return _error(503, "SERVICE_UNAVAILABLE", "Base de données indisponible")


# Photo -> références les plus ressemblantes -> décision -> réponse JSON
def _recognize(photo, services: Services, settings: Settings, log: RequestLog):
    results, candidates = _search(photo, services, settings, log)
    if results and not candidates:
        log.error("aucun ID FAISS n'existe dans reference_images : index et base désynchronisés")
        return _error(503, "SERVICE_UNAVAILABLE", "Index FAISS et PostgreSQL désynchronisés")

    decision = decide(candidates, settings.rules)
    payload = to_payload(decision, services.presign)
    log.decision(decision, candidates, settings.rules)
    log.reference_image(decision, payload, settings.image_url_ttl_s)

    if settings.debug:
        payload["debug"] = debug_payload(candidates, decision)
    return payload


# Les trois étapes chronométrées : descripteur MegaLoc, voisins FAISS, références PostgreSQL
def _search(photo, services: Services, settings: Settings, log: RequestLog):
    with log.step("MegaLoc"):
        vector = services.engine.embed(photo)
    with log.step("FAISS"):
        results = services.engine.nearest(vector, settings.top_k)
    with log.step("PostgreSQL"):
        candidates = services.find_candidates(results)

    log.top(results, candidates)
    return results, candidates


def _error(status_code: int, code: str, detail: str | None = None) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"code": code, "detail": detail})


# Charge MegaLoc, FAISS et S3 ; le service démarre même si un élément manque (/health l'explique)
def load_services(settings: Settings) -> Services:
    _log_rules(settings.rules)
    engine, reason = _load_engine(settings)
    if engine:
        _check_reference_ids(engine)
    return Services(engine, find_candidates, _load_presign(settings), reason)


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
    return engine, None


# Les IDs de l'index doivent être ceux de reference_images (build_index.py les y a copiés)
def _check_reference_ids(engine: Engine) -> None:
    ids = engine.reference_ids()
    try:
        found, with_image = reference_coverage(ids)
    except ReferencesUnavailable as error:
        logger.warning("IDs FAISS non vérifiés, PostgreSQL injoignable : %s", error)
        return

    logger.log(
        _coverage_level(found, len(ids)),
        "IDs FAISS présents dans reference_images : %d / %d (avec image S3 : %d)",
        found, len(ids), with_image,
    )


def _coverage_level(found: int, total: int) -> int:
    if found == total:
        return logging.INFO
    return logging.WARNING if found else logging.ERROR


def _load_presign(settings: Settings):
    try:
        from storage import BUCKET, presigned_url, s3
    except Exception as error:
        logger.warning("S3 indisponible (%r) : pas d'image de référence dans les réponses", error)
        return None

    logger.info(
        "S3 : bucket %s, région %s, URLs signées valables %d s",
        BUCKET, s3.meta.region_name, settings.image_url_ttl_s,
    )

    def presign(storage_key: str):
        try:
            return presigned_url(storage_key, settings.image_url_ttl_s)
        except Exception:
            logger.warning("URL S3 impossible pour %s", storage_key)
            return None

    return presign


def _log_rules(rules: Rules) -> None:
    logger.info(
        "Seuils provisoires, à calibrer (VPR_* dans .env) : NO_MATCH < %.2f | MEDIUM >= %.2f"
        " | HIGH >= %.2f avec %d réf. | marge %.2f | même lieu <= %.0f m | zone max %.0f m",
        rules.no_match_score, rules.medium_score, rules.high_score, rules.min_support_high,
        rules.score_margin, rules.place_radius_m, rules.max_area_radius_m,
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
