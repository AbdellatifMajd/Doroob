import json
from datetime import date, timedelta

TRIP = {
    "departure_date": "2027-05-15",
    "return_date": "2027-05-22",
    "travelers": {"adults": 2, "children": 1},
    "budget": {"amount": 1500, "currency": "EUR"},
}


def answers_payload(trip_id=None) -> dict:
    body = {
        "answers": {"3": {"selected": [11], "custom": ["Villas de luxe"]}},
    }
    if trip_id is not None:
        body["trip_id"] = trip_id
    return body


def read_trip_file(trip_store, trip_id) -> dict:
    return json.loads(trip_store.path_for(trip_id).read_text(encoding="utf-8"))


def test_trip_details_are_saved_in_a_file(client, trip_store):
    response = client.post("/trips", json=TRIP)

    assert response.status_code == 201
    trip = response.json()
    assert trip["trip_details"] == {
        "departure_date": "2027-05-15",
        "return_date": "2027-05-22",
        "duration": {"days": 8, "nights": 7},
        "travelers": {"adults": 2, "children": 1},
        "budget": {"amount": 1500, "currency": "EUR"},
    }
    assert trip["traveler_profile"] is None
    assert read_trip_file(trip_store, trip["trip_id"]) == trip


def test_profile_is_added_to_the_same_trip_file(client, trip_store):
    trip_id = client.post("/trips", json=TRIP).json()["trip_id"]

    response = client.post("/travel-profile", json=answers_payload(trip_id))

    assert response.status_code == 200
    saved = read_trip_file(trip_store, trip_id)
    assert saved["trip_details"]["budget"] == {"amount": 1500, "currency": "EUR"}
    assert saved["traveler_profile"] == response.json()
    assert [r["title"] for r in saved["traveler_profile"]["restrictions"]] == ["Hostels and shared dorms", "Villas de luxe"]
    assert saved["traveler_profile"]["tags"] == ["shared-rooms", "lack-of-privacy", "low-budget"]


def test_redoing_the_questionnaire_replaces_the_profile(client, trip_store):
    trip_id = client.post("/trips", json=TRIP).json()["trip_id"]
    client.post("/travel-profile", json=answers_payload(trip_id))

    client.post("/travel-profile", json={"trip_id": trip_id, "answers": {}})

    assert read_trip_file(trip_store, trip_id)["traveler_profile"]["restrictions"] == []


def test_profile_without_trip_id_is_returned_but_not_saved(client, trip_store):
    assert client.post("/travel-profile", json=answers_payload()).status_code == 200
    assert not trip_store.directory.exists()


def test_unknown_trip_is_rejected(client):
    response = client.post("/travel-profile", json=answers_payload("00000000-0000-4000-8000-000000000000"))

    assert response.status_code == 404


def test_invalid_trip_id_is_rejected(client):
    assert client.post("/travel-profile", json=answers_payload("../../secret")).status_code == 422


def test_invalid_trip_details_are_rejected(client):
    def post(**changes):
        return client.post("/trips", json={**TRIP, **changes}).status_code

    assert post(return_date="2027-05-14") == 422                              # retour avant départ
    assert post(travelers={"adults": 0, "children": 0}) == 422
    assert post(budget={"amount": 0, "currency": "EUR"}) == 422
    assert post(budget={"amount": 100, "currency": "GBP"}) == 422
    assert post(departure_date="15/05/2027") == 422


def test_same_day_trip_lasts_one_day(client):
    today = date.today().isoformat()
    trip = client.post("/trips", json={**TRIP, "departure_date": today, "return_date": today}).json()

    assert trip["trip_details"]["duration"] == {"days": 1, "nights": 0}
