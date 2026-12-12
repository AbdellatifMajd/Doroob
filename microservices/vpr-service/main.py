"""Service HTTP VPR de Doroob : POST /recognitions et GET /health.

Démarrage (environnement conda actif, depuis n'importe quel dossier) :
    python microservices/vpr-service/main.py

Ordre du démarrage : configuration, OpenMP, PostgreSQL et PostGIS, fichiers de l'index, MegaLoc
(une fois), index FAISS, cohérence index / base, S3, puis FastAPI. Aucune collecte ni aucun calcul
d'embeddings n'est lancé ici : ces opérations passent par pipeline.py.
PyTorch et FAISS (module engine) ne sont importés qu'après validation de la configuration.
"""
import asyncio
import logging
import math
import subprocess
import sys
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Annotated

import requests
import uvicorn
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

import config
import repository
from config import ConfigError, Settings

logger = logging.getLogger("vpr")

MAPILLARY_LICENSE = "CC BY-SA 4.0"
FLICKR_LICENSES = {4: "CC BY 2.0", 5: "CC BY-SA 2.0", 9: "CC0 1.0", 11: "CC BY 4.0",
                   12: "CC BY-SA 4.0"}
PLACE_SOURCES = {"osm": ("openstreetmap", "© OpenStreetMap contributors (ODbL)")}
LOCATION_SOURCES = ("device", "exif")


class StartupError(Exception):
    """Composant indispensable absent ou incompatible : le service refuse les reconnaissances."""


class Busy(Exception):
    """Toutes les places de calcul sont prises et la file d'attente est pleine."""


@dataclass
class State:
    settings: Settings
    gate: "Gate"
    revision: str = "inconnue"
    recognizer: object | None = None  # engine.Recognizer, une fois tout vérifié
    reason: str | None = None         # pourquoi le service n'est pas prêt
    checks: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    s3_ready: bool = False
    lock: object | None = None  # verrou gardé ouvert : un seul service par dossier de données


class Gate:
    """Reconnaissances simultanées bornées, file d'attente bornée, attente bornée."""

    def __init__(self, capacity: int, max_waiting: int, timeout_s: float):
        self.capacity = capacity
        self.max_waiting = max_waiting
        self.timeout_s = timeout_s
        self.running = 0
        self.waiting = 0
        self._semaphore = asyncio.Semaphore(capacity)

    @asynccontextmanager
    async def slot(self):
        if self._semaphore.locked() and self.waiting >= self.max_waiting:
            raise Busy()
        self.waiting += 1
        try:
            await asyncio.wait_for(self._semaphore.acquire(), self.timeout_s)
        except TimeoutError as error:
            raise Busy() from error
        finally:
            self.waiting -= 1
        self.running += 1
        try:
            yield
        finally:
            self.running -= 1
            self._semaphore.release()


class RequestLog:
    """Lignes d'une reconnaissance, préfixées par un identifiant court. Jamais la photo, jamais
    une URL signée ; en production, ni le détail des candidats ni les coordonnées du touriste."""

    def __init__(self, settings: Settings):
        self.id = uuid.uuid4().hex[:6]
        self.detail_level = logging.DEBUG if settings.production else logging.INFO
        self.started = time.perf_counter()
        self.steps: dict[str, float] = {}

    def log(self, level: int, message: str, *args) -> None:
        logger.log(level, f"[{self.id}] {message}", *args)

    def detail(self, message: str, *args) -> None:
        self.log(self.detail_level, message, *args)

    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self.started) * 1000


# ======================================================================== Application

def create_app(settings: Settings) -> FastAPI:
    state = State(settings, Gate(settings.max_concurrent, settings.max_waiting,
                                 settings.queue_timeout_s))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        start(state)  # le serveur n'accepte aucune requête avant la fin des vérifications
        yield

    app = FastAPI(title="Doroob VPR", lifespan=lifespan)
    app.state.vpr = state

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if _too_large(request, settings.max_upload_bytes):
            response = _error(413, "IMAGE_TOO_LARGE")
        else:
            response = await call_next(request)
        response.headers["X-VPR-Revision"] = state.revision
        return response

    # Ajouté en dernier, donc le plus externe : les erreurs du garde gardent les en-têtes CORS
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins),
                       allow_methods=["GET", "POST"], allow_headers=["*"],
                       expose_headers=["X-VPR-Revision"])

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError):
        fields_in_error = ", ".join(".".join(map(str, item["loc"])) for item in error.errors())
        return _error(422, "INVALID_REQUEST", f"champs invalides : {fields_in_error}")

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception):
        logger.exception("Erreur inattendue sur %s", request.url.path)
        return _error(500, "INTERNAL_ERROR")

    app.post("/recognitions")(recognize)
    app.get("/health")(health)
    return app


