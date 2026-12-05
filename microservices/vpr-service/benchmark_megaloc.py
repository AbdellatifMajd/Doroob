"""Évaluation facultative de la reconnaissance sur un jeu de photos externe (calibrage des règles).

Le service n'en dépend jamais. Le jeu de test reste hors du dépôt : un dossier choisi par le
développeur, avec ses photos et un fichier ground_truth.csv :

    filename,latitude,longitude,place_name,expected,condition
    koutoubia_matin.jpg,31.62367,-7.99372,Koutoubia,inside,jour
    paris_louvre.jpg,,,,outside,hors zone

- latitude, longitude : position réelle du LIEU photographié (vide si inconnue) ;
- place_name : nom attendu (facultatif), pour mesurer l'identification du lieu ;
- expected : inside (zone couverte) ou outside (hors Marrakech : un MATCH est un faux positif) ;
- condition : libre (jour, nuit, angle, pluie...) pour mesurer la robustesse.

Utilisation (environnement actif, PostgreSQL démarré, service arrêté) :
    python benchmark_megaloc.py --dataset ~/doroob-evaluation [--csv resultats.csv]
"""
import argparse
import csv
import statistics
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from config import load_settings
from decision import Match, Partial, decide
from geo import distance_m
from place_catalog.names import distinctive_words
from references import find_candidates, schema_status
from upload import InvalidImage, decode_image

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
CORRECT_WITHIN_M = 100


@dataclass(frozen=True)
class Expectation:
    filename: str
    point: tuple[float, float] | None
    place_name: str
    inside: bool
    condition: str


@dataclass
class Outcome:
    photo: str
    condition: str
    inside: bool
    status: str
    confidence: str
    visual: str
    score: float
    place: str
    error_m: float | None
    place_correct: bool | None

    @property
    def correct(self) -> bool | None:
        if self.place_correct is not None:
            return self.place_correct
        return None if self.error_m is None else self.error_m <= CORRECT_WITHIN_M


def load_expectations(dataset: Path) -> list[Expectation]:
    with (dataset / "ground_truth.csv").open(newline="") as file:
        return [_expectation(row) for row in csv.DictReader(file) if row.get("filename")]


def _expectation(row: dict) -> Expectation:
    lat, lon = (row.get("latitude") or "").strip(), (row.get("longitude") or "").strip()
    return Expectation(
        filename=row["filename"].strip(),
        point=(float(lat), float(lon)) if lat and lon else None,
        place_name=(row.get("place_name") or "").strip(),
        inside=(row.get("expected") or "inside").strip().lower() != "outside",
        condition=(row.get("condition") or "").strip() or "non précisée",
    )


def evaluate(path: Path, expected: Expectation, engine, settings, with_places: bool) -> Outcome:
    try:
        photo = decode_image(path.read_bytes())
    except InvalidImage:
        return Outcome(path.name, expected.condition, expected.inside, "INVALID_IMAGE", "-", "-",
                       0.0, "", None, None)

    results = engine.nearest(engine.embed(photo), settings.top_k)
    ids = [reference_id for reference_id, _ in results]
    duplicates = engine.near_duplicates(ids, settings.rules.duplicate_similarity)
    decision = decide(find_candidates(results, with_places), settings.rules, duplicates)
    return _outcome(path.name, expected, decision)


def _outcome(name: str, expected: Expectation, decision) -> Outcome:
    status, confidence, visual, place, point = "NO_MATCH", "-", "-", "", None
    if isinstance(decision, Match):
        status, confidence, point = "MATCH_FOUND", decision.confidence, decision.destination
        place = decision.place.link.name if decision.place.link else ""
    elif isinstance(decision, Partial) and decision.location.area:
        status, point = "PARTIAL_MATCH", (decision.location.area.latitude,
                                          decision.location.area.longitude)
    elif isinstance(decision, Partial):
        status = "PARTIAL_MATCH"
    if isinstance(decision, Match | Partial):
        visual = decision.visual

    score = decision.sources[0].score if isinstance(decision, Match | Partial) else (
        decision.best_score or 0.0)
    error = distance_m(*point, *expected.point) if point and expected.point else None
    return Outcome(name, expected.condition, expected.inside, status, confidence, visual, score,
                   place, error, _same_place(place, expected.place_name))


def _same_place(found: str, expected: str) -> bool | None:
    if not found or not expected:
        return None
    return bool(set(distinctive_words(found)) & set(distinctive_words(expected)))


def print_table(outcomes: list[Outcome]) -> None:
    print(f"\n{'Photo':<26}{'Décision':<15}{'Conf.':<8}{'Score':>7}  {'Lieu':<22}{'Erreur':>9}")
    for o in outcomes:
        error = "-" if o.error_m is None else f"{o.error_m:.0f} m"
        print(f"{o.photo[:25]:<26}{o.status:<15}{o.confidence:<8}{o.score:>7.3f}"
              f"  {o.place[:21]:<22}{error:>9}")


