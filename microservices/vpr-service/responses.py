"""Réponses JSON envoyées à l'app mobile (contrat : mobile/src/modules/vpr/README.md)."""
from decision import Candidate, Decision, Match, Partial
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


def to_payload(decision: Decision, presign) -> dict:
    if isinstance(decision, Match):
        return _match(decision, presign)
    if isinstance(decision, Partial):
        return _partial(decision)
    return {"status": "NO_MATCH"}


# Détail des candidats, seulement si VPR_DEBUG=true (calibrage des seuils)
def debug_payload(candidates: list[Candidate], decision: Decision) -> dict:
    origin = _decided_point(decision)
    return {
        "candidates": [
            {
                "id": c.reference_id,
                "score": round(c.score, 4),
                "distanceMeters": _distance_from(origin, c),
            }
            for c in candidates
        ]
    }


def _match(match: Match, presign) -> dict:
    payload = {
        "status": "MATCH_FOUND",
        "location": _point(match.latitude, match.longitude),
        "confidence": match.confidence,
    }
    image = reference_image(match.best, presign)
    if image:
        payload["referenceImage"] = image
    return payload


def _partial(partial: Partial) -> dict:
    payload = {"status": "PARTIAL_MATCH"}
    if partial.center:
        payload["area"] = {
            "center": _point(*partial.center),
            "radiusMeters": partial.radius_m,
        }
    return payload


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


def _distance_from(origin, candidate: Candidate) -> int | None:
    if not origin:
        return None
    return round(distance_m(*origin, candidate.latitude, candidate.longitude))


def _decided_point(decision: Decision):
    if isinstance(decision, Match):
        return decision.latitude, decision.longitude
    if isinstance(decision, Partial):
        return decision.center
    return None


def _point(latitude: float, longitude: float) -> dict:
    return {"latitude": round(latitude, 6), "longitude": round(longitude, 6)}


def _as_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