async def recognize(
    request: Request,
    image: Annotated[UploadFile, File()],
    refinement_token: Annotated[str | None, Form()] = None,
    latitude: Annotated[str | None, Form()] = None,
    longitude: Annotated[str | None, Form()] = None,
    location_accuracy_m: Annotated[str | None, Form()] = None,
    location_source: Annotated[str | None, Form()] = None,
):
    """Une photo (et, si l'app le peut, la position de prise de vue) -> lieu ou zone probable."""
    state: State = request.app.state.vpr
    log = RequestLog(state.settings)
    if state.recognizer is None:
        log.log(logging.ERROR, "refusée, service non prêt : %s", state.reason)
        return _error(503, "SERVICE_UNAVAILABLE", state.reason)

    data = await image.read(state.settings.max_upload_bytes + 1)
    if len(data) > state.settings.max_upload_bytes:
        log.log(logging.WARNING, "photo refusée : plus de %d Mo",
                state.settings.max_upload_bytes // 2**20)
        return _error(413, "IMAGE_TOO_LARGE")

    gps = parse_gps(latitude, longitude, location_accuracy_m, location_source, log)
    language = preferred_language(request.headers.get("accept-language"))
    try:
        async with state.gate.slot():
            result = await run_in_threadpool(run_recognition, state, data, gps,
                                             refinement_token, language, log)
    except Busy:
        log.log(logging.WARNING, "refusée : service saturé (%d en cours, %d en attente)",
                state.gate.running, state.gate.waiting)
        response = _error(503, "SERVICE_BUSY", "Service saturé, réessayer dans un instant")
        response.headers["Retry-After"] = "5"
        return response
    return result


def run_recognition(state: State, data: bytes, gps, token: str | None, language: str,
                    log: RequestLog):
    import engine

    started = time.perf_counter()
    try:
        photo = engine.decode_photo(data)
    except engine.InvalidImage as error:
        log.log(logging.WARNING, "photo illisible (%s) : INVALID_IMAGE", error)
        return {"status": "INVALID_IMAGE"}
    decoding_ms = (time.perf_counter() - started) * 1000
    log.detail("photo de %d Ko, %d x %d px | device %s | GPS : %s", len(data) // 1024,
               *photo.size, state.recognizer.model.device, _describe_gps(gps, state))
    try:
        recognition = state.recognizer.recognize(photo, gps, token)
    except repository.DatabaseUnavailable as error:
        log.log(logging.ERROR, "PostgreSQL indisponible : %s", error)
        return _error(503, "SERVICE_UNAVAILABLE", "Base de données indisponible")

    payload = to_payload(recognition, state, language)
    for line in engine.describe(recognition, state.settings.rules):
        log.detail("%s", line)
    if "referenceImage" in payload:
        log.detail("image de référence : %s (URL signée, %d s)",
                   recognition.decision.reference.reference.storage_key,
                   state.settings.image_url_ttl_s)
    steps = {"décodage": decoding_ms, **recognition.timings}
    log.log(logging.INFO, "%s en %.0f ms", payload["status"], log.elapsed_ms())
    log.detail("temps : %s", " | ".join(f"{name} {ms:.0f} ms" for name, ms in steps.items()))
    if state.settings.debug:
        payload["debug"] = debug_payload(recognition)
    return payload


def health(request: Request):
    state: State = request.app.state.vpr
    database = _database_check()
    ready = state.recognizer is not None and database["ok"]
    recognizer = state.recognizer
    return {
        "status": "ok",
        "service": "vpr",
        "ready": ready,
        "reason": state.reason or (None if database["ok"] else database["detail"]),
        "revision": state.revision,
        "device": recognizer.model.device if recognizer else None,
        "indexedReferences": recognizer.index.size if recognizer else 0,
        "checks": {**state.checks, "database": database},
        "warnings": state.warnings,
        "load": {"running": state.gate.running, "waiting": state.gate.waiting,
                 "capacity": state.gate.capacity,
                 "pendingRefinements": len(recognizer.refinements) if recognizer else 0},
    }


# ======================================================================== Entrées

def parse_gps(latitude, longitude, accuracy, source, log: RequestLog):
    """Position facultative : une valeur absente ou invalide est ignorée, jamais bloquante."""
    import engine

    if latitude is None and longitude is None:
        return None
    try:
        lat, lon = float(latitude), float(longitude)
        accuracy_m = float(accuracy) if accuracy not in (None, "") else None
    except (TypeError, ValueError):
        lat = lon = math.nan
        accuracy_m = None
    valid = (math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180
             and (abs(lat) > 1e-6 or abs(lon) > 1e-6)
             and (accuracy_m is None or (math.isfinite(accuracy_m) and accuracy_m >= 0)))
    if not valid:
        log.log(logging.WARNING, "position reçue invalide : ignorée")
        return None
    kind = source if source in LOCATION_SOURCES else "device"
    return engine.Gps(lat, lon, accuracy_m, kind)


def preferred_language(accept_language: str | None) -> str:
    """Langue préférée de l'app : "fr-FR,fr;q=0.9" -> "fr"."""
    first = (accept_language or "en").split(",")[0]
    return first.split(";")[0].split("-")[0].strip().lower() or "en"


def _too_large(request: Request, limit: int) -> bool:
    length = request.headers.get("content-length", "")
    return (request.method == "POST" and length.isdigit()
            and int(length) > limit + 1024 * 1024)  # marge pour les champs du formulaire


def _describe_gps(gps, state: State) -> str:
    if gps is None:
        return "absent (recherche globale)"
    accuracy = "inconnue" if gps.accuracy_m is None else f"±{gps.accuracy_m:.0f} m"
    usable = gps.usable(state.settings.rules)
    return f"{gps.source}, précision {accuracy}" + ("" if usable else ", trop imprécis : ignoré")


# ======================================================================== Réponses

def to_payload(recognition, state: State, language: str) -> dict:
    decision = recognition.decision
    if decision.status == "NO_MATCH":
        return {"status": "NO_MATCH"}
    location = decision.location
    if decision.status == "PARTIAL_MATCH":
        payload = {"status": "PARTIAL_MATCH", "visualConfidence": decision.visual,
                   "locationConfidence": location.confidence}
        if location.area:
            payload["probableArea"] = payload["area"] = _area(location.area)  # area : ancien nom
        if recognition.token:
            payload["refinementToken"] = recognition.token
        return payload

    payload = {
        "status": "MATCH_FOUND",
        "confidence": decision.confidence,
        "visualConfidence": decision.visual,
        "locationConfidence": location.confidence,
        # Destination de la carte : lieu vérifié, sinon centre de la zone de prise de vue
        "location": _point(*decision.destination),
    }
    if decision.place.found:
        payload["placeConfidence"] = decision.place.confidence
        payload["place"] = _place(decision.place.found, language)
    if location.area and location.confidence != "LOW":
        payload["estimatedCameraLocation"] = _area(location.area)
    image = reference_image(decision.reference, state)
    if image:
        payload["referenceImage"] = image
    return payload


def _place(found, language: str) -> dict:
    source, attribution = PLACE_SOURCES.get(found.source, (found.source, None))
    place = {
        "id": f"{found.source}:{found.external_id}" if found.external_id else str(found.id),
        # Langue de l'app, sinon anglais ou français, sinon le nom principal (souvent en arabe)
        "name": next((found.names[lang] for lang in (language, "en", "fr")
                      if found.names.get(lang)), found.name),
        "category": found.category,
        "location": _point(found.latitude, found.longitude),
        "source": source,
    }
    if attribution:
        place["attribution"] = attribution
    return place


def reference_image(candidate, state: State) -> dict | None:
    """Image de référence privée (URL S3 temporaire) et crédits exigés par sa licence."""
    reference = candidate.reference if candidate else None
    if not reference or not reference.storage_key or not state.s3_ready:
        return None
    try:
        url = repository.presigned_url(reference.storage_key, state.settings.image_url_ttl_s)
    except Exception as error:  # S3 facultatif : la reconnaissance reste valable sans image
        logger.warning("URL S3 impossible pour %s : %s", reference.storage_key, error)
        return None
    return {"url": url, "source": reference.source, **_credits(reference)}


def _credits(reference) -> dict:
    if reference.source == "mapillary":
        return {"license": MAPILLARY_LICENSE,
                "pageUrl": f"https://www.mapillary.com/app/?pKey={reference.external_id}"}
    if reference.source == "flickr":
        license_id = reference.metadata.get("license")
        credits = {"license": FLICKR_LICENSES.get(int(license_id)) if str(license_id).isdigit()
                   else None, "pageUrl": reference.metadata.get("source_url")}
        return {key: value for key, value in credits.items() if value}
    return {}


def debug_payload(recognition) -> dict:
    """Candidats et scores, seulement si VPR_DEBUG=true (calibrage)."""
    return {"candidates": [
        {"id": c.id, "score": round(c.score, 4), "full": c.full, "photos": sorted(c.photos),
         "shows": {"place": c.seen.place.label, "evidence": c.seen.evidence} if c.seen else None}
        for c in recognition.candidates[:20]]}


def _area(area) -> dict:
    return {"center": _point(area.latitude, area.longitude), "radiusMeters": area.radius_m}


def _point(latitude: float, longitude: float) -> dict:
    return {"latitude": round(latitude, 6), "longitude": round(longitude, 6)}


def _error(status_code: int, code: str, detail: str | None = None) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"code": code, "detail": detail})


