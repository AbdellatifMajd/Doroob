import logging
import re

from candidates import Candidate, PlaceLink
from config import Rules
from decision import NoMatch, decide
from evidence import group_sources
from request_log import RequestLog, describe_result, describe_sources, explain

RULES = Rules()
KOUTOUBIA = (31.623670, -7.993720)
PLACE = PlaceLink(5, "Koutoubia", "mosque", *KOUTOUBIA)


def flickr(reference_id, score, point, owner, same_spot=1, places=()):
    return Candidate(reference_id, score, *point, source="flickr", metadata={"owner": owner},
                     same_spot_count=same_spot, places=places)


def test_explains_no_match_with_the_threshold():
    assert explain(NoMatch(0.31), RULES) == "NO_MATCH, meilleur score 0.3100 < seuil 0.35"


def test_explains_no_match_without_candidates():
    assert explain(NoMatch(), RULES) == "NO_MATCH, aucune référence retrouvée"


def test_explains_a_match_on_a_verified_place():
    decision = decide([flickr(1, 0.64, (31.621465, -7.999988), "a", 3, (PLACE,))], RULES)

    text = explain(decision, RULES)

    assert text.startswith("MATCH_FOUND, confiance MEDIUM | ressemblance HIGH (0.6400)")
    assert "lieu MEDIUM : Koutoubia (title_match), 1 source(s) indépendante(s)" in text
    assert "position LOW : position inconnue : géotag identique sur 3 photos" in text
    assert "carte : lieu vérifié 31.623670, -7.993720" in text


def test_explains_a_partial_match_without_area():
    decision = decide([flickr(1, 0.62, KOUTOUBIA, "a"), flickr(2, 0.61, (31.6135, -8.0215), "b")],
                      RULES)

    text = explain(decision, RULES)

    assert text.startswith("PARTIAL_MATCH | ressemblance HIGH (0.6200)")
    assert ("position LOW : 1 source(s) aussi ressemblante(s) à plus de 100 m,"
            " zone trop grande") in text


def test_describes_a_result_missing_from_postgresql():
    best = flickr(1, 0.72, KOUTOUBIA, "a")

    assert describe_result(4, 99, 0.59, None, best) == (
        "4. réf 99 | score 0.5900 | ABSENTE de reference_images"
    )


def test_describes_provenance_shared_geotag_and_places():
    best = flickr(1, 0.72, KOUTOUBIA, "a")
    north = flickr(2, 0.70, (31.624570, -7.993720), "b", same_spot=4, places=(PLACE,))

    line = describe_result(2, 2, 0.70, north, best)

    assert line == (
        "2. réf 2 | score 0.7000 | 31.624570, -7.993720 | flickr:owner:b | 100 m du 1er"
        " | géotag partagé x4 | lieux : Koutoubia (title_match, MEDIUM, auto)"
    )


def test_describes_sources_and_why_a_position_is_doubtful():
    sources = group_sources([
        flickr(1, 0.64, KOUTOUBIA, "a", same_spot=3),
        flickr(2, 0.56, KOUTOUBIA, "a", same_spot=3),
        Candidate(3, 0.46, 31.63, -8.0, source="mapillary"),
    ], [], RULES.min_coordinate_decimals)

    assert describe_sources(tuple(sources)) == (
        "2 source(s), 1 de provenance connue : flickr:owner:a x2 (0.6400)"
        " [géotag identique sur 3 photos du même auteur] ; ref:3 x1 (0.4600)"
        " [coordonnées arrondies]"
    )


def test_timings_list_each_step_then_the_total(caplog):
    with caplog.at_level(logging.INFO, logger="vpr"):
        log = RequestLog("192.168.1.42")
        with log.step("MegaLoc"):
            pass
        log.timings()

    assert f"[{log.id}] photo reçue de 192.168.1.42" in caplog.text
    assert re.search(rf"\[{log.id}\] temps : MegaLoc \d+ ms \| total \d+ ms", caplog.text)


def test_production_details_go_to_debug(caplog):
    with caplog.at_level(logging.INFO, logger="vpr"):
        log = RequestLog("192.168.1.42", details=False)
        log.detail("candidat %d", 1)

    assert "candidat 1" not in caplog.text
