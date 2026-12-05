"""Moteur de décision : sources indépendantes, positions douteuses, lieux du catalogue."""
import pytest

from candidates import Candidate, PlaceLink
from config import ConfigError, Rules
from decision import Match, NoMatch, Partial, decide
from geo import distance_m

RULES = Rules()

# Coordonnées de test (approximatives, pour les distances entre lieux)
KOUTOUBIA = (31.623670, -7.993720)
JEMAA_EL_FNA = (31.625800, -7.989100)   # environ 500 m de la Koutoubia
MENARA = (31.613500, -8.021500)         # environ 2,9 km de la Koutoubia

KOUTOUBIA_PLACE = PlaceLink(1, "Koutoubia", "mosque", *KOUTOUBIA, external_id="way/1",
                            names={"fr": "Mosquée Koutoubia"})
MENARA_PLACE = PlaceLink(2, "Ménara", "garden", *MENARA, external_id="way/2")


def flickr(reference_id, score, point, owner, same_spot=1, places=()):
    return Candidate(reference_id, score, *point, source="flickr",
                     metadata={"owner": owner}, same_spot_count=same_spot, places=places)


def mapillary(reference_id, score, point, sequence=None):
    metadata = {"sequence": sequence} if sequence else None
    return Candidate(reference_id, score, *point, source="mapillary", metadata=metadata)


def north_of(point, meters):
    return round(point[0] + meters / 111_320, 6), point[1]


def link(place, status="auto", confidence="MEDIUM"):
    return PlaceLink(place.place_id, place.name, place.category, place.latitude, place.longitude,
                     external_id=place.external_id, status=status, confidence=confidence)


# Résultats FAISS réellement observés : une Koutoubia reconnue, mais à 650 m de sa position
def observed_koutoubia_scan(places=()):
    owner_point = (31.621465, -7.999988)  # géotag posé sur trois photos du même auteur
    return [
        flickr(31878, 0.6374, owner_point, "22662305@N04", same_spot=3, places=places),
        flickr(31879, 0.5625, owner_point, "22662305@N04", same_spot=3, places=places),
        flickr(29601, 0.4634, (31.63, -8.0), "11111111@N01"),
        flickr(31881, 0.4480, owner_point, "22662305@N04", same_spot=3, places=places),
        flickr(33090, 0.4364, (31.625402, -7.993959), "33333333@N03"),
    ]


def test_no_candidate_means_no_match():
    assert decide([], RULES) == NoMatch()


def test_best_score_below_threshold_means_no_match():
    assert decide([mapillary(1, 0.30, KOUTOUBIA)], RULES) == NoMatch(0.30)


def test_observed_bug_one_author_no_longer_gives_a_confident_position():
    decision = decide(observed_koutoubia_scan(), RULES)

    assert isinstance(decision, Partial)
    assert decision.visual == "HIGH"
    assert decision.location.confidence == "LOW"
    assert decision.location.area is None
    assert "géotag identique sur 3 photos" in decision.location.reason


def test_observed_bug_with_catalogue_points_to_the_verified_place():
    decision = decide(observed_koutoubia_scan(places=(link(KOUTOUBIA_PLACE),)), RULES)

    assert isinstance(decision, Match)
    assert decision.place.link.name == "Koutoubia"
    assert decision.place.voters == 1
    assert decision.place.confidence == "MEDIUM"
    assert decision.confidence == "MEDIUM"
    assert decision.destination == KOUTOUBIA
    assert decision.reference.reference_id == 31878


def test_photos_of_one_author_count_as_a_single_confirmation():
    decision = decide([
        flickr(1, 0.72, KOUTOUBIA, "auteur-a"),
        flickr(2, 0.70, north_of(KOUTOUBIA, 20), "auteur-a"),
        flickr(3, 0.69, north_of(KOUTOUBIA, 40), "auteur-a"),
    ], RULES)

    assert isinstance(decision, Match)
    assert decision.location.support == 1
    assert decision.location.confidence == "MEDIUM"
    assert decision.confidence == "MEDIUM"


def test_independent_authors_agreeing_give_a_high_location_confidence():
    decision = decide([
        flickr(1, 0.72, KOUTOUBIA, "auteur-a"),
        flickr(2, 0.66, north_of(KOUTOUBIA, 40), "auteur-b"),
        mapillary(3, 0.50, MENARA),  # loin, mais nettement moins ressemblante
    ], RULES)

    assert isinstance(decision, Match)
    assert decision.location.confidence == "HIGH"
    assert decision.confidence == "HIGH"
    assert decision.place.link is None
    lat, lon = decision.destination
    assert distance_m(lat, lon, *KOUTOUBIA) < 40
    assert decision.location.area.radius_m >= RULES.place_radius_m


