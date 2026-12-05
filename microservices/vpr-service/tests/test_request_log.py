import logging
import re
from dataclasses import replace

from config import Rules
from decision import Candidate, Match, NoMatch, Partial
from request_log import RequestLog, describe_result, explain

RULES = Rules()
KOUTOUBIA = Candidate(1, 0.72, 31.6237, -7.9933, source="mapillary")


def test_explains_no_match_with_the_threshold():
    weak = replace(KOUTOUBIA, score=0.31)

    assert explain(NoMatch(), [weak], RULES) == "NO_MATCH, meilleur score 0.3100 < seuil 0.35"


def test_explains_no_match_without_candidates():
    assert explain(NoMatch(), [], RULES) == "NO_MATCH, aucune référence retrouvée"


def test_explains_a_match_with_its_support():
    text = explain(Match(31.6237, -7.9933, "HIGH", KOUTOUBIA, support=3), [KOUTOUBIA], RULES)

    assert text.startswith("MATCH_FOUND, confiance HIGH, position 31.623700, -7.993300")
    assert "meilleur score 0.7200, 3 réf. à moins de 100 m" in text


def test_explains_a_partial_match_without_area():
    text = explain(Partial(rivals=2), [KOUTOUBIA], RULES)

    assert text.startswith("PARTIAL_MATCH sans zone (plus de 500 m)")
    assert "2 autre(s) réf. à moins de 0.05 du meilleur score" in text


def test_describes_a_result_missing_from_postgresql():
    line = describe_result(4, 99, 0.59, None, KOUTOUBIA)

    assert line == "4. réf 99 | score 0.5900 | ABSENTE de reference_images"


def test_describes_a_result_with_its_distance_to_the_best():
    north = Candidate(2, 0.70, 31.6246, -7.9933, source="flickr")  # 100 m au nord

    line = describe_result(2, 2, 0.70, north, KOUTOUBIA)

    assert line == "2. réf 2 | score 0.7000 | 31.624600, -7.993300 | flickr | 100 m du meilleur"


def test_timings_list_each_step_then_the_total(caplog):
    with caplog.at_level(logging.INFO, logger="vpr"):
        log = RequestLog("192.168.1.42")
        with log.step("MegaLoc"):
            pass
        log.timings()

    assert f"[{log.id}] photo reçue de 192.168.1.42" in caplog.text
    assert re.search(rf"\[{log.id}\] temps : MegaLoc \d+ ms \| total \d+ ms", caplog.text)
