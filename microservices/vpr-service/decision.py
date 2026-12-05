"""Décision métier : de la ressemblance visuelle au lieu identifié ou à une zone probable.

Trois questions distinctes (README, « Moteur de décision ») :
- ressemblance : la meilleure référence ressemble-t-elle à la photo ? (score cosinus MegaLoc)
- position     : où la photo a-t-elle été prise ? (géotags de sources indépendantes et fiables)
- lieu         : quel lieu montre-t-elle ? (catalogue places, coordonnées vérifiées)

Le résultat n'est jamais plus sûr que l'élément le plus faible sur lequel il repose, et la
position de prise de vue n'est jamais présentée comme celle du lieu photographié.
"""
from dataclasses import dataclass, field
from math import ceil

from candidates import Candidate, PlaceLink
from config import Rules
from evidence import Source, group_sources, independent_count
from geo import distance_m, weighted_center

LEVELS = ("LOW", "MEDIUM", "HIGH")


@dataclass(frozen=True)
class Area:
    latitude: float
    longitude: float
    radius_m: int


@dataclass(frozen=True)
class Location:
    """Où la photo a probablement été prise, pas forcément où se trouve le lieu photographié."""

    confidence: str            # HIGH, MEDIUM ou LOW
    area: Area | None = None   # None : position inconnue (géotags douteux ou trop dispersés)
    support: int = 0           # sources indépendantes qui confirment la position
    rivals: int = 0            # sources aussi ressemblantes, mais situées ailleurs
    reason: str = ""


@dataclass(frozen=True)
class PlaceMatch:
    """Lieu du catalogue montré par la photo, quand il peut être nommé sans ambiguïté."""

    link: PlaceLink | None = None
    confidence: str | None = None
    voters: int = 0                      # sources indépendantes associées à ce lieu
    reference: Candidate | None = None   # meilleure référence associée à ce lieu
    reason: str = ""


@dataclass(frozen=True)
class Match:
    visual: str
    location: Location
    place: PlaceMatch
    reference: Candidate  # image de référence montrée à côté de la photo du touriste
    sources: tuple[Source, ...] = ()

    @property
    def confidence(self) -> str:
        basis = self.place.confidence if self.place.link else self.location.confidence
        return lowest(self.visual, basis)

    @property
    def destination(self) -> tuple[float, float]:
        """Coordonnées vérifiées du lieu, sinon centre de la zone de prise de vue."""
        if self.place.link:
            return self.place.link.latitude, self.place.link.longitude
        return self.location.area.latitude, self.location.area.longitude


@dataclass(frozen=True)
class Partial:
    visual: str
    location: Location
    place: PlaceMatch
    reference: Candidate
    sources: tuple[Source, ...] = ()


@dataclass(frozen=True)
class NoMatch:
    best_score: float | None = None


Decision = Match | Partial | NoMatch


def decide(candidates: list[Candidate], rules: Rules, near_duplicates=()) -> Decision:
    sources = group_sources(candidates, near_duplicates, rules.min_coordinate_decimals)
    if not sources or sources[0].score < rules.no_match_score:
        return NoMatch(sources[0].score if sources else None)

    visual = visual_level(sources[0].score, rules)
    location = estimate_location(sources, rules)
    place = identify_place(sources, rules)
    found = tuple(sources)

    if visual != "LOW" and place.link:
        return Match(visual, location, place, place.reference, found)
    if visual != "LOW" and location.confidence != "LOW":
        return Match(visual, location, place, sources[0].best, found)
    return Partial(visual, location, place, sources[0].best, found)


def visual_level(score: float, rules: Rules) -> str:
    if score >= rules.high_score:
        return "HIGH"
    if score >= rules.medium_score:
        return "MEDIUM"
    return "LOW"


def lowest(*levels: str) -> str:
    return min(levels, key=LEVELS.index)


# ---------------------------------------------------------------- position de prise de vue

def estimate_location(sources: list[Source], rules: Rules) -> Location:
    credible = [s for s in sources if s.score >= sources[0].score - rules.score_margin]
    reliable = [s for s in credible if not s.doubtful]
    if not reliable:
        return Location("LOW", reason=f"position inconnue : {credible[0].doubtful}")

    anchor = reliable[0]
    rivals = [s for s in reliable[1:] if _distance(s.point, anchor.point) > rules.place_radius_m]
    if rivals:
        return _contested(anchor, rivals, rules)

    supporters = [anchor, *_supporters(sources, anchor, rules)]
    support = independent_count(supporters)
    confidence = "HIGH" if support >= rules.min_support_high else "MEDIUM"
    reason = f"{support} source(s) indépendante(s) à moins de {rules.place_radius_m:.0f} m"
    return Location(confidence, _area(supporters, rules), support, reason=reason)


