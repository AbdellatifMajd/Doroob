"""Outil d'évaluation facultatif : jeu de test externe, métriques séparées (sans modèle ni base)."""
import sys

from benchmark_megaloc import (
    Expectation,
    _outcome,
    load_expectations,
    main,
    print_summary,
)
from candidates import Candidate, PlaceLink
from config import Rules
from decision import decide

KOUTOUBIA = (31.62367, -7.99372)
PLACE = PlaceLink(1, "Koutoubia", "mosque", *KOUTOUBIA)


def test_missing_dataset_is_explained_without_error(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(sys, "argv", ["benchmark_megaloc.py", "--dataset", str(tmp_path)])

    assert main() == 2
    assert "Aucun jeu de test" in capsys.readouterr().out


def test_ground_truth_reads_optional_columns(tmp_path):
    (tmp_path / "ground_truth.csv").write_text(
        "filename,latitude,longitude,place_name,expected,condition\n"
        "a.jpg,31.62367,-7.99372,Koutoubia,inside,nuit\n"
        "b.jpg,,,,outside,\n"
    )

    first, second = load_expectations(tmp_path)

    assert first == Expectation("a.jpg", KOUTOUBIA, "Koutoubia", True, "nuit")
    assert second.point is None and second.inside is False
    assert second.condition == "non précisée"


def test_outcome_measures_place_and_distance_to_the_real_place():
    expected = Expectation("a.jpg", KOUTOUBIA, "Mosquée Koutoubia", True, "jour")
    decision = decide([Candidate(1, 0.7, 31.6215, -7.9999, source="flickr",
                                 metadata={"owner": "a"}, places=(PLACE,))], Rules())

    outcome = _outcome("a.jpg", expected, decision)

    assert outcome.status == "MATCH_FOUND"
    assert outcome.place == "Koutoubia"
    assert outcome.place_correct is True
    assert outcome.error_m == 0


def test_summary_reports_false_positives_outside_the_area(capsys):
    outside = Expectation("paris.jpg", None, "", False, "hors zone")
    decision = decide([Candidate(1, 0.7, *KOUTOUBIA, source="flickr", metadata={"owner": "a"})],
                      Rules())

    print_summary([_outcome("paris.jpg", outside, decision)])

    assert "Hors zone : 1/1 faux positifs" in capsys.readouterr().out
