"""Configuration unique du service et du pipeline VPR, lue dans .env puis validée.

Chaque valeur a un défaut documenté dans .env.example. Une configuration invalide est refusée
en une seule erreur qui liste toutes les variables fautives, avant tout chargement de modèle ou
d'index.
Ce module ne dépend d'aucun autre module du service.
"""
import os
from dataclasses import dataclass, field, fields
from functools import cache
from pathlib import Path

from dotenv import load_dotenv

SERVICE_DIR = Path(__file__).resolve().parent
load_dotenv(SERVICE_DIR / ".env")

# Format des embeddings. Changer une de ces valeurs rend les embeddings existants incompatibles.
EMBEDDING_VERSION = "megaloc-322-imagenet-l2-v1"
EMBEDDING_DIM = 8448
IMAGE_SIZE = 322
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)
NORM_TOLERANCE = 1e-3
# Révision de MegaLoc (tag v1.1) avec laquelle les embeddings existants ont été calculés
MEGALOC_REPO = "gmberton/MegaLoc:5fe0dd697c4a70ba3e23607f6716ab3c606b16db"

MARRAKECH_BBOX = (-8.03, 31.60, -7.95, 31.67)  # ouest, sud, est, nord
CROP_SCALES = (0.6, 0.4)
OVERPASS_URLS = ("https://overpass-api.de/api/interpreter",
                 "https://overpass.private.coffee/api/interpreter")
DEVICES = ("auto", "mps", "cuda", "cpu")
# flat16 : recherche exacte, vecteurs en float16 (moitié de la mémoire de flat, scores quasi
# identiques) ; flat : float32 ; ivfpq : compressé et approché, pour de très gros volumes
INDEX_TYPES = ("flat16", "flat", "ivfpq")

# Lieux qu'une photo peut montrer : repères visuels, pas les commerces ni les hébergements
NAMING_CATEGORIES = ("mosque", "place_of_worship", "gate", "tomb", "palace", "museum", "garden",
                     "park", "square", "market", "fountain", "monument", "viewpoint", "attraction")
# Espaces ouverts : y être ne dit pas ce que la caméra regarde (minaret vu depuis un jardin)
OPEN_AREAS = ("square", "garden", "park")
MAX_PLACE_AREA_M2 = 1_500_000   # au-delà (médina, palmeraie...), un contour ne nomme rien
FLICKR_MIN_ACCURACY = 16        # précision Flickr « rue » ; en dessous, géotag approximatif


class ConfigError(ValueError):
    """Une ou plusieurs variables d'environnement sont invalides."""


@dataclass(frozen=True)
class Rules:
    """Règles de décision PROVISOIRES, à calibrer sur de vraies photos (README, « Calibrage »).

    Les scores sont des similarités cosinus MegaLoc, jamais des probabilités.
    """

    no_match_score: float = 0.35        # meilleure similarité en dessous : NO_MATCH
    medium_score: float = 0.45          # ressemblance moyenne, minimum pour nommer un lieu
    high_score: float = 0.60            # ressemblance élevée
    min_support_high: int = 2           # confirmations indépendantes exigées pour HIGH
    score_margin: float = 0.05          # écart sous lequel deux références sont aussi crédibles
    place_radius_m: float = 100.0       # deux prises de vue plus proches : même endroit
    max_area_radius_m: float = 500.0    # au-delà, une zone probable n'aide plus le touriste
    max_place_distance_m: float = 1000.0  # distance maximale prise de vue / lieu photographié
    title_max_m: float = 2000.0         # lieu nommé par un titre : à cette distance au plus
    facing_max_m: float = 200.0         # caméra orientée vers un lieu : à cette distance au plus
    near_max_m: float = 50.0            # sans orientation : photo prise au pied du lieu
    camera_fov_deg: float = 70.0        # champ de vision horizontal supposé d'une caméra
    duplicate_similarity: float = 0.95  # deux références plus semblables : même image
    min_coordinate_decimals: int = 4    # moins de décimales : géotag arrondi, douteux
    gps_max_accuracy_m: float = 100.0   # GPS moins précis : ignoré
    gps_radius_m: float = 400.0         # recherche locale et tolérance GPS / prise de vue

    def problems(self) -> list[str]:
        checks = {
            "0 <= no_match_score <= medium_score <= high_score <= 1":
                0 <= self.no_match_score <= self.medium_score <= self.high_score <= 1,
            "duplicate_similarity dans ]0, 1]": 0 < self.duplicate_similarity <= 1,
            "min_support_high >= 1": self.min_support_high >= 1,
            "min_coordinate_decimals entre 1 et 7": 1 <= self.min_coordinate_decimals <= 7,
            "distances et marge positives": min(self.score_margin, self.place_radius_m,
                                                self.max_area_radius_m, self.gps_radius_m,
                                                self.gps_max_accuracy_m) >= 0,
            "max_place_distance_m >= place_radius_m":
                self.max_place_distance_m >= self.place_radius_m,
            "0 <= near_max_m <= facing_max_m <= max_place_distance_m":
                0 <= self.near_max_m <= self.facing_max_m <= self.max_place_distance_m,
            "camera_fov_deg dans ]0, 180]": 0 < self.camera_fov_deg <= 180,
            "title_max_m > 0": self.title_max_m > 0,
        }
        return [f"règles : {rule} attendu" for rule, ok in checks.items() if not ok]


