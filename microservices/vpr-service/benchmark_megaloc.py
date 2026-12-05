"""Évalue la reconnaissance sur benchmark/queries pour calibrer les seuils (config.Rules).

Utilisation (venv actif, depuis microservices/vpr-service, PostgreSQL démarré) :
    python benchmark_megaloc.py

Renseigne d'abord benchmark/ground_truth.csv (position réelle de chaque photo) :
sans elle, le script affiche les décisions mais ne peut pas mesurer l'erreur.
"""
import csv
import statistics
from pathlib import Path

from config import load_settings
from decision import Match, Partial, decide
from engine import load_engine
from geo import distance_m
from references import find_candidates
from upload import decode_image

QUERIES_DIR = Path("benchmark/queries")
GROUND_TRUTH = Path("benchmark/ground_truth.csv")
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
CORRECT_WITHIN_M = 50


# Positions réelles : filename,latitude,longitude (les lignes sans coordonnées sont ignorées)
def load_ground_truth(path: Path = GROUND_TRUTH) -> dict[str, tuple[float, float]]:
    if not path.exists():
        return {}

    with path.open(newline="") as file:
        return {
            row["filename"]: (float(row["latitude"]), float(row["longitude"]))
            for row in csv.DictReader(file)
            if row["latitude"].strip() and row["longitude"].strip()
        }


def evaluate(path: Path, engine, settings, truth) -> dict:
    photo = decode_image(path.read_bytes())
    candidates = find_candidates(engine.search(photo, settings.top_k))
    decision = decide(candidates, settings.rules)
    best = candidates[0] if candidates else None

    return {
        "photo": path.name,
        "status": _status(decision),
        "confidence": getattr(decision, "confidence", "-"),
        "score": best.score if best else 0.0,
        "error_m": _error_m(best, truth),
    }


# Erreur du meilleur résultat FAISS : c'est elle qui permet de choisir les seuils
def _error_m(best, truth):
    if not best or not truth:
        return None
    return distance_m(best.latitude, best.longitude, *truth)


def _status(decision) -> str:
    if isinstance(decision, Match):
        return "MATCH_FOUND"
    if isinstance(decision, Partial):
        return "PARTIAL_MATCH"
    return "NO_MATCH"


def print_table(rows: list[dict]):
    print(f"\n{'Photo':<14}{'Décision':<16}{'Confiance':<11}{'Score':>7}{'Erreur top-1':>15}")
    for row in rows:
        error = "-" if row["error_m"] is None else f"{row['error_m']:.0f} m"
        print(f"{row['photo']:<14}{row['status']:<16}{row['confidence']:<11}"
              f"{row['score']:>7.3f}{error:>15}")


# Compare les scores des résultats justes et faux pour proposer VPR_NO_MATCH_SCORE
def print_calibration(rows: list[dict]):
    measured = [row for row in rows if row["error_m"] is not None]
    if not measured:
        print(f"\nRenseigne {GROUND_TRUTH} pour mesurer l'erreur et calibrer les seuils.")
        return

    right = [row["score"] for row in measured if row["error_m"] < CORRECT_WITHIN_M]
    wrong = [row["score"] for row in measured if row["error_m"] >= CORRECT_WITHIN_M]
    errors = [row["error_m"] for row in measured]

    print(f"\nTop-1 à moins de {CORRECT_WITHIN_M} m : {len(right)}/{len(measured)}")
    print(f"Erreur médiane : {statistics.median(errors):.0f} m")
    _print_scores("justes", right)
    _print_scores("faux", wrong)

    if right and wrong and min(right) > max(wrong):
        print(f"Seuil conseillé : VPR_NO_MATCH_SCORE={(min(right) + max(wrong)) / 2:.2f}")
    elif right and wrong:
        print("Les scores justes et faux se chevauchent : ajoute des photos de test.")


def _print_scores(label: str, scores: list[float]):
    if scores:
        print(f"Scores des top-1 {label} : min {min(scores):.3f} · "
              f"médiane {statistics.median(scores):.3f} · max {max(scores):.3f}")


def run():
    settings = load_settings()
    engine = load_engine(settings.index_path)
    truth = load_ground_truth()
    paths = sorted(p for p in QUERIES_DIR.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)

    rows = [evaluate(path, engine, settings, truth.get(path.name)) for path in paths]
    print_table(rows)
    print_calibration(rows)


if __name__ == "__main__":
    run()
