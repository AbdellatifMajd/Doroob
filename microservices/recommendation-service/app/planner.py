"""Génération d'un plan de séjour jour par jour.

Entrées : tags à éviter (questionnaire), nombre de jours, lieux choisis par le voyageur (facultatif).

1. Rythme tiré du questionnaire : « busy-schedule » / « fatigue » → 3 visites par jour au lieu de 4 ;
   « heat » → visites en plein air le matin ; « long-journeys », « car », « winding-roads » → pas
   d'excursion ajoutée (celles choisies par le voyageur restent).
2. Lieux choisis : TOUS inclus. Un hébergement choisi devient le point de départ de chaque journée.
3. Complément : meilleurs lieux recommandés (mêmes règles que POST /recommendations).
4. Lieux à plus de 20 km : journée d'excursion. Les autres sont regroupés par quartier (un groupe
   par jour), puis ordonnés pour limiter les trajets (plus proche voisin depuis le point de départ).
5. Déjeuner et dîner : restaurant recommandé le plus proche (les restaurants choisis d'abord).
"""

import math
from dataclasses import dataclass
from datetime import date, timedelta

from app.config import CITY_CENTER
from app.geo import distance_km

EXCURSION_KM = 20.0

# Durée de visite (minutes) par catégorie
VISIT_MINUTES = {
    "museum": 90, "monument": 60, "garden": 75, "nature": 240, "viewpoint": 30, "souk": 90,
    "shop": 45, "hammam_spa": 120, "attraction": 75, "zoo": 120, "thrill_activity": 150,
    "animal_activity": 90,
}
OUTDOOR = {"garden", "nature", "viewpoint", "zoo", "thrill_activity", "animal_activity"}
MEAL_MINUTES = {"lunch": 75, "dinner": 90}
LUNCH_AT, DINNER_AT = 12 * 60 + 30, 19 * 60 + 30

ZONE_TITLES = {
    "medina": "The medina",
    "city": "Modern Marrakech",
    "countryside": "Around Marrakech",
    "desert": "Agafay desert",
    "mountains": "Atlas mountains",
}


@dataclass(frozen=True)
class Pace:
    visits_per_day: int
    start_minute: int
    outdoor_morning: bool
    allow_auto_excursion: bool
    relaxed: bool


def pace_from_tags(tags: set[str], days: int) -> Pace:
    relaxed = bool(tags & {"busy-schedule", "fatigue"})
    return Pace(
        visits_per_day=3 if relaxed else 4,
        start_minute=9 * 60 + (30 if relaxed else 0),
        outdoor_morning="heat" in tags,
        allow_auto_excursion=days >= 3 and not tags & {"long-journeys", "car", "winding-roads", "isolation"},
        relaxed=relaxed,
    )


def travel(km: float) -> dict:
    """À pied jusqu'à 1,5 km (détours compris), sinon en taxi."""
    if km <= 1.5:
        return {"mode": "walk", "km": round(km, 2), "minutes": max(3, round(km * 1.3 / 4.5 * 60))}
    speed = 25 if km <= 10 else 45          # en ville / sur route
    return {"mode": "taxi", "km": round(km, 2), "minutes": round(10 + km * 1.3 / speed * 60)}


def _km(a: dict, b: dict) -> float:
    return distance_km(a["lat"], a["lon"], b["lat"], b["lon"])


