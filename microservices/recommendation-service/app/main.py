"""Service de recommandation Doroob (FastAPI).

- GET  /health           : état du service et du catalogue de lieux.
- GET  /rules            : table de correspondance tags du questionnaire → règles.
- POST /recommendations  : tags à éviter (profil du questionnaire) → lieux recommandés.
- GET  /places/{type}/{id}: fiche détaillée d'un lieu (OpenStreetMap, Wikipedia, galerie).
- GET  /route             : itinéraire à pied entre deux points (OSRM), tracé dans l'application.
- GET  /search            : recherche de lieux (catalogue) et de photos (Wikimedia Commons).
"""

import json
import logging
import os
from functools import lru_cache
from typing import Literal

import httpx

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from app.config import get_settings
from app.details import DetailsResolver, _distance_m, osm_info
from app.photos import PhotoResolver
from app.recommender import KINDS, public_fields, recommend
from app.routing import RouteNotFound, walking_route
from app.rules import ITINERARY_CONSTRAINTS, RULES
from app.search import CommonsSearch, PlaceSearch

logger = logging.getLogger("uvicorn.error")

app = FastAPI(title="Doroob recommendation service")

# Nécessaire pour la version web de l'application mobile (Expo web) en développement.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("CORS_ALLOW_ORIGINS", "*").split(",")],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Accept"],
)


# ----------------------------------------------------------------------
# Catalogue des lieux (data/places.json, créé par « python -m app.osm_import »)
# ----------------------------------------------------------------------

class Catalog:
    def __init__(self, payload: dict, enrichment: dict | None = None):
        self.imported_at = payload.get("imported_at")
        self.places: list[dict] = payload.get("places", [])
        self.enriched_at = (enrichment or {}).get("enriched_at")
        if enrichment:
            self._apply(enrichment)
        self.tags_by_id = {place["id"]: place.get("tags", {}) for place in self.places}
        self.by_id = {place["id"]: place for place in self.places}

    def _apply(self, enrichment: dict) -> None:
        """Ajoute les liens Wikidata et le guide Wikivoyage trouvés par « python -m app.enrich »."""
        links = enrichment.get("wikidata", {})
        guide = enrichment.get("wikivoyage", {})
        for place in self.places:
            if place["id"] in links:
                place["wikidata_checked"] = True   # pas besoin de chercher à nouveau au runtime
                if not place.get("wikidata") and links[place["id"]]:
                    place["wikidata"] = links[place["id"]]
                    place["popularity"] = round(place["popularity"] + 3, 2)   # même poids qu'osm_import
            if place["id"] in guide:
                place["guide"] = guide[place["id"]]
                place["popularity"] = round(place["popularity"] + 1, 2)       # cité dans un guide


