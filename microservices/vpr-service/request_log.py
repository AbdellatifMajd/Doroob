"""Journal technique d'une reconnaissance : temps par étape, 5 meilleurs résultats, décision.

Seuls des nombres et des identifiants sont écrits : jamais la photo du touriste.
"""
import logging
import time
import uuid
from contextlib import contextmanager

from config import Rules
from decision import Candidate, Decision, Match, Partial
from geo import distance_m

logger = logging.getLogger("vpr")

TOP_LOGGED = 5


class RequestLog:
    """Lignes d'une même reconnaissance, préfixées par un identifiant court."""

    def __init__(self, client: str):
        self.id = uuid.uuid4().hex[:6]
        self._logger = _Prefixed(logger, {"id": self.id})
        self._started = time.perf_counter()
        self._steps: list[tuple[str, float]] = []
        self.info("photo reçue de %s", client)

    def info(self, message: str, *args) -> None:
        self._logger.info(message, *args)

    def warning(self, message: str, *args) -> None:
        self._logger.warning(message, *args)

    def error(self, message: str, *args) -> None:
        self._logger.error(message, *args)

    # Chronomètre une étape, y compris quand elle échoue
    @contextmanager
    def step(self, name: str):
        started = time.perf_counter()
        try:
            yield
        finally:
            self._steps.append((name, _ms_since(started)))

    def photo(self, size_bytes: int, size_px: tuple[int, int]) -> None:
        kilobytes = round(size_bytes / 1024)
        self.info("photo de %d Ko, %d x %d px envoyés à MegaLoc", kilobytes, *size_px)

    def top(self, results: list[tuple[int, float]], candidates: list[Candidate]) -> None:
        found = {candidate.reference_id: candidate for candidate in candidates}
        best = candidates[0] if candidates else None
        self.info("%d meilleurs résultats FAISS :", min(TOP_LOGGED, len(results)))
        for rank, (reference_id, score) in enumerate(results[:TOP_LOGGED], start=1):
            candidate = found.get(reference_id)
            self.info("  %s", describe_result(rank, reference_id, score, candidate, best))

    def decision(self, decision: Decision, candidates: list[Candidate], rules: Rules) -> None:
        self.info("décision : %s", explain(decision, candidates, rules))

    def reference_image(self, decision: Decision, payload: dict, ttl_s: int) -> None:
        if "referenceImage" in payload:
            key = decision.best.storage_key
            self.info("image de référence : %s (URL S3 signée, %d s)", key, ttl_s)
        elif isinstance(decision, Match):
            self.warning("aucune image de référence : storage_key vide ou S3 indisponible")

    def timings(self) -> None:
        steps = [f"{name} {ms:.0f} ms" for name, ms in self._steps]
        self.info("temps : %s", " | ".join([*steps, f"total {_ms_since(self._started):.0f} ms"]))


# "1. réf 48213 | score 0.7123 | 31.624010, -7.993120 | mapillary | 0 m du meilleur"
def describe_result(rank, reference_id, score, candidate: Candidate | None, best) -> str:
    head = f"{rank}. réf {reference_id} | score {score:.4f}"
    if candidate is None:
        return f"{head} | ABSENTE de reference_images"

    place = f"{candidate.latitude:.6f}, {candidate.longitude:.6f} | {candidate.source}"
    return f"{head} | {place} | {_distance(candidate, best)} m du meilleur"


# Pourquoi la décision a été prise, avec les seuils appliqués
def explain(decision: Decision, candidates: list[Candidate], rules: Rules) -> str:
    if isinstance(decision, Match):
        return _explain_match(decision, rules)
    if isinstance(decision, Partial):
        return _explain_partial(decision, rules)
    if not candidates:
        return "NO_MATCH, aucune référence retrouvée"
    return f"NO_MATCH, meilleur score {candidates[0].score:.4f} < seuil {rules.no_match_score:.2f}"


def _explain_match(match: Match, rules: Rules) -> str:
    position = f"{match.latitude:.6f}, {match.longitude:.6f}"
    return (
        f"MATCH_FOUND, confiance {match.confidence}, position {position}"
        f" | meilleur score {match.best.score:.4f}, {match.support} réf. à moins de"
        f" {rules.place_radius_m:.0f} m | seuils MEDIUM {rules.medium_score:.2f},"
        f" HIGH {rules.high_score:.2f} avec {rules.min_support_high} réf."
    )


def _explain_partial(partial: Partial, rules: Rules) -> str:
    rivals = (
        f"{partial.rivals} autre(s) réf. à moins de {rules.score_margin:.2f} du meilleur score,"
        f" à plus de {rules.place_radius_m:.0f} m"
    )
    if partial.center is None:
        return f"PARTIAL_MATCH sans zone (plus de {rules.max_area_radius_m:.0f} m) | {rivals}"

    latitude, longitude = partial.center
    zone = f"zone de {partial.radius_m} m autour de {latitude:.6f}, {longitude:.6f}"
    return f"PARTIAL_MATCH, {zone} | {rivals}"


# Préfixe chaque ligne par l'identifiant de la reconnaissance : "[3fa1c2] ..."
class _Prefixed(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        return f"[{self.extra['id']}] {msg}", kwargs


def _distance(candidate: Candidate, best: Candidate) -> int:
    return round(distance_m(best.latitude, best.longitude, candidate.latitude, candidate.longitude))


def _ms_since(started: float) -> float:
    return (time.perf_counter() - started) * 1000