@dataclass(frozen=True)
class Database:
    host: str = "localhost"
    port: int = 5432
    name: str = ""
    user: str = ""
    password: str = field(default="", repr=False)
    connect_timeout_s: int = 5


@dataclass(frozen=True)
class Settings:
    environment: str = "development"
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False
    cors_origins: tuple[str, ...] = ("*",)
    max_upload_bytes: int = 10 * 1024 * 1024
    image_url_ttl_s: int = 3600
    max_concurrent: int = 1
    max_waiting: int = 4
    queue_timeout_s: float = 30.0
    refinement_ttl_s: int = 600
    refinement_max: int = 200
    device: str = "auto"
    megaloc_repo: str = MEGALOC_REPO
    batch_size: int = 16
    top_k: int = 10
    crop_scales: tuple[float, ...] = CROP_SCALES
    index_type: str = "flat16"
    ivf_nlist: int = 1024
    ivf_nprobe: int = 32
    pq_m: int = 528
    pq_nbits: int = 8
    data_dir: Path = SERVICE_DIR / "data"
    index_path: Path = SERVICE_DIR / "data" / "megaloc.index"
    embeddings_dir: Path = SERVICE_DIR / "data" / "embeddings"
    fetch_workers: int = 8
    area_bbox: tuple[float, ...] = MARRAKECH_BBOX
    overpass_urls: tuple[str, ...] = OVERPASS_URLS
    mapillary_token: str = field(default="", repr=False)
    s3_bucket: str = ""
    database: Database = field(default_factory=Database)
    rules: Rules = field(default_factory=Rules)

    @property
    def production(self) -> bool:
        return self.environment == "production"

    @property
    def manifest_path(self) -> Path:
        """Manifeste de l'index : de quoi il est fait (modèle, prétraitement, type, nombre)."""
        return self.index_path.with_name(self.index_path.name + ".json")

    def lock_path(self, name: str) -> Path:
        """Verrou d'une opération (service, embed, index...) : une seule à la fois par machine."""
        return self.data_dir / f".{name}.lock"


@cache
def settings() -> Settings:
    """Configuration du processus, lue une seule fois."""
    return load_settings()