@lru_cache
def get_catalog() -> Catalog:
    settings = get_settings()
    try:
        payload = json.loads(settings.places_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(
            status_code=503,
            detail="Place catalogue missing: run « python -m app.osm_import » in recommendation-service.",
        )
    try:
        enrichment = json.loads(settings.enrichment_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        enrichment = None
        logger.info("Pas d'enrichissement (data/enrichment.json) : lancez « python -m app.enrich ».")
    catalog = Catalog(payload, enrichment)
    logger.info("Catalogue chargé : %d lieux (import du %s, enrichi le %s)",
                len(catalog.places), catalog.imported_at, catalog.enriched_at)
    return catalog


@lru_cache
def get_photo_resolver() -> PhotoResolver:
    settings = get_settings()
    if not settings.wikimedia_user_agent:
        logger.warning("WIKIMEDIA_CONTACT non défini : les photos Wikimedia sont désactivées.")
    return PhotoResolver(settings.photos_cache_path, settings.wikimedia_user_agent, settings.http_timeout_s)


@lru_cache
def get_place_search() -> PlaceSearch:
    return PlaceSearch(get_catalog().places)


@lru_cache
def get_commons_search() -> CommonsSearch:
    return CommonsSearch(get_settings().wikimedia_user_agent, get_catalog().places)


@lru_cache
def get_details_resolver() -> DetailsResolver:
    settings = get_settings()
    return DetailsResolver(settings.details_cache_path, settings.wikimedia_user_agent)


# ----------------------------------------------------------------------
# Format de la requête
# ----------------------------------------------------------------------

Kind = Literal["visit", "eat", "stay"]


class RecommendationRequest(BaseModel):
    """{"avoid_tags": ["alcohol", "crowds"], "kinds": ["visit"], "limit_per_kind": 10}

    avoid_tags : le champ « tags » du profil renvoyé par POST /travel-profile (ai-service).
    """

    model_config = ConfigDict(extra="forbid")

    avoid_tags: list[str] = Field(default_factory=list, max_length=100)
    kinds: list[Kind] = Field(default_factory=lambda: list(KINDS), min_length=1)
    limit_per_kind: int = Field(default=10, ge=1, le=50)
    with_photos: bool = True



# ----------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------

@app.get("/health")
def health() -> dict:
    catalog = get_catalog()
    return {"status": "ok", "places": len(catalog.places), "imported_at": catalog.imported_at,
            "enriched_at": catalog.enriched_at}


@app.get("/rules")
def rules() -> dict:
    return {
        "place_rules": [
            {
                "rule": rule.id, "effect": rule.effect, "tags": sorted(rule.tags),
                "also_requires": sorted(rule.also_requires), "reason": rule.reason,
                **({"points": rule.weight} if rule.effect == "penalty" else {}),
            }
            for rule in RULES
        ],
        "itinerary_constraints": ITINERARY_CONSTRAINTS,
    }


@app.post("/recommendations")
async def recommendations(request: RecommendationRequest) -> dict:
    catalog = get_catalog()
    avoid_tags = {tag.strip().lower() for tag in request.avoid_tags if tag and tag.strip()}
    kinds = tuple(dict.fromkeys(request.kinds))

    result = recommend(catalog.places, avoid_tags, kinds, request.limit_per_kind)

    photos_note = None
    if request.with_photos:
        shown = [place for items in result.results.values() for place in items]
        await get_photo_resolver().attach(shown, catalog.tags_by_id)
        if not get_settings().wikimedia_contact:
            photos_note = "Photos disabled: set WIKIMEDIA_CONTACT (a URL or e-mail) to enable Wikimedia photos."

    logger.info(
        "Recommandations : %d tag(s), %d lieu(x) exclu(s), %d gardé(s).",
        len(avoid_tags), result.stats["excluded"], result.stats["kept"],
    )
    return {
        "results": result.results,
        "applied_rules": result.applied_rules,
        "itinerary_constraints": result.itinerary_constraints,
        "unknown_tags": result.unknown_tags,
        "stats": result.stats,
        "photos_note": photos_note,
        "attribution": "Place data © OpenStreetMap contributors (ODbL). Photos: Wikimedia Commons, "
                       "see author and license on each photo.",
    }


# Au-delà, un itinéraire à pied n'a pas de sens (et charge inutilement le serveur de routage)
MAX_WALKING_DISTANCE_M = 60_000


@app.get("/route")
async def route(
    from_lat: float = Query(ge=-90, le=90), from_lon: float = Query(ge=-180, le=180),
    to_lat: float = Query(ge=-90, le=90), to_lon: float = Query(ge=-180, le=180),
) -> dict:
    """Itinéraire à pied (OSRM) : distance, durée, tracé et étapes, affichés dans l'application."""
    if _distance_m(from_lat, from_lon, to_lat, to_lon) > MAX_WALKING_DISTANCE_M:
        raise HTTPException(status_code=422, detail="Too far to walk: you are more than 60 km away.")
    try:
        return await walking_route(get_settings().routing_url, (from_lat, from_lon), (to_lat, to_lon))
    except RouteNotFound:
        raise HTTPException(status_code=404, detail="No walking route found between these points.")
    except httpx.HTTPError as error:
        logger.warning("Serveur de routage indisponible : %s", error)
        raise HTTPException(status_code=502, detail="The routing server is unavailable, try again later.")


@app.get("/search")
async def search(
    q: str = Query(min_length=1, max_length=100, description="Nom ou type de lieu (« Koutoubia », « jardin »)"),
    limit: int = Query(default=20, ge=1, le=50),
    with_photos: bool = True,
) -> dict:
    """Lieux du catalogue correspondant à la recherche + photos Wikimedia Commons."""
    catalog = get_catalog()
    places = get_place_search().search(q, limit)
    results = [{**public_fields(place), "penalties": []} for place in places]

    commons: list[dict] = []
    if with_photos:
        await get_photo_resolver().attach(results, catalog.tags_by_id)
        commons = await get_commons_search().search(q)

    logger.info("Recherche « %s » : %d lieu(x), %d photo(s) Commons.", q, len(results), len(commons))
    return {
        "query": q,
        "results": results,
        "commons_photos": commons,
        "photos_note": None if get_settings().wikimedia_contact else
            "Photos disabled: set WIKIMEDIA_CONTACT (a URL or e-mail) to enable Wikimedia photos.",
        "attribution": "Place data © OpenStreetMap contributors (ODbL). Photos: Wikimedia Commons, "
                       "see author and license on each photo.",
    }


def _guide_for(place: dict, lang: str) -> dict | None:
    """Fiche Wikivoyage dans la langue demandée, sinon anglais, sinon français."""
    guide = place.get("guide") or {}
    for language in (lang, "en", "fr"):
        if guide.get(language):
            return {**guide[language], "language": language, "source": "Wikivoyage", "license": "CC BY-SA 4.0"}
    return None


@app.get("/places/{osm_type}/{osm_id}")
async def place_details(
    osm_type: Literal["node", "way", "relation"],
    osm_id: int,
    lang: str = Query(default="en", pattern=r"^[a-z]{2}$", description="Langue du résumé Wikipedia"),
) -> dict:
    """Fiche d'un lieu : champs de la recommandation + infos pratiques + Wikipedia + galerie."""
    catalog = get_catalog()
    place = catalog.by_id.get(f"{osm_type}/{osm_id}")
    if place is None:
        raise HTTPException(status_code=404, detail="Unknown place.")

    tags = catalog.tags_by_id.get(place["id"], {})
    result = public_fields(place)
    await get_photo_resolver().attach([result], catalog.tags_by_id)
    wiki = await get_details_resolver().get(place, tags, lang) or {}

    # Galerie : photo principale d'abord, sans doublon
    gallery = [result["photo"]] if result.get("photo") else []
    seen = {photo["url"] for photo in gallery}
    for photo in wiki.get("gallery", []):
        if photo.get("url") not in seen:
            seen.add(photo["url"])
            gallery.append(photo)

    return {
        **result,
        "info": osm_info(tags),
        "wikipedia": wiki.get("wikipedia"),
        "facts": wiki.get("facts"),
        "guide": _guide_for(place, lang),
        "gallery": gallery,
        "details_note": None if get_settings().wikimedia_contact else
            "History and more photos need WIKIMEDIA_CONTACT (a URL or e-mail) on the recommendation service.",
        "attribution": "Place data © OpenStreetMap contributors (ODbL). "
                       "Text: Wikipedia and Wikivoyage (CC BY-SA). "
                       "Photos: Wikimedia Commons, see author and license on each photo.",
    }
