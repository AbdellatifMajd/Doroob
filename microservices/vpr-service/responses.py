"""Réponses JSON envoyées à l'app mobile (contrat : README.md, « Contrat de l'API »)."""
from candidates import Candidate, PlaceLink
from decision import Area, Decision, Match, Partial
from geo import distance_m

MAPILLARY_LICENSE = "CC BY-SA 4.0"

# Licences Flickr retenues par flickr.py (identifiants de l'API Flickr)
FLICKR_LICENSES = {
    4: "CC BY 2.0",
    5: "CC BY-SA 2.0",
    9: "CC0 1.0",
    11: "CC BY 4.0",
    12: "CC BY-SA 4.0",
}

# Données de lieux : nom public de la source et mention exigée par sa licence
PLACE_SOURCES = {
    "osm": ("openstreetmap", "© OpenStreetMap contributors (ODbL)"),
}


def to_payload(decision: Decision, presign, language: str = "en") -> dict:
    if isinstance(decision, Match):
        return _match(decision, presign, language)
    if isinstance(decision, Partial):
        return _partial(decision)
    return {"status": "NO_MATCH"}


# Langue préférée de l'app : "fr-FR,fr;q=0.9" -> "fr"
def preferred_language(accept_language: str | None) -> str:
    first = (accept_language or "en").split(",")[0]
    return first.split(";")[0].split("-")[0].strip().lower() or "en"


# Détail des candidats, seulement si VPR_DEBUG=true (calibrage des seuils)
def debug_payload(candidates: list[Candidate], decision: Decision) -> dict:
    origin = _decided_point(decision)
    return {
        "candidates": [
            {
                "id": c.reference_id,
                "score": round(c.score, 4),
                "distanceMeters": _distance_from(origin, c),
                "places": [link.name for link in c.places],
            }
            for c in candidates
        ]
    }


def _match(match: Match, presign, language: str) -> dict:
    payload = {
        "status": "MATCH_FOUND",
        "confidence": match.confidence,
        "visualConfidence": match.visual,
        "locationConfidence": match.location.confidence,
        # Destination de la carte : lieu vérifié, sinon centre de la zone de prise de vue
        "location": _point(*match.destination),
    }
    if match.place.link:
        payload["placeConfidence"] = match.place.confidence
        payload["place"] = _place(match.place.link, language)
    if match.location.area:
        payload["estimatedCameraLocation"] = _area(match.location.area)

    image = reference_image(match.reference, presign)
    if image:
        payload["referenceImage"] = image
    return payload


def _partial(partial: Partial) -> dict:
    payload = {
        "status": "PARTIAL_MATCH",
        "visualConfidence": partial.visual,
        "locationConfidence": partial.location.confidence,
    }
    if partial.location.area:
        area = _area(partial.location.area)
        payload["probableArea"] = area
        payload["area"] = area  # ancien nom, gardé pour les versions précédentes de l'app
    return payload


def _place(link: PlaceLink, language: str) -> dict:
    source, attribution = PLACE_SOURCES.get(link.source, (link.source, None))
    place = {
        "id": f"{link.source}:{link.external_id}" if link.external_id else str(link.place_id),
        "name": (link.names or {}).get(language) or link.name,
        "category": link.category,
        "location": _point(link.latitude, link.longitude),
        "source": source,
    }
    if attribution:
        place["attribution"] = attribution
    return place


# Image de référence privée (URL S3 temporaire) et crédits exigés par sa licence
def reference_image(candidate: Candidate, presign) -> dict | None:
    if not candidate.storage_key or presign is None:
        return None

    url = presign(candidate.storage_key)
    if not url:
        return None

    return {"url": url, "source": candidate.source, **_credits(candidate)}


def _credits(candidate: Candidate) -> dict:
    if candidate.source == "mapillary":
        return {
            "license": MAPILLARY_LICENSE,
            "pageUrl": f"https://www.mapillary.com/app/?pKey={candidate.external_id}",
        }
    if candidate.source == "flickr":
        return _flickr_credits(candidate.metadata or {})
    return {}


# Le propriétaire Flickr n'est connu que par son identifiant : le lien vers la photo le crédite
def _flickr_credits(metadata: dict) -> dict:
    credits = {
        "license": FLICKR_LICENSES.get(_as_int(metadata.get("license"))),
        "pageUrl": metadata.get("source_url"),
    }
    return {key: value for key, value in credits.items() if value}


def _area(area: Area) -> dict:
    return {"center": _point(area.latitude, area.longitude), "radiusMeters": area.radius_m}


def _distance_from(origin, candidate: Candidate) -> int | None:
    if not origin:
        return None
    return round(distance_m(*origin, candidate.latitude, candidate.longitude))


def _decided_point(decision: Decision):
    if isinstance(decision, Match):
        return decision.destination
    if isinstance(decision, Partial) and decision.location.area:
        return decision.location.area.latitude, decision.location.area.longitude
    return None


def _point(latitude: float, longitude: float) -> dict:
    return {"latitude": round(latitude, 6), "longitude": round(longitude, 6)}


def _as_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
