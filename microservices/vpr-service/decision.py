"""Décision métier à partir des références les plus ressemblantes trouvées par FAISS.

- Meilleur score trop bas -> NO_MATCH.
- Une autre référence presque aussi ressemblante, mais située ailleurs -> PARTIAL_MATCH
  (zone probable autour des lieux en concurrence, si elle reste assez petite).
- Sinon -> MATCH_FOUND, au centre des références qui confirment le lieu.
"""
from dataclasses import dataclass
from math import ceil

from config import Rules
from geo import distance_m, weighted_center


@dataclass(frozen=True)
class Candidate:
    reference_id: int
    score: float
    latitude: float
    longitude: float
    source: str = ""
    external_id: str = ""
    storage_key: str | None = None
    metadata: dict | None = None


@dataclass(frozen=True)
class Match:
    latitude: float
    longitude: float
    confidence: str  # HIGH, MEDIUM ou LOW
    best: Candidate
    support: int = 1  # références à moins de place_radius_m du meilleur résultat (lui compris)


@dataclass(frozen=True)
class Partial:
    center: tuple[float, float] | None = None
    radius_m: int | None = None
    rivals: int = 0  # références presque aussi ressemblantes, mais situées ailleurs


@dataclass(frozen=True)
class NoMatch:
    pass


Decision = Match | Partial | NoMatch


def decide(candidates: list[Candidate], rules: Rules) -> Decision:
    ranked = sorted(candidates, key=lambda candidate: candidate.score, reverse=True)
    if not ranked or ranked[0].score < rules.no_match_score:
        return NoMatch()

    best = ranked[0]
    rivals = _rivals(ranked, best, rules)
    if rivals:
        return _uncertain_area([best, *rivals], rules)

    supporters = _supporters(ranked, best, rules)
    latitude, longitude = weighted_center(_weighted(supporters))
    confidence = _confidence(best.score, len(supporters), rules)
    return Match(latitude, longitude, confidence, best, len(supporters))


# Références assez ressemblantes qui confirment la position du meilleur résultat
def _supporters(ranked, best, rules) -> list[Candidate]:
    return [
        candidate for candidate in ranked
        if candidate.score >= rules.no_match_score
        and _distance(candidate, best) <= rules.place_radius_m
    ]


# Références presque aussi ressemblantes que la meilleure, mais situées ailleurs
def _rivals(ranked, best, rules) -> list[Candidate]:
    return [
        candidate for candidate in ranked[1:]
        if candidate.score >= best.score - rules.score_margin
        and _distance(candidate, best) > rules.place_radius_m
    ]


# Zone qui englobe les lieux en concurrence, ou aucune si elle est trop grande
def _uncertain_area(points, rules) -> Partial:
    center = weighted_center(_weighted(points))
    spread = max(distance_m(*center, point.latitude, point.longitude) for point in points)
    radius = _round_up(spread + rules.place_radius_m / 2, step=10)

    rivals = len(points) - 1
    if radius > rules.max_area_radius_m:
        return Partial(rivals=rivals)
    return Partial(center=center, radius_m=radius, rivals=rivals)


def _confidence(score, support, rules) -> str:
    if score >= rules.high_score and support >= rules.min_support_high:
        return "HIGH"
    if score >= rules.medium_score:
        return "MEDIUM"
    return "LOW"


def _distance(a: Candidate, b: Candidate) -> float:
    return distance_m(a.latitude, a.longitude, b.latitude, b.longitude)


def _weighted(candidates) -> list[tuple[float, float, float]]:
    return [(c.latitude, c.longitude, c.score) for c in candidates]


def _round_up(value, step) -> int:
    return int(ceil(value / step) * step)
