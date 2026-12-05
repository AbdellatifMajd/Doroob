"""Tests de l'API avec des doublures clairement identifiées : ni MegaLoc, ni FAISS, ni PostgreSQL,
ni S3 ne sont utilisés ici. La validation réelle passe par check_pipeline.py et l'app mobile.
"""
import logging
import re
from dataclasses import replace
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from candidates import Candidate, PlaceLink
from config import Settings
from main import Services, create_app
from references import ReferencesUnavailable

KOUTOUBIA = (31.623670, -7.993720)
NORTH_20_M = (31.623850, -7.993720)
KOUTOUBIA_PLACE = PlaceLink(7, "Koutoubia", "mosque", *KOUTOUBIA, external_id="way/42",
                            names={"fr": "Mosquée Koutoubia", "es": "Mezquita Kutubía"})


def flickr(reference_id, point, owner, places=()):
    return Candidate(reference_id, 0, *point, source="flickr", external_id=str(reference_id),
                     storage_key=f"reference-images/{reference_id}.jpg",
                     metadata={"owner": owner, "license": "4"}, places=places)


REFERENCES = {
    1: flickr(1, KOUTOUBIA, "auteur-a"),
    2: flickr(2, NORTH_20_M, "auteur-b"),
    3: flickr(3, (31.621465, -7.999988), "auteur-c", places=(KOUTOUBIA_PLACE,)),
}


class FakeEngine:
    """Doublure du moteur : renvoie des résultats FAISS fixés à l'avance."""

    size = 3

    def __init__(self, results):
        self.results = results

    def embed(self, image):
        return "vecteur"

    def nearest(self, vector, top_k):
        return self.results[:top_k]

    def near_duplicates(self, reference_ids, threshold):
        return []


def find_candidates(results):
    return [replace(REFERENCES[i], score=score) for i, score in results if i in REFERENCES]


def database_ok():
    return {"ok": True, "detail": None}


def client_for(engine="default", find=find_candidates, settings=None, reason=None):
    if engine == "default":
        engine = FakeEngine([(1, 0.72), (2, 0.70)])
    services = Services(engine, find, lambda key: f"https://s3.example/{key}", reason,
                        database_check=database_ok)
    return TestClient(create_app(services, settings or Settings()))


def photo_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (64, 48), "orange").save(buffer, "JPEG")
    return buffer.getvalue()


def post_photo(client, data=None, language=None):
    files = {"image": ("photo.jpg", data or photo_bytes(), "image/jpeg")}
    headers = {"Accept-Language": language} if language else {}
    return client.post("/recognitions", files=files, headers=headers)


def test_health_reports_readiness_and_checks():
    with client_for() as client:
        body = client.get("/health").json()

    assert body["ready"] is True
    assert body["indexedReferences"] == 3
    assert body["reason"] is None
    assert body["checks"]["database"] == {"ok": True, "detail": None}


def test_health_is_not_ready_when_the_database_is_down():
    services = Services(FakeEngine([]), find_candidates,
                        database_check=lambda: {"ok": False, "detail": "PostgreSQL injoignable"})
    with TestClient(create_app(services, Settings())) as client:
        body = client.get("/health").json()

    assert body["ready"] is False
    assert body["reason"] == "PostgreSQL injoignable"


def test_two_independent_authors_give_a_high_confidence_estimated_area():
    with client_for() as client:
        body = post_photo(client).json()

    assert body["status"] == "MATCH_FOUND"
    assert body["confidence"] == "HIGH"
    assert body["visualConfidence"] == "HIGH"
    assert body["locationConfidence"] == "HIGH"
    assert "place" not in body
    assert body["estimatedCameraLocation"]["radiusMeters"] >= 100
    assert body["referenceImage"]["url"] == "https://s3.example/reference-images/1.jpg"
    assert "debug" not in body


def test_identified_place_uses_verified_coordinates_and_the_app_language():
    engine = FakeEngine([(3, 0.66)])
    with client_for(engine=engine) as client:
        body = post_photo(client, language="fr-FR,fr;q=0.9").json()

    assert body["status"] == "MATCH_FOUND"
    assert body["place"] == {
        "id": "osm:way/42",
        "name": "Mosquée Koutoubia",
        "category": "mosque",
        "location": {"latitude": 31.62367, "longitude": -7.99372},
        "source": "openstreetmap",
        "attribution": "© OpenStreetMap contributors (ODbL)",
    }
    assert body["location"] == body["place"]["location"]
    assert body["placeConfidence"] == "MEDIUM"
    assert body["confidence"] == "MEDIUM"


