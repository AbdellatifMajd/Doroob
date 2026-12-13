"""Distances et zones approximatives autour de Marrakech.

Les zones sont volontairement simples (contour de la médina, rectangles) : assez précises pour écarter
« le désert » ou « la montagne », pas pour du calcul d'itinéraire.
"""

from math import asin, cos, radians, sin, sqrt

from app.config import CITY_CENTER

# Contour approximatif des remparts de la médina (latitude, longitude), sens horaire depuis Bab el Khemis
MEDINA_POLYGON = [
    (31.6435, -7.9840), (31.6380, -7.9770), (31.6320, -7.9745), (31.6225, -7.9740),
    (31.6150, -7.9790), (31.6080, -7.9860), (31.6110, -7.9920), (31.6170, -7.9930),
    (31.6215, -8.0010), (31.6300, -8.0030), (31.6345, -7.9990), (31.6400, -7.9890),
]

# (sud, ouest, nord, est)
AGAFAY_DESERT_BBOX = (31.38, -8.30, 31.52, -8.08)     # désert d'Agafay (approx.)
HIGH_ATLAS_SOUTH_OF_LAT = 31.42                        # Ourika, Imlil, Asni : au sud de cette latitude


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance à vol d'oiseau (formule de haversine)."""
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(a))


def distance_from_center_km(lat: float, lon: float) -> float:
    return distance_km(CITY_CENTER[0], CITY_CENTER[1], lat, lon)


def in_bbox(lat: float, lon: float, bbox: tuple[float, float, float, float]) -> bool:
    south, west, north, east = bbox
    return south <= lat <= north and west <= lon <= east


def in_polygon(lat: float, lon: float, polygon: list[tuple[float, float]]) -> bool:
    """Test du rayon (ray casting)."""
    inside = False
    j = len(polygon) - 1
    for i, (lat_i, lon_i) in enumerate(polygon):
        lat_j, lon_j = polygon[j]
        if (lon_i > lon) != (lon_j > lon) and lat < (lat_j - lat_i) * (lon - lon_i) / (lon_j - lon_i) + lat_i:
            inside = not inside
        j = i
    return inside


def zone_of(lat: float, lon: float) -> str:
    """medina | city | desert | mountains | countryside"""
    if in_polygon(lat, lon, MEDINA_POLYGON):
        return "medina"
    if in_bbox(lat, lon, AGAFAY_DESERT_BBOX):
        return "desert"
    if lat < HIGH_ATLAS_SOUTH_OF_LAT:
        return "mountains"
    if distance_from_center_km(lat, lon) <= 8:
        return "city"
    return "countryside"
