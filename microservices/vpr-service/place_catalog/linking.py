"""Association d'une photo de référence à un lieu du catalogue, à partir de son titre.

Un titre n'est pas une preuve absolue (« vue depuis la Koutoubia » montre autre chose) :
- un seul lieu reconnu, plausible géographiquement -> confiance MEDIUM ;
- plusieurs lieux possibles -> LOW pour chacun, à valider (jamais utilisé pour nommer un lieu) ;
- HIGH n'est jamais automatique : il faut une validation humaine (status = validated).
On ne cherche jamais le lieu le plus proche des coordonnées : le titre doit nommer le lieu.
"""
from dataclasses import dataclass, field

from geo import distance_m
from place_catalog.names import category_hints, close_words, distinctive_words, name_score

METHOD = "title_match"


@dataclass(frozen=True)
class CatalogPlace:
    place_id: int
    name: str
    category: str
    latitude: float
    longitude: float
    variants: tuple[str, ...] = ()  # tous les noms connus (principal, langues, alternatifs)


@dataclass(frozen=True)
class TitledReference:
    reference_id: int
    title: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class Link:
    reference_id: int
    place_id: int
    confidence: str
    score: float
    evidence: dict = field(default_factory=dict)
    method: str = METHOD


class TitleMatcher:
    def __init__(self, places: list[CatalogPlace], max_distance_m: float, same_place_m: float):
        self.max_distance_m = max_distance_m
        self.same_place_m = same_place_m
        self._places = {place.place_id: place for place in places}
        self._variants = _variants_by_word(places)
        self._vocabulary = list(self._variants)
        self._cache: dict[str, dict[str, float]] = {}

    def links(self, reference: TitledReference) -> list[Link]:
        found = self._plausible(reference, self._matches(reference.title))
        if not found:
            return []

        best = _keep_best(found, reference.title, self.same_place_m)
        confidence = "MEDIUM" if len(best) == 1 else "LOW"
        return [_link(reference, place, score, variant, distance, confidence, len(best))
                for place, score, variant, distance in best]

    # Lieux dont tous les mots distinctifs d'un des noms figurent dans le titre
    def _matches(self, title: str) -> dict[int, tuple[float, str]]:
        title_matches: dict[str, float] = {}
        for word in distinctive_words(title):
            for match, score in self._close(word).items():
                title_matches[match] = max(score, title_matches.get(match, 0))

        best: dict[int, tuple[float, str]] = {}
        for word in title_matches:
            for place_id, variant, variant_words in self._variants[word]:
                score = name_score(variant_words, title_matches)
                if score is not None and score > best.get(place_id, (0, ""))[0]:
                    best[place_id] = (score, variant)
        return best

    def _close(self, word: str) -> dict[str, float]:
        if word not in self._cache:
            self._cache[word] = close_words(word, self._vocabulary)
        return self._cache[word]

    # Seuls les lieux assez proches de la prise de vue pour y être photographiés
    def _plausible(self, reference: TitledReference, matches) -> list[tuple]:
        plausible = []
        for place_id, (score, variant) in matches.items():
            place = self._places[place_id]
            distance = distance_m(reference.latitude, reference.longitude,
                                  place.latitude, place.longitude)
            if distance <= self.max_distance_m:
                plausible.append((place, score, variant, distance))
        return plausible


def _variants_by_word(places: list[CatalogPlace]) -> dict[str, list]:
    index: dict[str, list] = {}
    for place in places:
        for variant in place.variants:
            variant_words = distinctive_words(variant)
            for word in set(variant_words):
                index.setdefault(word, []).append((place.place_id, variant, variant_words))
    return index


# Meilleurs lieux : plus haut score, puis catégorie annoncée par le titre, puis objets OSM
# voisins de même nom (mosquée et minaret...) regroupés sur le mieux noté
def _keep_best(found: list[tuple], title: str, same_place_m: float) -> list[tuple]:
    top_score = max(score for _, score, _, _ in found)
    best = [item for item in found if item[1] >= top_score - 1e-6]

    hinted = category_hints(title)
    by_category = [item for item in best if item[0].category in hinted]
    if by_category:
        best = by_category

    best.sort(key=lambda item: item[3])
    first = best[0][0]
    distinct = [item for item in best
                if distance_m(item[0].latitude, item[0].longitude,
                              first.latitude, first.longitude) > same_place_m]
    return [best[0], *distinct]


def _link(reference, place, score, variant, distance, confidence, candidates) -> Link:
    evidence = {
        "title": reference.title,
        "matched_name": variant,
        "distance_m": round(distance),
        "candidates": candidates,
    }
    return Link(reference.reference_id, place.place_id, confidence, round(score, 1), evidence)