def load_settings() -> Settings:
    env = _Env()
    data_dir = env.path("VPR_DATA_DIR", "data")
    values = Settings(
        environment=env.choice("VPR_ENV", "development", ("development", "production")),
        host=env.text("VPR_HOST", "0.0.0.0"),
        port=env.number("VPR_PORT", 8000, 1, 65535),
        debug=env.flag("VPR_DEBUG", False),
        cors_origins=env.items("VPR_CORS_ORIGINS", ("*",)),
        max_upload_bytes=env.number("VPR_MAX_UPLOAD_MB", 10, 1, 50) * 1024 * 1024,
        image_url_ttl_s=env.number("VPR_IMAGE_URL_TTL_S", 3600, 60, 7 * 24 * 3600),
        max_concurrent=env.number("VPR_MAX_CONCURRENT", 1, 1, 16),
        max_waiting=env.number("VPR_MAX_WAITING", 4, 0, 100),
        queue_timeout_s=env.number("VPR_QUEUE_TIMEOUT_S", 30.0, 1.0, 300.0),
        refinement_ttl_s=env.number("VPR_REFINEMENT_TTL_S", 600, 60, 3600),
        refinement_max=env.number("VPR_REFINEMENT_MAX", 200, 1, 10_000),
        device=env.choice("VPR_DEVICE", "auto", DEVICES),
        megaloc_repo=env.text("VPR_MEGALOC_REPO", MEGALOC_REPO),
        batch_size=env.number("VPR_EMBED_BATCH_SIZE", 16, 1, 256),
        top_k=env.number("VPR_TOP_K", 10, 1, 100),
        crop_scales=_scales(env),
        index_type=env.choice("VPR_INDEX_TYPE", "flat16", INDEX_TYPES),
        ivf_nlist=env.number("VPR_IVF_NLIST", 1024, 16, 65536),
        ivf_nprobe=env.number("VPR_IVF_NPROBE", 32, 1, 65536),
        pq_m=_pq_m(env),
        pq_nbits=env.number("VPR_PQ_NBITS", 8, 4, 12),
        data_dir=data_dir,
        index_path=env.path("VPR_INDEX_PATH", data_dir / "megaloc.index"),
        embeddings_dir=env.path("VPR_EMBEDDINGS_DIR", data_dir / "embeddings"),
        fetch_workers=env.number("VPR_FETCH_WORKERS", 8, 1, 64),
        area_bbox=_bbox(env),
        overpass_urls=env.items("VPR_OVERPASS_URLS", OVERPASS_URLS),
        mapillary_token=env.text("MAPILLARY_TOKEN", ""),
        s3_bucket=env.text("AWS_S3_BUCKET", ""),
        database=Database(
            host=env.text("DB_HOST", "localhost"),
            port=env.number("DB_PORT", 5432, 1, 65535),
            name=env.text("DB_NAME", ""),
            user=env.text("DB_USER", ""),
            password=os.getenv("DB_PASSWORD", ""),
            connect_timeout_s=env.number("DB_CONNECT_TIMEOUT", 5, 1, 120),
        ),
        rules=_rules(env),
    )
    if env.problems:
        raise ConfigError("Configuration invalide (.env) :\n - " + "\n - ".join(env.problems))
    return values


def _rules(env: "_Env") -> Rules:
    """Chaque règle se règle par VPR_<NOM>, par exemple VPR_HIGH_SCORE=0.65."""
    rules = Rules(**{rule.name: env.number(f"VPR_{rule.name.upper()}", rule.default)
                     for rule in fields(Rules)})
    env.problems.extend(rules.problems())
    return rules


def _scales(env: "_Env") -> tuple[float, ...]:
    """Échelles des recadrages (part de la largeur et de la hauteur). Vide : pas de recadrage."""
    raw = os.getenv("VPR_CROP_SCALES")
    if raw is not None and not raw.strip():
        return ()
    try:
        scales = tuple(float(item) for item in env.items("VPR_CROP_SCALES", CROP_SCALES))
    except ValueError:
        scales = ()
    if not scales or len(scales) > 3 or not all(0.25 <= scale <= 0.9 for scale in scales):
        env.problems.append("VPR_CROP_SCALES : 1 à 3 échelles entre 0.25 et 0.9 (ex. 0.6,0.4)")
        return CROP_SCALES
    return scales


def _pq_m(env: "_Env") -> int:
    m = env.number("VPR_PQ_M", 528, 1, EMBEDDING_DIM)
    if EMBEDDING_DIM % m:
        env.problems.append(f"VPR_PQ_M={m} : doit diviser {EMBEDDING_DIM} (ex. 264, 528, 1056)")
    return m


def _bbox(env: "_Env") -> tuple[float, ...]:
    try:
        bbox = tuple(float(item) for item in env.items("VPR_AREA_BBOX", MARRAKECH_BBOX))
    except ValueError:
        bbox = ()
    if len(bbox) != 4 or not (bbox[0] < bbox[2] and bbox[1] < bbox[3]):
        env.problems.append("VPR_AREA_BBOX : ouest,sud,est,nord attendu")
        return MARRAKECH_BBOX
    return bbox


class _Env:
    """Lit les variables une à une et note chaque valeur invalide au lieu de s'arrêter."""

    def __init__(self):
        self.problems: list[str] = []

    def text(self, name: str, default: str) -> str:
        return _raw(name) or default

    def items(self, name: str, default: tuple) -> tuple:
        raw = _raw(name)
        if raw is None:
            return default
        return tuple(item.strip() for item in raw.split(",") if item.strip())

    def number(self, name: str, default, minimum=None, maximum=None):
        raw = _raw(name)
        if raw is None:
            return default
        try:
            value = type(default)(raw)
        except ValueError:
            self.problems.append(f"{name}={raw!r} : nombre attendu")
            return default
        if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
            self.problems.append(f"{name}={raw!r} : valeur entre {minimum} et {maximum} attendue")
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
        path = Path(_raw(name) or default).expanduser()
        return path if path.is_absolute() else SERVICE_DIR / path


def _raw(name: str) -> str | None:
    return os.getenv(name, "").strip() or None
