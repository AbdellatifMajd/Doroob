"""Références retrouvées par FAISS, complétées par PostgreSQL : position, provenance, lieux."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class PlaceLink:
    """Lieu du catalogue (table places) associé à une référence (table reference_place_links)."""

    place_id: int
    name: str
    category: str
    latitude: float
    longitude: float
    source: str = "osm"
    external_id: str = ""
    names: dict = field(default_factory=dict)  # nom par langue : {"fr": "...", "en": "..."}
    method: str = "title_match"
    confidence: str = "MEDIUM"  # HIGH, MEDIUM ou LOW
    status: str = "auto"        # auto, validated ou rejected

    @property
    def label(self) -> str:
        """Nom lisible dans les logs (le nom principal OSM peut être en arabe)."""
        return self.names.get("fr") or self.names.get("en") or self.name

    @property
    def usable(self) -> bool:
        """Assez sûr pour nommer un lieu : validé, ou automatique avec une confiance >= MEDIUM."""
        if self.status == "validated":
            return True
        return self.status == "auto" and self.confidence in ("HIGH", "MEDIUM")


@dataclass(frozen=True)
class Candidate:
    reference_id: int
    score: float               # similarité cosinus MegaLoc, jamais une probabilité
    latitude: float            # géotag de la photo de référence (position de l'appareil)
    longitude: float
    source: str = ""
    external_id: str = ""
    storage_key: str | None = None
    metadata: dict | None = None
    compass_angle: float | None = None
    same_spot_count: int | None = None  # photos du même auteur au même géotag (>= 2 : partagé)
    places: tuple[PlaceLink, ...] = ()
