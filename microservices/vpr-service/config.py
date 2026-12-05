"""Configuration du service et des scripts VPR, lue dans .env (valeurs par défaut ci-dessous).

Tout est validé au chargement : une seule erreur liste toutes les variables fautives,
avant de charger le modèle ou l'index.
"""
import os
from dataclasses import dataclass, field, fields
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Les chemins relatifs partent du dossier du service, d'où que soit lancé le script
SERVICE_DIR = Path(__file__).resolve().parent
DEVICES = ("auto", "mps", "cuda", "cpu")
ENVIRONMENTS = ("development", "production")


class ConfigError(ValueError):
    """Une ou plusieurs variables d'environnement sont invalides."""


@dataclass(frozen=True)
class Rules:
    """Règles de décision PROVISOIRES : à calibrer (README, « Calibrer les seuils »).

    Les scores sont des similarités cosinus MegaLoc, jamais des probabilités.
    """

    no_match_score: float = 0.35       # en dessous : aucune correspondance
    medium_score: float = 0.45         # ressemblance moyenne, minimum pour nommer un lieu
    high_score: float = 0.60           # ressemblance élevée
    min_support_high: int = 2          # sources INDÉPENDANTES nécessaires pour une confiance HIGH
    score_margin: float = 0.05         # écart de score qui rend une autre source aussi crédible
    place_radius_m: float = 100.0      # deux prises de vue à moins de 100 m : même endroit
    max_area_radius_m: float = 500.0   # au-delà, une zone probable n'aide plus le touriste
    max_place_distance_m: float = 1000.0  # distance maximale prise de vue / lieu photographié
    duplicate_similarity: float = 0.95    # deux références plus proches : même photo (doublon)
    min_coordinate_decimals: int = 4      # moins de décimales : coordonnées arrondies, douteuses

    def __post_init__(self):
        problems = self.problems()
        if problems:
            raise ConfigError("Règles de décision incohérentes : " + " ; ".join(problems))

    def problems(self) -> list[str]:
        problems = []
        if not 0 <= self.no_match_score <= self.medium_score <= self.high_score <= 1:
            problems.append("0 <= no_match_score <= medium_score <= high_score <= 1 attendu")
        if not 0 < self.duplicate_similarity <= 1:
            problems.append("duplicate_similarity doit être dans ]0, 1]")
        if self.min_support_high < 1 or not 1 <= self.min_coordinate_decimals <= 7:
            problems.append("min_support_high >= 1 et min_coordinate_decimals"
                            " entre 1 et 7 attendus")
        if min(self.score_margin, self.place_radius_m, self.max_area_radius_m) < 0:
            problems.append("score_margin, place_radius_m et max_area_radius_m"
                            " doivent être positifs")
        if self.max_place_distance_m < self.place_radius_m:
            problems.append("max_place_distance_m doit être >= place_radius_m")
        return problems


@dataclass(frozen=True)
class Settings:
    data_dir: Path = SERVICE_DIR / "data"
    index_path: Path = SERVICE_DIR / "data" / "megaloc.index"
    embeddings_dir: Path = SERVICE_DIR / "data" / "embeddings"
    device: str = "auto"
    environment: str = "development"
    top_k: int = 10
    max_upload_bytes: int = 10 * 1024 * 1024
    image_url_ttl_s: int = 3600
    cors_origins: tuple[str, ...] = ("*",)
    debug: bool = False
    rules: Rules = field(default_factory=Rules)

    @property
    def production(self) -> bool:
        return self.environment == "production"


def load_settings() -> Settings:
    env = _Env()
    rules = _load_rules(env)
    data_dir = env.path("VPR_DATA_DIR", "data")
    settings = Settings(
        data_dir=data_dir,
        index_path=env.path("VPR_INDEX_PATH", data_dir / "megaloc.index"),
        embeddings_dir=env.path("VPR_EMBEDDINGS_DIR", data_dir / "embeddings"),
        device=env.choice("VPR_DEVICE", "auto", DEVICES),
        environment=env.choice("VPR_ENV", "development", ENVIRONMENTS),
        top_k=env.number("VPR_TOP_K", 10, minimum=1),
        max_upload_bytes=env.number("VPR_MAX_UPLOAD_MB", 10, minimum=1) * 1024 * 1024,
        image_url_ttl_s=env.number("VPR_IMAGE_URL_TTL_S", 3600, minimum=60),
        cors_origins=tuple(_split(os.getenv("VPR_CORS_ORIGINS", "*"))),
        debug=env.flag("VPR_DEBUG", False),
        rules=rules or Rules(),
    )
    if env.problems:
        raise ConfigError("Configuration invalide (.env) :\n - " + "\n - ".join(env.problems))
    return settings


def load_rules() -> Rules:
    """Chaque règle peut être surchargée par VPR_<NOM>, par exemple VPR_HIGH_SCORE=0.65."""
    return load_settings().rules


def _load_rules(env: "_Env") -> Rules | None:
    values = {rule.name: env.number(f"VPR_{rule.name.upper()}", rule.default)
              for rule in fields(Rules)}
    try:
        return Rules(**values)
    except ConfigError as error:
        env.problems.append(str(error))
        return None


class _Env:
    """Lit les variables une à une et note chaque valeur invalide au lieu de s'arrêter."""

    def __init__(self):
        self.problems: list[str] = []

    def number(self, name: str, default, minimum=None):
        raw = _raw(name)
        if raw is None:
            return default
        try:
            value = type(default)(raw)
        except ValueError:
            self.problems.append(f"{name}={raw!r} : nombre attendu")
            return default
        if minimum is not None and value < minimum:
            self.problems.append(f"{name}={raw!r} : au moins {minimum} attendu")
            return default
        return value

    def choice(self, name: str, default: str, allowed: tuple[str, ...]) -> str:
        raw = _raw(name)
        if raw is None:
            return default
        if raw.lower() not in allowed:
            self.problems.append(f"{name}={raw!r} : une valeur parmi {', '.join(allowed)} attendue")
            return default
        return raw.lower()

    def flag(self, name: str, default: bool) -> bool:
        raw = _raw(name)
        if raw is None:
            return default
        if raw.lower() not in ("true", "false", "1", "0", "yes", "no"):
            self.problems.append(f"{name}={raw!r} : true ou false attendu")
            return default
        return raw.lower() in ("true", "1", "yes")

    def path(self, name: str, default) -> Path:
        return _service_path(_raw(name) or default)


def _raw(name: str) -> str | None:
    return os.getenv(name, "").strip() or None


def _service_path(value) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else SERVICE_DIR / path


def _split(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]