def test_frames_of_one_mapillary_sequence_are_not_independent():
    same_walk = decide([
        mapillary(1, 0.70, KOUTOUBIA, sequence="s1"),
        mapillary(2, 0.68, north_of(KOUTOUBIA, 10), sequence="s1"),
    ], RULES)
    two_walks = decide([
        mapillary(1, 0.70, KOUTOUBIA, sequence="s1"),
        mapillary(2, 0.68, north_of(KOUTOUBIA, 10), sequence="s2"),
    ], RULES)

    assert same_walk.location.confidence == "MEDIUM"
    assert two_walks.location.confidence == "HIGH"


def test_missing_provenance_never_creates_extra_confirmations():
    decision = decide([
        mapillary(1, 0.70, KOUTOUBIA),
        mapillary(2, 0.68, north_of(KOUTOUBIA, 10)),
        mapillary(3, 0.66, north_of(KOUTOUBIA, 20)),
    ], RULES)

    assert decision.location.support == 1
    assert decision.location.confidence == "MEDIUM"


def test_near_duplicates_from_two_accounts_are_one_source():
    candidates = [flickr(1, 0.72, KOUTOUBIA, "auteur-a"), flickr(2, 0.71, KOUTOUBIA, "auteur-b")]

    decision = decide(candidates, RULES, near_duplicates=[(1, 2)])

    assert decision.location.support == 1
    assert len(decision.sources) == 1


def test_rounded_coordinates_cannot_place_the_photo():
    decision = decide([flickr(1, 0.80, (31.63, -8.0), "auteur-a")], RULES)

    assert isinstance(decision, Partial)
    assert decision.location.reason == "position inconnue : coordonnées arrondies"


def test_high_visual_score_alone_never_guarantees_the_position():
    decision = decide([flickr(1, 0.95, KOUTOUBIA, "auteur-a", same_spot=12)], RULES)

    assert decision.visual == "HIGH"
    assert isinstance(decision, Partial)


def test_validated_link_and_high_score_identify_the_place_with_high_confidence():
    validated = link(KOUTOUBIA_PLACE, status="validated")
    decision = decide([flickr(1, 0.70, north_of(KOUTOUBIA, 300), "auteur-a", places=(validated,))],
                      RULES)

    assert isinstance(decision, Match)
    assert decision.place.confidence == "HIGH"
    assert decision.destination == KOUTOUBIA


def test_low_confidence_or_rejected_links_never_name_a_place():
    uncertain = link(KOUTOUBIA_PLACE, confidence="LOW")
    rejected = link(KOUTOUBIA_PLACE, status="rejected")
    decision = decide([
        flickr(1, 0.70, KOUTOUBIA, "auteur-a", places=(uncertain,)),
        flickr(2, 0.69, north_of(KOUTOUBIA, 30), "auteur-b", places=(rejected,)),
    ], RULES)

    assert decision.place.link is None
    assert decision.place.reason == "aucune référence associée à un lieu du catalogue"


def test_two_places_with_close_scores_stay_unnamed():
    decision = decide([
        flickr(1, 0.70, KOUTOUBIA, "auteur-a", places=(link(KOUTOUBIA_PLACE),)),
        flickr(2, 0.68, MENARA, "auteur-b", places=(link(MENARA_PLACE),)),
    ], RULES)

    assert decision.place.link is None
    assert decision.place.reason.startswith("lieux concurrents")
    assert isinstance(decision, Partial)


def test_better_match_far_from_the_place_contradicts_it():
    decision = decide([
        flickr(1, 0.71, MENARA, "auteur-a"),
        flickr(2, 0.69, north_of(KOUTOUBIA, 50), "auteur-b", places=(link(KOUTOUBIA_PLACE),)),
    ], RULES)

    assert decision.place.link is None
    assert "contredit" in decision.place.reason


def test_close_rival_elsewhere_gives_a_probable_area():
    decision = decide([
        flickr(1, 0.62, KOUTOUBIA, "auteur-a"),
        flickr(2, 0.60, JEMAA_EL_FNA, "auteur-b"),
    ], RULES)

    assert isinstance(decision, Partial)
    area = decision.location.area
    assert decision.location.rivals == 1
    assert area.radius_m <= RULES.max_area_radius_m
    for point in (KOUTOUBIA, JEMAA_EL_FNA):
        assert distance_m(area.latitude, area.longitude, *point) <= area.radius_m


def test_rivals_too_far_apart_give_no_area():
    decision = decide([
        flickr(1, 0.62, KOUTOUBIA, "auteur-a"),
        flickr(2, 0.61, MENARA, "auteur-b"),
    ], RULES)

    assert isinstance(decision, Partial)
    assert decision.location.area is None


def test_weak_resemblance_is_only_a_probable_area():
    decision = decide([
        flickr(1, 0.40, KOUTOUBIA, "auteur-a"),
        flickr(2, 0.39, north_of(KOUTOUBIA, 30), "auteur-b"),
    ], RULES)

    assert isinstance(decision, Partial)
    assert decision.visual == "LOW"
    assert decision.location.area is not None


def test_rules_must_stay_consistent():
    with pytest.raises(ConfigError):
        Rules(no_match_score=0.6, medium_score=0.5)
    with pytest.raises(ConfigError):
        Rules(max_place_distance_m=50)