# ======================================================================== Démarrage

def start(state: State) -> None:
    """Vérifie et charge tout, une fois. Un composant indispensable manquant : service non prêt,
    /health explique pourquoi et /recognitions répond 503."""
    settings = state.settings
    state.revision = _revision()
    logger.info("Service VPR, révision %s (%s), environnement %s", state.revision,
                config.SERVICE_DIR, settings.environment)
    _log_rules(settings.rules)
    try:
        state.lock = repository.try_lock(settings.lock_path("service"))
        if state.lock is None:
            raise StartupError("un autre service VPR utilise déjà ce dossier de données :"
                               " un seul modèle et un seul index en mémoire")
        if repository.is_locked(settings.lock_path("embed")):
            state.warnings.append("calcul d'embeddings en cours : mémoire partagée avec lui")
        engine = _import_engine()
        problem = engine.openmp_problem()
        if problem:
            raise StartupError(f"conflit OpenMP : {problem}")
        schema = _check_database(state)
        model = _load_model(state, engine)
        index = _load_index(state, engine, model)
    except StartupError as error:
        state.reason = str(error)
        logger.error("Service NON PRÊT : %s", error)
        return
    _check_coverage(state, index)
    _check_s3(state, index)
    state.recognizer = engine.Recognizer(model, index, settings, with_places=schema["catalog"])
    for warning in state.warnings:
        logger.warning("Attention : %s", warning)
    logger.info("Service prêt sur http://%s:%d (%d en parallèle, %d en attente au plus)",
                settings.host, settings.port, settings.max_concurrent, settings.max_waiting)


