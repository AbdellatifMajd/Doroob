from candidates import Candidate, PlaceLink
from decision import Area, Location, Match, NoMatch, Partial, PlaceMatch
from responses import debug_payload, preferred_language, reference_image, to_payload

KOUTOUBIA = (31.6237, -7.9933)

MAPILLARY = Candidate(
    1, 0.7, *KOUTOUBIA,
    source="mapillary", external_id="123", storage_key="reference-images/1.jpg",
)
FLICKR = Candidate(
    2, 0.7, *KOUTOUBIA,
    source="flickr", external_id="9", storage_key="reference-images/2.jpg",
    metadata={"license": "4", "source_url": "https://www.flickr.com/photos/owner/9"},
)
PLACE = PlaceLink(5, "Koutoubia", "mosque", 31.62367, -7.99372, external_id="way/42",
                  names={"fr": "Mosquée Koutoubia"})
AREA = Area(31.6238, -7.9934, 100)


def presign(storage_key):
    return f"https://s3.example/{storage_key}?signature=abc"


CONFIRMED = Location("HIGH", AREA, support=2)


def match(place=None, location=CONFIRMED):
    place_match = PlaceMatch(place, "MEDIUM", 1, MAPILLARY) if place else PlaceMatch()
    return Match("HIGH", location, place_match, MAPILLARY)


def test_match_without_place_points_to_the_estimated_camera_area():
    payload = to_payload(match(), presign)

    assert payload == {
        "status": "MATCH_FOUND",
        "confidence": "HIGH",
        "visualConfidence": "HIGH",
        "locationConfidence": "HIGH",
        "location": {"latitude": 31.6238, "longitude": -7.9934},
        "estimatedCameraLocation": {
            "center": {"latitude": 31.6238, "longitude": -7.9934}, "radiusMeters": 100,
        },
        "referenceImage": {
            "url": "https://s3.example/reference-images/1.jpg?signature=abc",
            "source": "mapillary",
            "license": "CC BY-SA 4.0",
            "pageUrl": "https://www.mapillary.com/app/?pKey=123",
        },
    }


def test_match_with_place_points_to_the_verified_place_in_the_app_language():
    payload = to_payload(match(PLACE, Location("LOW", reason="géotags douteux")), presign, "fr")

    assert payload["location"] == {"latitude": 31.62367, "longitude": -7.99372}
    assert payload["place"]["name"] == "Mosquée Koutoubia"
    assert payload["place"]["id"] == "osm:way/42"
    assert payload["placeConfidence"] == "MEDIUM"
    assert payload["confidence"] == "MEDIUM"
    assert payload["locationConfidence"] == "LOW"
    assert "estimatedCameraLocation" not in payload


def test_place_name_falls_back_to_its_main_name():
    payload = to_payload(match(PLACE), presign, "it")

    assert payload["place"]["name"] == "Koutoubia"


def test_flickr_credits_use_the_photo_licence_and_page():
    image = reference_image(FLICKR, presign)

    assert image["license"] == "CC BY 2.0"
    assert image["pageUrl"] == "https://www.flickr.com/photos/owner/9"


def test_no_reference_image_without_s3():
    assert reference_image(MAPILLARY, None) is None
    assert reference_image(MAPILLARY, lambda key: None) is None
    assert "referenceImage" not in to_payload(match(), None)


def test_partial_payload_keeps_the_old_area_name_for_older_apps():
    partial = Partial("HIGH", Location("LOW", Area(31.62, -7.99, 250), rivals=1), PlaceMatch(),
                      MAPILLARY)
    area = {"center": {"latitude": 31.62, "longitude": -7.99}, "radiusMeters": 250}

    assert to_payload(partial, presign) == {
        "status": "PARTIAL_MATCH",
        "visualConfidence": "HIGH",
        "locationConfidence": "LOW",
        "probableArea": area,
        "area": area,
    }


def test_partial_without_area_and_no_match_payloads():
    partial = Partial("MEDIUM", Location("LOW"), PlaceMatch(), MAPILLARY)

    assert to_payload(partial, presign) == {
        "status": "PARTIAL_MATCH", "visualConfidence": "MEDIUM", "locationConfidence": "LOW",
    }
    assert to_payload(NoMatch(), presign) == {"status": "NO_MATCH"}


def test_preferred_language_reads_the_accept_language_header():
    assert preferred_language("fr-FR,fr;q=0.9,en;q=0.8") == "fr"
    assert preferred_language("es") == "es"
    assert preferred_language(None) == "en"


def test_debug_lists_candidates_with_their_distance_to_the_destination():
    debug = debug_payload([MAPILLARY], match(PLACE))

    assert debug == {"candidates": [
        {"id": 1, "score": 0.7, "distanceMeters": 40, "places": []},
    ]}
