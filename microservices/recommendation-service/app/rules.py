"""Table de correspondance : tags du questionnaire → effet sur les lieux OpenStreetMap.

Trois familles :
  - EXCLUDE    : le lieu EST ce que le voyageur refuse (un bar pour « alcohol ») → retiré ;
  - PENALTY    : le lieu a PROBABLEMENT ce défaut (foule, marche...) → descend dans le classement ;
  - ITINERARY  : contrainte sur le voyage, pas sur un lieu (réveil tôt, rythme) → renvoyée telle
                 quelle pour la future planification d'itinéraire.

Pour ajouter une règle : une entrée dans RULES (lieux) ou ITINERARY_CONSTRAINTS (voyage).
"""

import re
from dataclasses import dataclass
from typing import Callable

EXCLUDE = "exclude"
PENALTY = "penalty"


@dataclass(frozen=True)
class Rule:
    id: str
    tags: frozenset[str]              # tags du questionnaire qui déclenchent la règle
    effect: str                       # EXCLUDE | PENALTY
    weight: float                     # points retirés (PENALTY uniquement)
    reason: str                       # explication renvoyée avec le lieu
    matches: Callable[[dict], bool]   # place -> bool
    # Tags exigés EN PLUS (tous) : pour un tag partagé par plusieurs options du questionnaire
    also_requires: frozenset[str] = frozenset()


def _tag(place: dict, key: str) -> str:
    return str(place["tags"].get(key, "")).lower()


def _name_has(place: dict, pattern: str) -> bool:
    text = " ".join([place["name"], *place.get("names", {}).values()]).lower()
    return re.search(pattern, text) is not None


def _serves_alcohol(place: dict) -> bool:
    # Seul un tag explicite compte : la plupart des restaurants n'indiquent rien (≠ « sans alcool »).
    return (
        place["category"] in ("bar", "nightclub", "casino")
        or _tag(place, "bar") == "yes"
        or _tag(place, "drink:alcohol") in ("yes", "served")
        or _tag(place, "alcohol") in ("yes", "served")
    )


def _in_desert(place: dict) -> bool:
    return (
        place["zone"] == "desert"
        or _tag(place, "natural") in ("desert", "sand")
        or _name_has(place, r"agafay|d[ée]sert")
    )


def _is_crowded(place: dict) -> bool:
    # Foule = sites très connus EN VILLE (le Toubkal est célèbre mais pas bondé)
    return (
        _name_has(place, r"jemaa|jamaa|djemaa|fna")
        or place["category"] == "souk"
        or (place["kind"] == "visit" and place["popularity"] >= 6 and place["zone"] in ("medina", "city"))
    )


def _is_monument(place: dict) -> bool:
    # OSM classe parfois les palais ou médersas en « attraction » sans tag historic
    return (
        place["category"] == "monument"
        or bool(_tag(place, "historic"))
        or (place["kind"] == "visit" and _name_has(
            place, r"palace|palais|madrasa|medersa|tomb|tombeau|mosque|mosquée|kasbah|koubba|qubba|bab "))
    )