def _import_engine():
    try:
        import engine
    except ImportError as error:
        raise StartupError(f"dépendance manquante : {error} (README, « Installation »)") from error
    return engine


def _check_database(state: State) -> dict:
    try:
        schema = repository.schema_status()
    except repository.DatabaseUnavailable as error:
        raise StartupError(f"PostgreSQL injoignable : {error} (vérifie DB_* dans .env)") from error
    if not schema["postgis"] or not schema["references"]:
        raise StartupError("PostGIS ou reference_images absents : applique les migrations Laravel")
    state.checks["catalog"] = {"ok": schema["catalog"], "places": schema["places"],
                               "outlines": schema["outlines"]}
    if not schema["catalog"]:
        state.warnings.append("catalogue des lieux absent ou sans colonne area : aucun lieu ne"
                              " sera nommé (php artisan migrate, puis python pipeline.py places)")
    elif not schema["places"]:
        state.warnings.append("catalogue des lieux vide : python pipeline.py places")
    elif not schema["outlines"]:
        state.warnings.append("lieux importés sans contours (ancien import) : seuls les nœuds"
                              " OSM peuvent être nommés, python pipeline.py places")
    logger.info("PostgreSQL : PostGIS %s | catalogue : %d lieux, dont %d avec contour",
                schema["postgis"], schema["places"], schema["outlines"])
    return schema


def _load_model(state: State, engine):
    started = time.perf_counter()
    try:
        model = engine.load_model(state.settings)
    except Exception as error:  # réseau, poids, device : le message dit quoi corriger
        raise StartupError(f"MegaLoc indisponible : {error}") from error
    state.checks["megaloc"] = {"ok": True, "device": model.device, "repo": model.repo,
                               "fingerprint": model.fingerprint}
    logger.info("MegaLoc %s sur %s, empreinte %s, chargé en %.1f s", model.repo, model.device,
                model.fingerprint, time.perf_counter() - started)
    return model