def test_single_author_without_place_stays_a_medium_estimated_area():
    with client_for(engine=FakeEngine([(1, 0.72)])) as client:
        body = post_photo(client).json()

    assert body["status"] == "MATCH_FOUND"
    assert body["locationConfidence"] == "MEDIUM"
    assert body["confidence"] == "MEDIUM"


def test_unreadable_file_is_an_invalid_image():
    with client_for() as client:
        response = post_photo(client, b"not an image")

    assert response.status_code == 200
    assert response.json() == {"status": "INVALID_IMAGE"}


def test_too_large_file_is_rejected():
    with client_for(settings=Settings(max_upload_bytes=100)) as client:
        response = post_photo(client)

    assert response.status_code == 413
    assert response.json()["code"] == "IMAGE_TOO_LARGE"


def test_missing_engine_answers_503():
    with client_for(engine=None, reason="Index FAISS introuvable") as client:
        assert client.get("/health").json()["ready"] is False
        response = post_photo(client)

    assert response.status_code == 503
    assert response.json() == {"code": "SERVICE_UNAVAILABLE", "detail": "Index FAISS introuvable"}


def test_database_down_answers_503():
    def broken(results):
        raise ReferencesUnavailable("connection refused")

    with client_for(find=broken) as client:
        response = post_photo(client)

    assert response.status_code == 503
    assert response.json()["code"] == "SERVICE_UNAVAILABLE"


def test_s3_failure_keeps_the_result_without_reference_image():
    services = Services(FakeEngine([(1, 0.72), (2, 0.70)]), find_candidates, lambda key: None,
                        database_check=database_ok)
    with TestClient(create_app(services, Settings())) as client:
        body = post_photo(client).json()

    assert body["status"] == "MATCH_FOUND"
    assert "referenceImage" not in body


def test_missing_image_field_is_rejected():
    with client_for() as client:
        assert client.post("/recognitions").status_code == 422


def test_debug_mode_lists_candidates():
    with client_for(settings=Settings(debug=True)) as client:
        body = post_photo(client).json()

    assert [c["id"] for c in body["debug"]["candidates"]] == [1, 2]


def test_recognition_logs_steps_sources_and_decision(caplog):
    with caplog.at_level(logging.INFO, logger="vpr"), client_for() as client:
        post_photo(client)

    text = caplog.text
    assert "photo reçue de testclient" in text
    assert ("1. réf 1 | score 0.7200 | 31.623670, -7.993720 | flickr:owner:auteur-a"
            " | 0 m du 1er") in text
    assert "sources : 2 source(s), 2 de provenance connue" in text
    assert "décision : MATCH_FOUND, confiance HIGH" in text
    assert "position HIGH : 2 source(s) indépendante(s)" in text
    assert "image de référence : reference-images/1.jpg" in text
    assert "https://s3.example" not in text  # jamais d'URL signée dans les logs
    assert re.search(
        r"temps : prétraitement \d+ ms \| MegaLoc \d+ ms \| FAISS \d+ ms"
        r" \| PostgreSQL \d+ ms \| total \d+ ms",
        text,
    )


def test_production_logs_keep_the_decision_but_not_the_candidates(caplog):
    with caplog.at_level(logging.INFO, logger="vpr"), \
            client_for(settings=Settings(environment="production")) as client:
        post_photo(client)

    assert "décision : MATCH_FOUND" in caplog.text
    assert "meilleurs résultats FAISS" not in caplog.text


def test_faiss_ids_missing_from_postgresql_answer_503(caplog):
    engine = FakeEngine([(99, 0.80)])
    with caplog.at_level(logging.INFO, logger="vpr"), client_for(engine=engine) as client:
        response = post_photo(client)

    assert response.status_code == 503
    assert response.json()["detail"] == "Index FAISS et PostgreSQL désynchronisés"
    assert "1. réf 99 | score 0.8000 | ABSENTE de reference_images" in caplog.text
