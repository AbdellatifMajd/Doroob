"""Calcul des recommandations : exclusions, pénalités, classement.

score = popularité du lieu − somme des pénalités
Un lieu touché par une règle EXCLUDE n'apparaît pas du tout.
"""

from collections import Counter
from dataclasses import dataclass, field

from app.rules import EXCLUDE, ITINERARY_CONSTRAINTS, PENALTY, known_tags, rules_for

KINDS = ("visit", "eat", "stay")


@dataclass
class RecommendationResult:
    results: dict[str, list[dict]]
    applied_rules: list[dict]
    itinerary_constraints: list[dict]
    unknown_tags: list[str]
    stats: dict = field(default_factory=dict)


def recommend(
    places: list[dict],
    avoid_tags: set[str],
    kinds: tuple[str, ...] = KINDS,
    limit_per_kind: int = 10,
) -> RecommendationResult:
    active_rules = rules_for(avoid_tags)
    exclusions = [rule for rule in active_rules if rule.effect == EXCLUDE]
    penalties = [rule for rule in active_rules if rule.effect == PENALTY]

    excluded_by_rule: Counter[str] = Counter()
    penalized_by_rule: Counter[str] = Counter()
    candidates: dict[str, list[dict]] = {kind: [] for kind in kinds}
    considered = 0

    for place in places:
        if place["kind"] not in candidates:
            continue
        considered += 1

        hit = next((rule for rule in exclusions if rule.matches(place)), None)
        if hit is not None:
            excluded_by_rule[hit.id] += 1
            continue

        applied = [rule for rule in penalties if rule.matches(place)]
        for rule in applied:
            penalized_by_rule[rule.id] += 1

        score = place["popularity"] - sum(rule.weight for rule in applied)
        candidates[place["kind"]].append({
            **public_fields(place),
            "score": round(score, 2),
            "penalties": [{"rule": rule.id, "reason": rule.reason, "points": rule.weight} for rule in applied],
        })

    results = {}
    for kind, items in candidates.items():
        items.sort(key=lambda item: (-item["score"], -item["popularity"], item["name"]))
        results[kind] = items[:limit_per_kind]

    return RecommendationResult(
        results=results,
        applied_rules=[
            {
                "rule": rule.id,
                "effect": rule.effect,
                "reason": rule.reason,
                "triggered_by": sorted(rule.tags & avoid_tags),
                "places_affected": (excluded_by_rule if rule.effect == EXCLUDE else penalized_by_rule)[rule.id],
                **({"points": rule.weight} if rule.effect == PENALTY else {}),
            }
            for rule in active_rules
        ],
        itinerary_constraints=[
            {"tag": tag, "constraint": ITINERARY_CONSTRAINTS[tag]}
            for tag in sorted(avoid_tags) if tag in ITINERARY_CONSTRAINTS
        ],
        unknown_tags=sorted(avoid_tags - known_tags()),
        stats={
            "places_considered": considered,
            "excluded": sum(excluded_by_rule.values()),
            "kept": sum(len(items) for items in candidates.values()),
        },
    )


def public_fields(place: dict) -> dict:
    return {
        "id": place["id"],
        "name": place["name"],
        "local_name": place.get("local_name"),
        "names": place.get("names", {}),
        "kind": place["kind"],
        "category": place["category"],
        "lat": place["lat"],
        "lon": place["lon"],
        "distance_km": place["distance_km"],
        "zone": place["zone"],
        "popularity": place["popularity"],
        "wikidata": place.get("wikidata"),
        "includes": place.get("includes", []),   # lieux situés à l'intérieur (même entrée)
        "osm_url": f"https://www.openstreetmap.org/{place['id']}",
    }