def _load_index(state: State, engine, model):
    settings = state.settings
    started = time.perf_counter()
    try:
        index, warnings = engine.load_index(settings, model.fingerprint)
        engine.check_dimension(model, index)
    except engine.IndexUnavailable as error:
        raise StartupError(f"index FAISS : {error}") from error
    memory = engine.memory_warning(settings.index_path)
    state.warnings += warnings + ([memory] if memory else [])
    state.checks["faiss"] = {"ok": True, "type": index.kind, "count": index.size,
                             "dimension": index.dimension}
    logger.info("Index FAISS %s : %s, %d références, %.1f Go, chargé en %.1f s",
                settings.index_path, index.kind, index.size,
                settings.index_path.stat().st_size / 1e9, time.perf_counter() - started)
    return index


def _check_coverage(state: State, index) -> None:
    """Les IDs de l'index doivent être ceux de reference_images (même base qu'à la construction)."""
    ids = index.ids().tolist()
    try:
        found, with_image = repository.index_coverage(ids)
    except repository.DatabaseUnavailable as error:
        state.warnings.append(f"IDs FAISS non vérifiés : {error}")
        return
    state.checks["consistency"] = {"ok": found == len(ids), "indexed": len(ids),
                                   "inDatabase": found, "withImage": with_image}
    if found != len(ids):
        state.warnings.append(f"{len(ids) - found} IDs de l'index absents de reference_images :"
                              " index construit sur une autre base ? (python pipeline.py check)")
    logger.info("IDs FAISS dans reference_images : %d / %d (avec image S3 : %d)", found,
                len(ids), with_image)


def _check_s3(state: State, index) -> None:
    """Une vraie image de référence, lue par URL signée comme le fera l'app (1 octet suffit)."""
    try:
        keys = repository.storage_keys(index.ids()[:200].tolist())
        key = next(iter(keys.values()), None)
        if key is None:
            raise repository.StorageUnavailable("aucune image indexée à tester")
        url = repository.presigned_url(key, 300)
        status = requests.get(url, headers={"Range": "bytes=0-0"}, timeout=5).status_code
        if status not in (200, 206):
            raise repository.StorageUnavailable(f"{key} refusée (HTTP {status}) : vérifie"
                                                " AWS_DEFAULT_REGION")
        state.s3_ready, detail = True, f"{key} accessible"
    except requests.RequestException as error:  # message sans l'URL signée
        detail = f"image comparative indisponible : S3 injoignable ({type(error).__name__})"
    except Exception as error:  # S3 facultatif : seules les images comparatives manquent
        detail = f"image comparative indisponible : {error}"
    state.checks["s3"] = {"ok": state.s3_ready, "detail": detail}
    if not state.s3_ready:
        state.warnings.append(f"S3 : {detail}")
    logger.info("S3 : %s", detail)


def _database_check() -> dict:
    try:
        repository.value("SELECT 1")
    except repository.DatabaseUnavailable as error:
        return {"ok": False, "detail": f"PostgreSQL injoignable : {error}"}
    return {"ok": True, "detail": None}


def _revision() -> str:
    """Commit Git du code chargé : vérifie que le téléphone parle au bon processus."""
    def git(*args) -> str:
        return subprocess.run(["git", "-C", str(config.SERVICE_DIR), *args], capture_output=True,
                              text=True, timeout=3).stdout.strip()
    try:
        commit = git("rev-parse", "--short", "HEAD")
        changed = git("status", "--porcelain", "--", ".")
    except (OSError, subprocess.SubprocessError):
        return "inconnue"
    return f"{commit}{' + modifications locales' if changed else ''}" if commit else "inconnue"


def _log_rules(rules) -> None:
    logger.info(
        "Règles provisoires (VPR_* dans .env) : NO_MATCH < %.2f | MEDIUM >= %.2f | HIGH >= %.2f"
        " avec %d confirmations | marge %.2f | même endroit <= %.0f m | lieu <= %.0f m"
        " | titre <= %.0f m, face à <= %.0f m (champ %.0f°), au pied <= %.0f m"
        " | GPS <= %.0f m de précision, rayon %.0f m", rules.no_match_score, rules.medium_score,
        rules.high_score, rules.min_support_high, rules.score_margin, rules.place_radius_m,
        rules.max_place_distance_m, rules.title_max_m, rules.facing_max_m, rules.camera_fov_deg,
        rules.near_max_m, rules.gps_max_accuracy_m, rules.gps_radius_m)


def setup_logging(settings: Settings) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    for library in ("faiss", "botocore", "urllib3", "PIL"):
        logging.getLogger(library).setLevel(logging.WARNING)


def main() -> int:
    try:
        settings = config.settings()
    except ConfigError as error:
        print(error, file=sys.stderr)
        return 2
    setup_logging(settings)
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_config=None,
                access_log=not settings.production)
    return 0


if __name__ == "__main__":
    sys.exit(main())