# Autres sources fiables, assez ressemblantes, prises au même endroit que l'ancre
def _supporters(sources, anchor: Source, rules: Rules) -> list[Source]:
    return [
        source for source in sources
        if source is not anchor
        and not source.doubtful
        and source.score >= rules.medium_score
        and _distance(source.point, anchor.point) <= rules.place_radius_m
    ]


def _contested(anchor: Source, rivals: list[Source], rules: Rules) -> Location:
    area = _area([anchor, *rivals], rules)
    reason = f"{len(rivals)} source(s) aussi ressemblante(s) à plus de {rules.place_radius_m:.0f} m"
    if area.radius_m > rules.max_area_radius_m:
        return Location("LOW", None, rivals=len(rivals), reason=reason + ", zone trop grande")
    return Location("LOW", area, rivals=len(rivals), reason=reason)


def _area(sources: list[Source], rules: Rules) -> Area:
    center = weighted_center([(*source.point, source.score) for source in sources])
    spread = max(_distance(center, source.point) for source in sources)
    radius = max(rules.place_radius_m, spread + rules.place_radius_m / 2)
    return Area(*center, _round_up(radius, step=10))


# ---------------------------------------------------------------- lieu photographié

@dataclass
class _Votes:
    """Sources dont au moins une référence est associée (lien utilisable) à un même lieu."""

    link: PlaceLink
    sources: list[Source] = field(default_factory=list)
    reference: Candidate | None = None
    validated: bool = False

    @property
    def score(self) -> float:
        return self.reference.score

    def add(self, source: Source, candidate: Candidate, link: PlaceLink) -> None:
        if all(known.key != source.key for known in self.sources):
            self.sources.append(source)
        if self.reference is None or candidate.score > self.reference.score:
            self.reference = candidate
        self.validated = self.validated or link.status == "validated"


def identify_place(sources: list[Source], rules: Rules) -> PlaceMatch:
    votes = sorted(_place_votes(sources), key=lambda vote: vote.score, reverse=True)
    if not votes:
        return PlaceMatch(reason="aucune référence associée à un lieu du catalogue")

    top = votes[0]
    if top.score < rules.medium_score:
        return PlaceMatch(reason=f"{top.link.label} : ressemblance {top.score:.4f} insuffisante")

    conflict = _rival_place(top, votes[1:], rules) or _contradiction(top, sources, rules)
    if conflict:
        return PlaceMatch(reason=conflict)

    voters = independent_count(top.sources)
    corroborated = voters >= rules.min_support_high or top.validated
    confidence = "HIGH" if top.score >= rules.high_score and corroborated else "MEDIUM"
    reason = f"{top.link.label} ({top.link.method}), {voters} source(s) indépendante(s)"
    return PlaceMatch(top.link, confidence, voters, top.reference, reason)


def _place_votes(sources: list[Source]) -> list[_Votes]:
    votes: dict[int, _Votes] = {}
    for source in sources:
        for candidate in source.candidates:
            for link in candidate.places:
                if link.usable:
                    votes.setdefault(link.place_id, _Votes(link)).add(source, candidate, link)
    return list(votes.values())


# Un autre lieu, ailleurs, presque aussi ressemblant : impossible de choisir
def _rival_place(top: _Votes, others: list[_Votes], rules: Rules) -> str | None:
    for other in others:
        close_score = other.score >= top.score - rules.score_margin
        elsewhere = _distance(_point(other.link), _point(top.link)) > rules.place_radius_m
        if close_score and elsewhere:
            return f"lieux concurrents : {top.link.label} / {other.link.label}"
    return None


# Une source fiable au moins aussi ressemblante, prise trop loin de ce lieu pour le montrer
def _contradiction(top: _Votes, sources: list[Source], rules: Rules) -> str | None:
    voters = {source.key for source in top.sources}
    for source in sources:
        if source.key in voters or source.doubtful or source.score < top.score - rules.score_margin:
            continue
        distance = _distance(source.point, _point(top.link))
        if distance > rules.max_place_distance_m:
            return f"{top.link.label} contredit par une source à {distance:.0f} m"
    return None


def _point(link: PlaceLink) -> tuple[float, float]:
    return link.latitude, link.longitude


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return distance_m(*a, *b)


def _round_up(value: float, step: int) -> int:
    return int(ceil(value / step) * step)
