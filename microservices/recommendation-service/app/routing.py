"""Itinéraire à pied entre deux points, calculé par un serveur OSRM (données OpenStreetMap).

Par défaut : serveur public de la FOSSGIS (profil piéton), gratuit mais à usage raisonnable
(https://routing.openstreetmap.de/about.html). Pour la production, héberger son propre OSRM
(extrait Maroc de Geofabrik) et définir ROUTING_URL.

L'application ne contacte jamais le serveur de routage directement : elle passe par ce service.
"""

import httpx

from app.config import USER_AGENT

# Instructions lisibles à partir des manœuvres OSRM
MODIFIERS = {
    "left": "Turn left", "right": "Turn right", "slight left": "Bear left", "slight right": "Bear right",
    "sharp left": "Turn sharp left", "sharp right": "Turn sharp right", "straight": "Continue straight",
    "uturn": "Make a U-turn",
}


class RouteNotFound(Exception):
    pass


def _instruction(step: dict) -> str:
    maneuver = step.get("maneuver", {})
    kind, modifier = maneuver.get("type"), maneuver.get("modifier")
    street = step.get("name") or ""
    on_street = f" onto {street}" if street else ""

    if kind == "depart":
        return f"Head out{' on ' + street if street else ''}"
    if kind == "arrive":
        return "You have arrived"
    if kind in ("roundabout", "rotary"):
        exit_number = maneuver.get("exit")
        if exit_number:
            return f"At the roundabout, take exit {exit_number}{on_street}"
        return f"Go through the roundabout{on_street}"
    if kind == "continue" or modifier == "straight":
        return f"Continue{' on ' + street if street else ' straight'}"
    return f"{MODIFIERS.get(modifier, 'Continue')}{on_street}"


async def walking_route(base_url: str, start: tuple[float, float], end: tuple[float, float],
                        timeout_s: float = 20.0) -> dict:
    """start, end : (lat, lon). Renvoie distance, durée, tracé [[lat, lon], ...] et étapes."""
    coordinates = f"{start[1]},{start[0]};{end[1]},{end[0]}"
    async with httpx.AsyncClient(timeout=timeout_s, headers={"User-Agent": USER_AGENT}) as client:
        response = await client.get(f"{base_url.rstrip('/')}/route/v1/foot/{coordinates}", params={
            "overview": "full", "geometries": "geojson", "steps": "true",
        })
    if response.status_code == 400:
        raise RouteNotFound(response.json().get("message", "No route"))
    response.raise_for_status()
    data = response.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RouteNotFound(data.get("message") or data.get("code") or "No route")

    route = data["routes"][0]
    steps = [
        {
            "instruction": _instruction(step),
            "distance_m": round(step.get("distance", 0)),
            "street": step.get("name") or None,
        }
        for leg in route.get("legs", []) for step in leg.get("steps", [])
    ]
    return {
        "distance_m": round(route["distance"]),
        "duration_s": round(route["duration"]),
        # GeoJSON est en [lon, lat] : l'application attend [lat, lon]
        "coordinates": [[lat, lon] for lon, lat in route["geometry"]["coordinates"]],
        "steps": steps,
        "attribution": "Route © OpenStreetMap contributors, OSRM",
    }
