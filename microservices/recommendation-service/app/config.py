"""Configuration du service de recommandation, lue depuis les variables d'environnement."""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = SERVICE_DIR / "data"

# Questionnaire partagé (source unique des tags proposés au voyageur)
DEFAULT_QUESTIONNAIRE_PATH = SERVICE_DIR.parents[1] / "shared" / "questionnaire" / "travel_preferences.json"

# Place Jemaa el-Fna : centre de référence pour les distances
CITY_CENTER = (31.6258, -7.9891)

# Zone importée depuis OpenStreetMap : Marrakech, désert d'Agafay, vallée de l'Ourika, Imlil
# (sud, ouest, nord, est)
IMPORT_BBOX = (31.05, -8.45, 31.85, -7.55)

USER_AGENT = "DoroobRecommendationService/0.1"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    questionnaire_path: Path
    overpass_url: str
    # Wikimedia refuse (403) les requêtes dont le User-Agent ne donne pas de contact (URL ou e-mail) :
    # https://meta.wikimedia.org/wiki/User-Agent_policy — sans contact, pas de photos.
    wikimedia_contact: str | None = None
    # Serveur OSRM (profil piéton) pour les itinéraires dans l'application
    routing_url: str = "https://routing.openstreetmap.de/routed-foot"
    http_timeout_s: float = 30.0

    @property
    def wikimedia_user_agent(self) -> str | None:
        if not self.wikimedia_contact:
            return None
        return f"{USER_AGENT} ({self.wikimedia_contact}; Marrakech travel recommendations)"

    @property
    def places_path(self) -> Path:
        return self.data_dir / "places.json"

    @property
    def photos_cache_path(self) -> Path:
        return self.data_dir / "photos.json"

    @property
    def details_cache_path(self) -> Path:
        return self.data_dir / "details.json"

    @property
    def enrichment_path(self) -> Path:
        return self.data_dir / "enrichment.json"


@lru_cache
def get_settings() -> Settings:
    return Settings(
        data_dir=Path(os.getenv("RECOMMENDATION_DATA_DIR") or DEFAULT_DATA_DIR),
        questionnaire_path=Path(os.getenv("QUESTIONNAIRE_PATH") or DEFAULT_QUESTIONNAIRE_PATH),
        overpass_url=os.getenv("OVERPASS_URL") or "https://overpass-api.de/api/interpreter",
        wikimedia_contact=(os.getenv("WIKIMEDIA_CONTACT") or "").strip() or None,
        routing_url=os.getenv("ROUTING_URL") or "https://routing.openstreetmap.de/routed-foot",
    )