RULES: list[Rule] = [
    # --- Exclusions : le lieu correspond exactement à un refus -----------------------------
    Rule("alcohol", frozenset({"alcohol"}), EXCLUDE, 0,
         "Serves alcohol", _serves_alcohol),
    Rule("nightlife", frozenset({"nightlife"}), EXCLUDE, 0,
         "Nightlife venue", lambda p: p["category"] in ("nightclub", "casino", "bar")),
    Rule("museums", frozenset({"museums"}), EXCLUDE, 0,
         "Museum or gallery", lambda p: p["category"] == "museum"),
    Rule("monuments", frozenset({"monuments"}), EXCLUDE, 0,
         "Monument or historic site", _is_monument),
    Rule("souks", frozenset({"souks", "shopping", "haggling"}), EXCLUDE, 0,
         "Souk or shopping", lambda p: p["category"] in ("souk", "shop") or _name_has(p, r"\bsouk")),
    Rule("hostels", frozenset({"shared-rooms", "lack-of-privacy"}), EXCLUDE, 0,
         "Hostel with shared rooms", lambda p: p["category"] == "hostel"),
    Rule("riads", frozenset({"riads"}), EXCLUDE, 0,
         "Traditional riad", lambda p: p["category"] == "riad"),
    Rule("medina_stay", frozenset({"medina", "stairs"}), EXCLUDE, 0,
         "Accommodation inside the medina",
         lambda p: p["kind"] == "stay" and p["zone"] == "medina"),
    Rule("camping", frozenset({"camping"}), EXCLUDE, 0,
         "Camping or bivouac", lambda p: p["category"] == "camping" or _name_has(p, r"bivouac|camp\b")),
    # « desert » vient aussi de l'option « Bivouac and camping » : exclusion seulement avec
    # « heat » (option « Desert and intense heat »), sinon simple pénalité (plus bas).
    Rule("desert", frozenset({"desert"}), EXCLUDE, 0,
         "In the desert", _in_desert, also_requires=frozenset({"heat"})),
    Rule("mountains", frozenset({"mountains", "altitude"}), EXCLUDE, 0,
         "In the mountains",
         lambda p: p["zone"] == "mountains" or _tag(p, "natural") in ("peak", "valley", "gorge")),
    Rule("animals", frozenset({"animals", "camels", "horses"}), EXCLUDE, 0,
         "Animal rides",
         lambda p: p["category"] == "animal_activity"
         or _name_has(p, r"camel|chameau|dromadaire|cal[èe]che|horse|cheval|[ée]questre")),
    Rule("thrills", frozenset({"thrills", "speed", "risk"}), EXCLUDE, 0,
         "Thrill activity",
         lambda p: p["category"] == "thrill_activity"
         or _name_has(p, r"quad|buggy|montgolfi|balloon|zip ?line|tyrolienne|karting|parapente")),

    # --- Pénalités : le lieu a probablement ce défaut ---------------------------------------
    # Pénalité forte : elle doit faire passer les sites bondés derrière des lieux plus calmes
    Rule("crowds", frozenset({"crowds", "mass-tourism", "noise", "waiting"}), PENALTY, 6,
         "Very popular place, often crowded", _is_crowded),
    Rule("desert_soft", frozenset({"desert"}), PENALTY, 2,
         "In the desert", _in_desert),
    Rule("low_budget_stay", frozenset({"low-budget", "basic-comfort"}), PENALTY, 2,
         "Basic comfort", lambda p: p["category"] in ("hostel", "camping")),
    Rule("remote", frozenset({"isolation", "rural"}), PENALTY, 3,
         "Far from the city (more than 15 km)", lambda p: p["distance_km"] > 15),
    Rule("long_journey", frozenset({"long-journeys", "car"}), PENALTY, 3,
         "Long drive (more than 30 km)", lambda p: p["distance_km"] > 30),
    Rule("outdoors", frozenset({"outdoors", "heat"}), PENALTY, 1.5,
         "Outdoors, exposed to the heat",
         lambda p: p["category"] in ("garden", "nature", "viewpoint") or p["zone"] in ("desert", "mountains")),
    Rule("walking", frozenset({"physical-effort", "walking"}), PENALTY, 2,
         "Requires walking or effort",
         lambda p: p["category"] in ("nature",) or _tag(p, "natural") == "peak"
         or _name_has(p, r"hike|trek|randonn|cascade|waterfall")),
]

# Contraintes sur le voyage : pas de lieu à retirer, à appliquer lors du planning.
ITINERARY_CONSTRAINTS: dict[str, str] = {
    "early-wake-up": "No activity starting before 8 a.m.",
    "busy-schedule": "Leave free time between visits; few activities per day.",
    "fatigue": "Keep a relaxed pace.",
    "groups": "Prefer private or small-group visits.",
    "guided-tours": "Prefer self-guided visits.",
    "public-transport": "Plan travel by taxi or private transfer.",
    "winding-roads": "Avoid mountain roads.",
    "long-journeys": "Keep travel times short (under 3 hours a day).",
    "car": "Limit car journeys.",
    "heat": "Plan outdoor visits early in the morning or late in the afternoon.",
    "waiting": "Book tickets in advance to avoid queues.",
    "stairs": "Prefer accommodation with an elevator or on the ground floor.",
}


def rules_for(tags: set[str]) -> list[Rule]:
    """Règles actives ; une exclusion l'emporte sur la pénalité de même nom (desert / desert_soft)."""
    active = [rule for rule in RULES if rule.tags & tags and rule.also_requires <= tags]
    excluded_ids = {rule.id for rule in active if rule.effect == EXCLUDE}
    return [rule for rule in active if not (rule.id.endswith("_soft") and rule.id[:-5] in excluded_ids)]


def known_tags() -> set[str]:
    tags = set(ITINERARY_CONSTRAINTS)
    for rule in RULES:
        tags |= rule.tags
    return tags