def print_summary(outcomes: list[Outcome]) -> None:
    inside = [o for o in outcomes if o.inside]
    outside = [o for o in outcomes if not o.inside]
    print("\n===== MÉTRIQUES (à interpréter selon la taille du jeu de test) =====")
    _rates("Photos de la zone", inside)
    if outside:
        false_positives = sum(o.status == "MATCH_FOUND" for o in outside)
        print(f"Hors zone : {false_positives}/{len(outside)} faux positifs (MATCH_FOUND)")
    _place_precision(inside)
    _geographic_error(inside)
    _by_confidence(inside)
    _by_condition(inside)
    _score_separation(inside)


def _rates(label: str, outcomes: list[Outcome]) -> None:
    total = len(outcomes) or 1
    counts = defaultdict(int)
    for o in outcomes:
        counts[o.status] += 1
    print(f"{label} : {len(outcomes)} | reconnues {counts['MATCH_FOUND'] / total:.0%}"
          f" | incertaines {counts['PARTIAL_MATCH'] / total:.0%}"
          f" | non reconnues {counts['NO_MATCH'] / total:.0%}")


def _place_precision(outcomes: list[Outcome]) -> None:
    judged = [o for o in outcomes if o.place_correct is not None]
    if judged:
        right = sum(o.place_correct for o in judged)
        print(f"Lieu identifié correct : {right}/{len(judged)}")


def _geographic_error(outcomes: list[Outcome]) -> None:
    errors = sorted(o.error_m for o in outcomes
                    if o.status == "MATCH_FOUND" and o.error_m is not None)
    if errors:
        p90 = errors[min(len(errors) - 1, int(0.9 * len(errors)))]
        within = sum(error <= CORRECT_WITHIN_M for error in errors)
        print(f"Erreur de la destination (MATCH) : médiane {statistics.median(errors):.0f} m,"
              f" 90 % sous {p90:.0f} m, {within}/{len(errors)} à moins de {CORRECT_WITHIN_M} m")


# Ce que vaut réellement chaque niveau de confiance sur ce jeu de test
def _by_confidence(outcomes: list[Outcome]) -> None:
    for level in ("HIGH", "MEDIUM", "LOW"):
        rows = [o for o in outcomes if o.confidence == level and o.correct is not None]
        if rows:
            print(f"Confiance {level} : {sum(o.correct for o in rows)}/{len(rows)} corrects")


def _by_condition(outcomes: list[Outcome]) -> None:
    groups = defaultdict(list)
    for o in outcomes:
        groups[o.condition].append(o)
    if len(groups) > 1:
        for condition, rows in sorted(groups.items()):
            _rates(f"  condition « {condition} »", rows)


def _score_separation(outcomes: list[Outcome]) -> None:
    right = [o.score for o in outcomes if o.correct is True]
    wrong = [o.score for o in outcomes if o.correct is False]
    for label, scores in (("corrects", right), ("faux", wrong)):
        if scores:
            print(f"Scores des résultats {label} : min {min(scores):.3f} · médiane"
                  f" {statistics.median(scores):.3f} · max {max(scores):.3f}")
    if right and wrong and min(right) <= max(wrong):
        print("Scores corrects et faux se chevauchent : un seuil seul ne les sépare pas.")


def save_csv(outcomes: list[Outcome], path: Path) -> None:
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(asdict(outcomes[0])))
        writer.writeheader()
        writer.writerows(asdict(o) for o in outcomes)
    print(f"\nRésultats détaillés : {path}")


def main() -> int:
    args = parse_args()
    dataset = Path(args.dataset).expanduser() if args.dataset else None
    if not dataset or not (dataset / "ground_truth.csv").exists():
        print("Aucun jeu de test : indique --dataset DOSSIER (photos + ground_truth.csv).")
        print("Format attendu : voir l'en-tête de benchmark_megaloc.py ou le README.")
        return 2

    expectations = load_expectations(dataset)
    missing = [e.filename for e in expectations if not (dataset / e.filename).exists()]
    if missing:
        print(f"Photos absentes du dossier, ignorées : {', '.join(missing)}")

    from engine import load_engine

    settings = load_settings()
    engine = load_engine(settings.index_path)
    with_places = schema_status()["places"]
    outcomes = [
        evaluate(dataset / e.filename, e, engine, settings, with_places)
        for e in expectations
        if e.filename not in missing and Path(e.filename).suffix.lower() in IMAGE_SUFFIXES
    ]
    if not outcomes:
        print("Aucune photo évaluable.")
        return 2

    print_table(outcomes)
    print_summary(outcomes)
    if args.csv:
        save_csv(outcomes, Path(args.csv))
    return 0


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dataset", help="dossier externe : photos + ground_truth.csv")
    parser.add_argument("--csv", help="enregistre le détail par photo")
    return parser.parse_args()


if __name__ == "__main__":
    sys.exit(main())
