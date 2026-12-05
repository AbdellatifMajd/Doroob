"""Configuration du service de reconnaissance, lue dans .env (valeurs par défaut ci-dessous)."""
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Les chemins relatifs partent du dossier du service, d'où que soit lancé uvicorn
SERVICE_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Rules:
    """Seuils de décision PROVISOIRES : à calibrer sur les scores réels.

    Sources possibles : les logs des tests réels, ou benchmark_megaloc.py (outil facultatif).
    """

    no_match_score: float = 0.35     # en dessous : aucune correspondance
    medium_score: float = 0.45       # à partir de : confiance moyenne
    high_score: float = 0.60         # à partir de : confiance élevée...
    min_support_high: int = 2        # ...si au moins 2 références confirment le lieu
    score_margin: float = 0.05       # écart de score qui rend un autre lieu crédible
    place_radius_m: float = 100.0    # références à moins de 100 m = même lieu
    max_area_radius_m: float = 500.0 # au-delà, la zone probable n'aide plus le touriste

    def __post_init__(self):
        if not self.no_match_score <= self.medium_score <= self.high_score:
            raise ValueError("Seuils incohérents : no_match <= medium <= high attendu")


@dataclass(frozen=True)
class Settings:
    index_path: Path = SERVICE_DIR / "data" / "megaloc.index"
    top_k: int = 10
    max_upload_bytes: int = 10 * 1024 * 1024
    image_url_ttl_s: int = 3600
    cors_origins: tuple[str, ...] = ("*",)
    debug: bool = False
    rules: Rules = field(default_factory=Rules)


def load_settings() -> Settings:
    return Settings(
        index_path=_service_path(os.getenv("VPR_INDEX_PATH", "data/megaloc.index")),
        top_k=_env("VPR_TOP_K", 10),
        max_upload_bytes=_env("VPR_MAX_UPLOAD_MB", 10) * 1024 * 1024,
        image_url_ttl_s=_env("VPR_IMAGE_URL_TTL_S", 3600),
        cors_origins=tuple(_split(os.getenv("VPR_CORS_ORIGINS", "*"))),
        debug=os.getenv("VPR_DEBUG", "false").lower() == "true",
        rules=load_rules(),
    )


def load_rules() -> Rules:
    """Chaque seuil peut être surchargé par VPR_<NOM>, par exemple VPR_HIGH_SCORE=0.65."""
    defaults = asdict(Rules())
    return Rules(**{name: _env(f"VPR_{name.upper()}", value) for name, value in defaults.items()})


def _env(name, default):
    raw = os.getenv(name, "").strip()
    return type(default)(raw) if raw else default


def _service_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else SERVICE_DIR / path


def _split(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]
