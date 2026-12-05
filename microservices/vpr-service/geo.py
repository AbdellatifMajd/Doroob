"""Calculs géographiques pour de courtes distances, à l'échelle de Marrakech."""
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_M = 6_371_000


# Distance à vol d'oiseau en mètres (formule de haversine)
def distance_m(lat1, lon1, lat2, lon2) -> float:
    phi1, phi2 = radians(lat1), radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = radians(lon2 - lon1)
    h = sin(d_phi / 2) ** 2 + cos(phi1) * cos(phi2) * sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_M * asin(sqrt(h))


# Centre de points (latitude, longitude, poids) proches les uns des autres
def weighted_center(points) -> tuple[float, float]:
    total = sum(weight for _, _, weight in points)
    if total <= 0:
        points = [(lat, lon, 1.0) for lat, lon, _ in points]
        total = len(points)

    latitude = sum(lat * weight for lat, _, weight in points) / total
    longitude = sum(lon * weight for _, lon, weight in points) / total
    return latitude, longitude