def _hhmm(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


# ----------------------------------------------------------------------
# Regroupement par quartier
# ----------------------------------------------------------------------

def _group_by_area(items: list[dict], groups: int) -> list[list[dict]]:
    """Répartit les lieux en `groups` journées équilibrées, chacune dans un même secteur."""
    if groups <= 0:
        return []
    if not items:
        return [[] for _ in range(groups)]

    # Graines : le premier lieu (le plus important), puis à chaque fois le plus éloigné des graines
    seeds = [items[0]]
    while len(seeds) < min(groups, len(items)):
        seeds.append(max(items, key=lambda item: min(_km(item, seed) for seed in seeds)))

    capacity = math.ceil(len(items) / groups)
    days = [[] for _ in range(groups)]
    centers = seeds + [seeds[0]] * (groups - len(seeds))
    for item in items:                                   # ordre d'importance : choix d'abord
        order = sorted(range(groups), key=lambda index: _km(item, centers[index]))
        target = next((index for index in order if len(days[index]) < capacity), order[0])
        days[target].append(item)
    return days


def _route_order(items: list[dict], start: dict, outdoor_first: bool) -> list[dict]:
    """Plus proche voisin depuis le point de départ (lieux en plein air d'abord s'il fait chaud)."""
    ordered, remaining, current = [], list(items), start
    for phase in ((True, False) if outdoor_first else (None,)):
        pending = [item for item in remaining if phase is None or (item["category"] in OUTDOOR) == phase]
        while pending:
            nearest = min(pending, key=lambda item: _km(current, item))
            pending.remove(nearest)
            remaining.remove(nearest)
            ordered.append(nearest)
            current = nearest
    return ordered


# ----------------------------------------------------------------------
# Plan
# ----------------------------------------------------------------------

class MealPicker:
    def __init__(self, selected_eats: list[dict], candidates: list[dict]):
        self.selected = list(selected_eats)
        self.candidates = [place for place in candidates if place["id"] not in {p["id"] for p in selected_eats}]
        self.used: set[str] = set()

    def pick(self, near: dict, meal: str, max_km: float) -> dict | None:
        # Un restaurant choisi par le voyageur, s'il est à une distance raisonnable
        for place in sorted(self.selected, key=lambda p: _km(near, p)):
            if place["id"] not in self.used and _km(near, place) <= max(max_km, 5):
                self.used.add(place["id"])
                return place
        pool = [
            place for place in self.candidates
            if place["id"] not in self.used and _km(near, place) <= max_km
            and (meal == "lunch" or place["category"] != "cafe")
        ]
        if not pool:
            return None
        best = min(pool, key=lambda p: _km(near, p) - 0.15 * p.get("score", 0))
        self.used.add(best["id"])
        return best

    def leftovers(self) -> list[dict]:
        return [place for place in self.selected if place["id"] not in self.used]


def build_plan(
    pool: dict[str, list[dict]],
    selected: list[dict],
    tags: set[str],
    days: int,
    start_date: date | None = None,
) -> dict:
    """pool : lieux recommandés par catégorie ({"visit": [...], "eat": [...], "stay": [...]}), classés."""
    pace = pace_from_tags(tags, days)
    selected_ids = {place["id"] for place in selected}
    for place in selected:
        place["selected"] = True

    stays = [place for place in selected if place["kind"] == "stay"]
    base = stays[0] if stays else None
    start_point = base or {"lat": CITY_CENTER[0], "lon": CITY_CENTER[1]}

    chosen_visits = [place for place in selected if place["kind"] == "visit"]
    chosen_eats = [place for place in selected if place["kind"] == "eat"]
    candidates = [place for place in pool.get("visit", []) if place["id"] not in selected_ids]

    # --- Excursions (plus de 20 km) : une journée chacune --------------------------------
    excursions = [place for place in chosen_visits if place["distance_km"] > EXCURSION_KM]
    if pace.allow_auto_excursion and not excursions:
        auto = next((place for place in candidates if place["distance_km"] > EXCURSION_KM), None)
        if auto:
            excursions.append(auto)
    excursion_days = min(len(excursions), days - 1 if days > 1 else 1)

    # --- Journées en ville : choix + compléments ------------------------------------------
    city_days = days - excursion_days
    city_chosen = [place for place in chosen_visits if place["distance_km"] <= EXCURSION_KM]
    city_items = list(city_chosen)
    seen_names = {place["name"].lower() for place in city_items + excursions}
    for place in candidates:
        if len(city_items) >= city_days * pace.visits_per_day:
            break
        if place["distance_km"] <= EXCURSION_KM and place["name"].lower() not in seen_names:
            city_items.append(place)
            seen_names.add(place["name"].lower())

    day_groups = _group_by_area(city_items, city_days)
    # Excursions en trop (plus que de jours) : regroupées avec la plus proche
    exc_groups = [[place] for place in excursions[:excursion_days]]
    for place in excursions[excursion_days:]:
        min(exc_groups, key=lambda group: _km(group[0], place)).append(place)
    if city_days == 0 and city_items:
        exc_groups[-1].extend(city_items)

    meals = MealPicker(chosen_eats, pool.get("eat", []))
    plan_days = []
    all_groups = [(group, False) for group in day_groups] + [(group, True) for group in exc_groups]
    for index, (group, is_excursion) in enumerate(all_groups, start=1):
        ordered = _route_order(group, start_point, pace.outdoor_morning)
        plan_days.append(_schedule_day(index, ordered, is_excursion, start_point, base, meals, pace, start_date))

    # Restaurants choisis pas encore placés (trop loin des visites) : ils remplacent un repas
    # proposé automatiquement, le dîner du jour le plus proche de préférence.
    for place in meals.leftovers():
        replaceable = [
            (day, item) for day in plan_days for item in day["items"]
            if item["type"] == "meal" and not item["selected"]
        ]
        if not replaceable:
            break
        day, item = min(replaceable, key=lambda pair: (_km(place, pair[0]["_center"]), pair[1]["meal"] != "dinner"))
        item.update(place=place, selected=True, travel=None)
        meals.used.add(place["id"])

    included = {item["place"]["id"] for day in plan_days for item in day["items"] if item.get("place")}
    if base:
        included.add(base["id"])
    for day in plan_days:
        day.pop("_center", None)

    return {
        "days": plan_days,
        "base": base,
        "pace": {
            "visits_per_day": pace.visits_per_day,
            "relaxed": pace.relaxed,
            "outdoor_in_the_morning": pace.outdoor_morning,
            "excursions": excursion_days,
        },
        "summary": {
            "selected": len(selected),
            "selected_included": len(selected_ids & included),
            "added": len(included - selected_ids),
        },
    }


def _meal_item(meal: str, place: dict | None, travel_info: dict | None, start: int) -> dict:
    return {
        "type": "meal", "meal": meal, "start": _hhmm(start), "end": _hhmm(start + MEAL_MINUTES[meal]),
        "duration_min": MEAL_MINUTES[meal], "travel": travel_info, "place": place,
        "selected": bool(place and place.get("selected")),
    }


def _schedule_day(number, places, is_excursion, start_point, base, meals, pace, start_date) -> dict:
    items, clock, current = [], (8 * 60 if is_excursion else pace.start_minute), start_point
    lunch_after = max(1, math.ceil(len(places) / 2)) if not is_excursion else 1
    had_lunch = False

    def add_meal(meal: str, earliest: int) -> None:
        nonlocal clock, current
        far_away = is_excursion and _km(current, start_point) > EXCURSION_KM
        place = meals.pick(current, meal, 15 if far_away else 2.0)
        trip = travel(_km(current, place)) if place else None
        clock = max(clock + (trip["minutes"] if trip else 0), earliest)
        items.append(_meal_item(meal, place, trip, clock))
        clock += MEAL_MINUTES[meal]
        if place:
            current = place

    for position, place in enumerate(places, start=1):
        trip = travel(_km(current, place))
        clock += trip["minutes"]
        duration = VISIT_MINUTES.get(place["category"], 60) + 30 * len(place.get("includes", []))
        if is_excursion and position == 1:
            duration = max(duration, 180)
        items.append({
            "type": "visit", "start": _hhmm(clock), "end": _hhmm(clock + duration), "duration_min": duration,
            "travel": trip, "place": place, "selected": bool(place.get("selected")),
        })
        clock += duration
        current = place
        if position == lunch_after and not had_lunch:
            add_meal("lunch", LUNCH_AT)
            had_lunch = True

    if not had_lunch:
        add_meal("lunch", LUNCH_AT)
    if is_excursion and places:
        # Retour à Marrakech avant le dîner
        back = travel(_km(current, start_point))
        items.append({"type": "return", "start": _hhmm(clock), "end": _hhmm(clock + back["minutes"]),
                      "duration_min": back["minutes"], "label": "Back to Marrakech", "travel": back,
                      "place": None, "selected": False})
        clock += back["minutes"]
        current = start_point
    if pace.relaxed and clock < 17 * 60:
        items.append({"type": "break", "start": _hhmm(clock), "end": _hhmm(clock + 90),
                      "duration_min": 90, "label": "Free time / rest", "travel": None, "place": None,
                      "selected": False})
        clock += 90
    add_meal("dinner", DINNER_AT)

    zones = [place["zone"] for place in places]
    main_zone = max(set(zones), key=zones.count) if zones else (base or {}).get("zone", "medina")
    names = ", ".join(place["name"] for place in places[:2])
    title = (f"Excursion: {places[0]['name']}" if is_excursion and places
             else f"{ZONE_TITLES.get(main_zone, 'Marrakech')}" + (f": {names}" if names else ""))
    center = places[len(places) // 2] if places else start_point

    return {
        "day": number,
        "date": (start_date + timedelta(days=number - 1)).isoformat() if start_date else None,
        "title": title,
        "zone": main_zone,
        "excursion": is_excursion,
        "start_from": base["name"] if base else "Jemaa el-Fna",
        "items": items,
        "_center": center,
    }
