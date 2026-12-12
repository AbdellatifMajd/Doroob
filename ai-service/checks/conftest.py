import pytest
from fastapi.testclient import TestClient

from app.main import app, get_trip_store
from app.trip_store import TripStore


@pytest.fixture
def trip_store(tmp_path):
    return TripStore(tmp_path / "trips")


@pytest.fixture
def client(trip_store):
    # Les tests écrivent dans un dossier temporaire, jamais dans data/trips.
    app.dependency_overrides[get_trip_store] = lambda: trip_store
    yield TestClient(app)
    app.dependency_overrides.clear()
