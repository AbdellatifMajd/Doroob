"""Nettoyage du catalogue au chargement.

1. Doublons OpenStreetMap : un même lieu saisi deux fois (ex. « Bab Ghemat », deux points à 4 m).
   Même nom et même type à moins de 300 m → un seul lieu, le plus complet (popularité, Wikidata,
   contour plutôt que simple point).
2. Lieux situés à l'intérieur d'un autre, avec la même entrée : présentés avec le lieu principal
   (« includes ») au lieu d'être recommandés séparément.

Les identifiants fusionnés restent valables : ils renvoient vers le lieu gardé.
"""

from app.geo import distance_km
from app.search import normalize

DUPLICATE_RADIUS_KM = 0.3

# lieu intérieur → lieu principal
INSIDE = {
    "way/131716196": "way/41922120",   # Berber Museum (musée Pierre Bergé des arts berbères) → Jardin Majorelle
}


def _rank(place: dict) -> tuple:
    return (place["popularity"], bool(place.get("wikidata")), not place["id"].startswith("node/"))


def merge_places(places: list[dict]) -> tuple[list[dict], dict[str, str]]:
    """→ (lieux gardés, dans l'ordre d'origine ; {identifiant fusionné: identifiant gardé})."""
    aliases: dict[str, str] = {}
    groups: dict[tuple, list[dict]] = {}

    for place in sorted(places, key=_rank, reverse=True):
        key = (normalize(place["name"]), place["kind"])
        twin = next(
            (other for other in groups.get(key, [])
             if distance_km(place["lat"], place["lon"], other["lat"], other["lon"]) <= DUPLICATE_RADIUS_KM),
            None,
        )
        if twin:
            aliases[place["id"]] = twin["id"]
        else:
            groups.setdefault(key, []).append(place)

    kept = {place["id"]: place for group in groups.values() for place in group}

    for inner_id, main_id in INSIDE.items():
        inner_id, main_id = aliases.get(inner_id, inner_id), aliases.get(main_id, main_id)
        if inner_id in kept and main_id in kept:
            inner = kept.pop(inner_id)
            aliases[inner_id] = main_id
            kept[main_id]["includes"] = [*kept[main_id].get("includes", []), inner["name"]]

    # Fusions en chaîne (doublon d'un lieu intérieur) → toujours vers un lieu gardé
    for alias, target in aliases.items():
        while target not in kept:
            target = aliases[target]
        aliases[alias] = target

    return [place for place in places if place["id"] in kept], aliases
