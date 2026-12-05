"""Tests de l'API avec des doublures : ni MegaLoc, ni PostgreSQL, ni S3 ne sont nécessaires."""
import logging
import re
from dataclasses import replace
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from config import Settings
from decision import Candidate
from main import Services, create_app
from references import ReferencesUnavailable

KOUTOUBIA = (31.6237, -7.9933)

REFERENCES = {
    1: Candidate(1, 0, *KOUTOUBIA, source="mapillary", external_id="111",
                 storage_key="reference-images/1.jpg"),
    2: Candidate(2, 0, KOUTOUBIA[0] + 0.0002, KOUTOUBIA[1], source="flickr",
                 external_id="222", storage_key="reference-images/2.jpg"),
}


class FakeEngine:
    size = 2

    def __init__(self, results):
        self.results = results

    def embed(self, image):
        return "vecteur"

    def nearest(self, vector, top_k):
        return self.results[:top_k]


def find_candidates(results):
    return [replace(REFERENCES[i], score=score) for i, score in results if i in REFERENCES]


def client_for(engine="default", find=find_candidates, settings=None, reason=None):
    if engine == "default":
        engine = FakeEngine([(1, 0.72), (2, 0.70)])
    services = Services(engine, find, lambda key: f"https://s3.example/{key}", reason)
    return TestClient(create_app(services, settings or Settings()))


def photo_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (64, 48), "orange").save(buffer, "JPEG")
    return buffer.getvalue()


def post_photo(client, data=None):
    files = {"image": ("photo.jpg", data or photo_bytes(), "image/jpeg")}
    return client.post("/recognitions", files=files)


def test_health_reports_readiness():
    with client_for() as client:
        assert client.get("/health").json() == {
            "status": "ok",
            "service": "vpr",
            "ready": True,
            "indexedReferences": 2,
            "reason": None,
        }


def test_recognition_returns_a_match():
    with client_for() as client:
        response = post_photo(client)

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "MATCH_FOUND"
    assert body["confidence"] == "HIGH"
    assert body["referenceImage"]["url"] == "https://s3.example/reference-images/1.jpg"
    assert "debug" not in body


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


def test_missing_image_field_is_rejected():
    with client_for() as client:
        assert client.post("/recognitions").status_code == 422


def test_debug_mode_lists_candidates():
    with client_for(settings=Settings(debug=True)) as client:
        body = post_photo(client).json()

    assert [c["id"] for c in body["debug"]["candidates"]] == [1, 2]


def test_recognition_logs_steps_top_results_and_decision(caplog):
    with caplog.at_level(logging.INFO, logger="vpr"), client_for() as client:
        post_photo(client)

    text = caplog.text
    assert "photo reçue de testclient" in text
    assert "1. réf 1 | score 0.7200 | 31.623700, -7.993300 | mapillary | 0 m du meilleur" in text
    assert "décision : MATCH_FOUND, confiance HIGH" in text
    assert "image de référence : reference-images/1.jpg" in text
    assert re.search(
        r"temps : prétraitement \d+ ms \| MegaLoc \d+ ms \| FAISS \d+ ms"
        r" \| PostgreSQL \d+ ms \| total \d+ ms",
        text,
    )


def test_faiss_ids_missing_from_postgresql_answer_503(caplog):
    engine = FakeEngine([(99, 0.80)])
    with caplog.at_level(logging.INFO, logger="vpr"), client_for(engine=engine) as client:
        response = post_photo(client)

    assert response.status_code == 503
    assert response.json()["detail"] == "Index FAISS et PostgreSQL désynchronisés"
    assert "1. réf 99 | score 0.8000 | ABSENTE de reference_images" in caplog.text
