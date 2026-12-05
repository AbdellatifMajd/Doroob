"""Journal technique d'une reconnaissance : temps par étape, candidats, sources, décision.

Seuls des nombres et des identifiants sont écrits : jamais la photo du touriste, jamais une URL
signée. En production (VPR_ENV=production), le détail des candidats passe au niveau DEBUG.
"""
import logging
import time
import uuid
from contextlib import contextmanager

from candidates import Candidate
from config import Rules
from decision import Decision, Location, Match, Partial, PlaceMatch
from evidence import Source, provenance_key
from geo import distance_m

logger = logging.getLogger("vpr")

TOP_LOGGED = 5


class RequestLog:
    """Lignes d'une même reconnaissance, préfixées par un identifiant court."""

    def __init__(self, client: str, details: bool = True):
        self.id = uuid.uuid4().hex[:6]
        self._logger = _Prefixed(logger, {"id": self.id})
        self._detail_level = logging.INFO if details else logging.DEBUG
        self._started = time.perf_counter()
        self._steps: list[tuple[str, float]] = []
        self.info("photo reçue de %s", client)

    def info(self, message: str, *args) -> None:
        self._logger.info(message, *args)

    def detail(self, message: str, *args) -> None:
        self._logger.log(self._detail_level, message, *args)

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
        self.detail("%d meilleurs résultats FAISS :", min(TOP_LOGGED, len(results)))
        for rank, (reference_id, score) in enumerate(results[:TOP_LOGGED], start=1):
            candidate = found.get(reference_id)
            self.detail("  %s", describe_result(rank, reference_id, score, candidate, best))

    def sources(self, decision: Decision) -> None:
        sources = getattr(decision, "sources", ())
        if sources:
            self.detail("sources : %s", describe_sources(sources))

    def decision(self, decision: Decision, rules: Rules) -> None:
        self.info("décision : %s", explain(decision, rules))

    def reference_image(self, decision: Decision, payload: dict, ttl_s: int) -> None:
        if "referenceImage" in payload:
            key = decision.reference.storage_key
            self.info("image de référence : %s (URL S3 signée, %d s)", key, ttl_s)
        elif isinstance(decision, Match):
            self.warning("aucune image de référence : storage_key vide ou S3 indisponible")

    def timings(self) -> None:
        steps = [f"{name} {ms:.0f} ms" for name, ms in self._steps]
        self.info("temps : %s", " | ".join([*steps, f"total {_ms_since(self._started):.0f} ms"]))


# "1. réf 48213 | 0.7123 | 31.624010, -7.993120 | flickr:owner:X | 0 m du 1er | lieux : Koutoubia"
def describe_result(rank, reference_id, score, candidate: Candidate | None, best) -> str:
    head = f"{rank}. réf {reference_id} | score {score:.4f}"
    if candidate is None:
        return f"{head} | ABSENTE de reference_images"

    parts = [
        head,
        f"{candidate.latitude:.6f}, {candidate.longitude:.6f}",
        provenance_key(candidate) or f"{candidate.source}, provenance inconnue",
        f"{_distance(candidate, best)} m du 1er",
    ]
    if candidate.same_spot_count and candidate.same_spot_count >= 2:
        parts.append(f"géotag partagé x{candidate.same_spot_count}")
    if candidate.places:
        parts.append("lieux : " + ", ".join(_link_label(link) for link in candidate.places))
    return " | ".join(parts)


# "3 sources (2 indépendantes connues) : flickr:owner:A x3 [géotag ...] ; ref:29601 [...]"
def describe_sources(sources: tuple[Source, ...]) -> str:
    known = sum(1 for source in sources if source.known)
    items = [_source_label(source) for source in sources]
    return f"{len(sources)} source(s), {known} de provenance connue : " + " ; ".join(items)


# Pourquoi la décision a été prise : ressemblance, lieu, position, destination
def explain(decision: Decision, rules: Rules) -> str:
    if isinstance(decision, Match):
        target = "lieu vérifié" if decision.place.link else "zone de prise de vue"
        latitude, longitude = decision.destination
        return (
            f"MATCH_FOUND, confiance {decision.confidence} | {_visual(decision.visual, decision)}"
            f" | {_place(decision.place)} | {_position(decision.location)}"
            f" | carte : {target} {latitude:.6f}, {longitude:.6f}"
        )
    if isinstance(decision, Partial):
        return (
            f"PARTIAL_MATCH | {_visual(decision.visual, decision)} | {_place(decision.place)}"
            f" | {_position(decision.location)}"
        )
    if decision.best_score is None:
        return "NO_MATCH, aucune référence retrouvée"
    return f"NO_MATCH, meilleur score {decision.best_score:.4f} < seuil {rules.no_match_score:.2f}"


def _visual(level: str, decision) -> str:
    return f"ressemblance {level} ({decision.sources[0].score:.4f})"


def _place(place: PlaceMatch) -> str:
    if place.link:
        return f"lieu {place.confidence} : {place.reason}"
    return f"lieu non identifié : {place.reason}"


def _position(location: Location) -> str:
    text = f"position {location.confidence} : {location.reason}"
    if location.area:
        text += (f", zone de {location.area.radius_m} m autour de"
                 f" {location.area.latitude:.6f}, {location.area.longitude:.6f}")
    return text


def _source_label(source: Source) -> str:
    label = f"{source.key} x{len(source.candidates)} ({source.score:.4f})"
    return f"{label} [{source.doubtful}]" if source.doubtful else label


def _link_label(link) -> str:
    return f"{link.label} ({link.method}, {link.confidence}, {link.status})"


# Préfixe chaque ligne par l'identifiant de la reconnaissance : "[3fa1c2] ..."
class _Prefixed(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        return f"[{self.extra['id']}] {msg}", kwargs


def _distance(candidate: Candidate, best: Candidate) -> int:
    return round(distance_m(best.latitude, best.longitude, candidate.latitude, candidate.longitude))


def _ms_since(started: float) -> float:
    return (time.perf_counter() - started) * 1000
