import pytest

from config import Rules
from decision import Candidate, Match, NoMatch, Partial, decide
from geo import distance_m

RULES = Rules()
KOUTOUBIA = (31.6237, -7.9933)
JEMAA_EL_FNA = (31.6258, -7.9891)  # environ 460 m de la Koutoubia
MENARA = (31.6135, -8.0215)        # environ 2,9 km de la Koutoubia


def candidate(reference_id, score, point):
    return Candidate(reference_id, score, *point)


def north_of(point, meters):
    return point[0] + meters / 111_320, point[1]


def test_no_candidate_means_no_match():
    assert decide([], RULES) == NoMatch()


def test_best_score_below_threshold_means_no_match():
    assert decide([candidate(1, 0.30, KOUTOUBIA)], RULES) == NoMatch()


def test_agreeing_references_give_a_confident_match():
    decision = decide([
        candidate(3, 0.50, MENARA),  # loin, mais nettement moins ressemblante
        candidate(2, 0.70, north_of(KOUTOUBIA, 30)),
        candidate(1, 0.72, KOUTOUBIA),
    ], RULES)

    assert isinstance(decision, Match)
    assert decision.confidence == "HIGH"
    assert decision.best.reference_id == 1
    assert decision.support == 2
    assert distance_m(decision.latitude, decision.longitude, *KOUTOUBIA) < 30


def test_single_supporting_reference_caps_confidence_at_medium():
    decision = decide([candidate(1, 0.80, KOUTOUBIA)], RULES)

    assert isinstance(decision, Match)
    assert decision.confidence == "MEDIUM"


def test_weak_score_gives_low_confidence():
    decision = decide([candidate(1, 0.40, KOUTOUBIA)], RULES)

    assert isinstance(decision, Match)
    assert decision.confidence == "LOW"


def test_close_rival_elsewhere_gives_a_probable_area():
    decision = decide([
        candidate(1, 0.62, KOUTOUBIA),
        candidate(2, 0.60, JEMAA_EL_FNA),
    ], RULES)

    assert isinstance(decision, Partial)
    assert decision.rivals == 1
    assert decision.radius_m <= RULES.max_area_radius_m
    for point in (KOUTOUBIA, JEMAA_EL_FNA):
        assert distance_m(*decision.center, *point) <= decision.radius_m


def test_rivals_too_far_apart_give_no_area():
    decision = decide([
        candidate(1, 0.62, KOUTOUBIA),
        candidate(2, 0.61, MENARA),
    ], RULES)

    assert decision == Partial(rivals=1)


def test_rules_must_stay_ordered():
    with pytest.raises(ValueError):
        Rules(no_match_score=0.6, medium_score=0.5)
