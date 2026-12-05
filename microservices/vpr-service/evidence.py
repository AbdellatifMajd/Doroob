"""Sources indépendantes de preuve parmi les références retrouvées.

Une source regroupe les références qui ne se confirment pas l'une l'autre : même photographe
Flickr, même séquence Mapillary, ou même image (quasi-doublons). Trois photos d'un même touriste
au même endroit ne prouvent rien de plus qu'une seule.

Sans provenance connue, une référence forme sa propre source, mais toutes ces sources ne comptent
ensemble que pour une confirmation : elles peuvent venir du même auteur.
"""
from dataclasses import dataclass

from candidates import Candidate


@dataclass(frozen=True)
class Source:
    key: str                           # "flickr:owner:...", "mapillary:sequence:..." ou "ref:<id>"
    known: bool                        # provenance connue (propriétaire ou séquence)
    candidates: tuple[Candidate, ...]  # par score décroissant
    doubtful: str | None = None        # pourquoi sa position n'est pas fiable

    @property
    def best(self) -> Candidate:
        return self.candidates[0]

    @property
    def score(self) -> float:
        return self.best.score

    @property
    def point(self) -> tuple[float, float]:
        return self.best.latitude, self.best.longitude


def group_sources(candidates, near_duplicates, min_decimals: int) -> list[Source]:
    ranked = sorted(candidates, key=lambda candidate: candidate.score, reverse=True)
    groups = _group(ranked, near_duplicates)
    sources = [_source(members, min_decimals) for members in groups]
    return sorted(sources, key=lambda source: source.score, reverse=True)


# Nombre de confirmations réellement indépendantes parmi ces sources
def independent_count(sources) -> int:
    known = {source.key for source in sources if source.known}
    unknown = any(not source.known for source in sources)
    return len(known) + int(unknown)


def provenance_key(candidate: Candidate) -> str | None:
    metadata = candidate.metadata or {}
    if candidate.source == "flickr" and metadata.get("owner"):
        return f"flickr:owner:{metadata['owner']}"
    if candidate.source == "mapillary":
        sequence = metadata.get("sequence") or metadata.get("sequence_id")
        if sequence:
            return f"mapillary:sequence:{sequence}"
        if metadata.get("creator_id"):
            return f"mapillary:creator:{metadata['creator_id']}"
    return None


# Position inexploitable : coordonnées arrondies ou géotag posé à la main sur plusieurs photos
def doubtful_reason(candidate: Candidate, min_decimals: int) -> str | None:
    if min(_decimals(candidate.latitude), _decimals(candidate.longitude)) < min_decimals:
        return "coordonnées arrondies"
    if (candidate.same_spot_count or 0) >= 2:
        return f"géotag identique sur {candidate.same_spot_count} photos du même auteur"
    return None


def _source(members: list[Candidate], min_decimals: int) -> Source:
    keys = sorted({key for key in map(provenance_key, members) if key})
    key = "+".join(keys) or f"ref:{members[0].reference_id}"
    return Source(key, bool(keys), tuple(members), doubtful_reason(members[0], min_decimals))


# Regroupe par provenance commune ou quasi-doublon (union-find), sans perdre l'ordre des scores
def _group(ranked: list[Candidate], near_duplicates) -> list[list[Candidate]]:
    parent = {candidate.reference_id: candidate.reference_id for candidate in ranked}

    def root(reference_id):
        while parent[reference_id] != reference_id:
            reference_id = parent[reference_id]
        return reference_id

    def join(a, b):
        parent[root(a)] = root(b)

    first_with_key = {}
    for candidate in ranked:
        key = provenance_key(candidate)
        if key:
            join(candidate.reference_id, first_with_key.setdefault(key, candidate.reference_id))
    for a, b in near_duplicates:
        if a in parent and b in parent:
            join(a, b)

    groups: dict[int, list[Candidate]] = {}
    for candidate in ranked:
        groups.setdefault(root(candidate.reference_id), []).append(candidate)
    return list(groups.values())


def _decimals(value: float) -> int:
    text = f"{value:.7f}".rstrip("0")
    return len(text.split(".")[1])
