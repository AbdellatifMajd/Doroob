from decision import Candidate, Match, NoMatch, Partial
from responses import debug_payload, reference_image, to_payload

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


def presign(storage_key):
    return f"https://s3.example/{storage_key}?signature=abc"


def test_match_payload_follows_the_mobile_contract():
    payload = to_payload(Match(*KOUTOUBIA, "HIGH", MAPILLARY), presign)

    assert payload == {
        "status": "MATCH_FOUND",
        "location": {"latitude": 31.6237, "longitude": -7.9933},
        "confidence": "HIGH",
        "referenceImage": {
            "url": "https://s3.example/reference-images/1.jpg?signature=abc",
            "source": "mapillary",
            "license": "CC BY-SA 4.0",
            "pageUrl": "https://www.mapillary.com/app/?pKey=123",
        },
    }


def test_flickr_credits_use_the_photo_licence_and_page():
    image = reference_image(FLICKR, presign)

    assert image["license"] == "CC BY 2.0"
    assert image["pageUrl"] == "https://www.flickr.com/photos/owner/9"


def test_no_reference_image_without_s3():
    assert reference_image(MAPILLARY, None) is None
    assert reference_image(MAPILLARY, lambda key: None) is None
    assert "referenceImage" not in to_payload(Match(*KOUTOUBIA, "LOW", MAPILLARY), None)


def test_partial_and_no_match_payloads():
    assert to_payload(Partial(center=(31.62, -7.99), radius_m=250), presign) == {
        "status": "PARTIAL_MATCH",
        "area": {"center": {"latitude": 31.62, "longitude": -7.99}, "radiusMeters": 250},
    }
    assert to_payload(Partial(), presign) == {"status": "PARTIAL_MATCH"}
    assert to_payload(NoMatch(), presign) == {"status": "NO_MATCH"}


def test_debug_lists_candidates_with_their_distance():
    debug = debug_payload([MAPILLARY], Match(*KOUTOUBIA, "MEDIUM", MAPILLARY))

    assert debug == {"candidates": [{"id": 1, "score": 0.7, "distanceMeters": 0}]}
