"""Configuration du service, lue depuis les variables d'environnement."""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

# Fichier partagé à la racine du dépôt : source unique de vérité du questionnaire.
DEFAULT_QUESTIONNAIRE_PATH = (
    Path(__file__).resolve().parents[2] / "shared" / "questionnaire" / "travel_preferences.json"
)

# Stockage provisoire des voyages (un fichier JSON par voyage), ignoré par Git.
DEFAULT_TRIPS_DIR = Path(__file__).resolve().parents[1] / "data" / "trips"


@dataclass(frozen=True)
class Settings:
    questionnaire_path: Path
    trips_dir: Path = DEFAULT_TRIPS_DIR
    custom_answers_max_per_question: int = 10
    custom_answer_max_length: int = 500


@lru_cache
def get_settings() -> Settings:
    return Settings(
        questionnaire_path=Path(os.getenv("QUESTIONNAIRE_PATH") or DEFAULT_QUESTIONNAIRE_PATH),
        trips_dir=Path(os.getenv("TRIPS_DIR") or DEFAULT_TRIPS_DIR),
    )
