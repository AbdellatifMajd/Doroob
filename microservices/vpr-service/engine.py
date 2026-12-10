"""Moteur de reconnaissance : MegaLoc, FAISS, recadrages, décision multicritère et affinement.

Une photo :
 1. photo entière -> embedding MegaLoc -> FAISS : recherche globale, plus une recherche locale
    réellement filtrée (PostGIS + sélecteur FAISS) quand un GPS exploitable accompagne la photo ;
 2. décision ; si elle reste incertaine (PARTIAL_MATCH ou NO_MATCH), quelques recadrages
    déterministes passent par les mêmes recherches ;
 3. candidats fusionnés (une référence ne compte qu'une fois) et décision finale.

La décision sépare trois questions et ne confond jamais leurs coordonnées :
 - ressemblance : la meilleure référence ressemble-t-elle à la photo ? (similarité cosinus) ;
 - position     : où la photo a-t-elle été prise ? (géotags de références indépendantes, GPS) ;
 - lieu         : quel lieu montre-t-elle ? (catalogue places, coordonnées vérifiées), d'après
                  ce que montrent les références ressemblantes : calculé à chaque photo à partir
                  de leur titre, de leur géotag, du cap de la caméra et des contours OSM.
Le résultat n'est jamais plus sûr que l'élément le plus faible sur lequel il repose.
"""
import ctypes  # noqa: I001 (torch avant faiss : même ordre de chargement natif partout)
import hashlib
import json
import logging
import os
import secrets
import sys
import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from io import BytesIO
from math import atan2, ceil, cos, degrees, radians, sin
from pathlib import Path

import numpy as np
import torch
import torchvision.transforms as tfm
import faiss
from PIL import Image, ImageOps
from rapidfuzz import fuzz, process

import config
import repository
from config import Rules, Settings
from repository import Place, PlaceView, Reference, distance_m

logger = logging.getLogger("vpr")

QUERY_MAX_SIDE = 1024      # MegaLoc travaille en 322 x 322 : inutile de garder la photo plus grande
MAX_PIXELS = 60_000_000    # au-delà, la photo est refusée avant décodage
MAX_PHOTOS = 3             # photos combinées au plus dans un affinement
MODEL_MEMORY_GB = 1.5      # MegaLoc + PyTorch, estimation pour l'alerte mémoire
LEVELS = ("LOW", "MEDIUM", "HIGH")


class IndexUnavailable(Exception):
    """Index FAISS absent, incompatible avec le modèle ou désynchronisé de son manifeste."""


class InvalidImage(Exception):
    """Fichier illisible ou image trop grande."""


# ======================================================================== Contrôles natifs

def openmp_problem() -> str | None:
    """Deux copies d'OpenMP (wheels pip de PyTorch et de faiss-cpu sur macOS) : plantage possible.

    Un plantage natif ne se rattrape pas avec try/except : il faut le prévenir au démarrage.
    """
    paths = sorted({os.path.realpath(path) for path in _loaded_libraries()
                    if os.path.basename(path).startswith(("libomp", "libiomp5"))})
    if len(paths) < 2:
        return None
    message = ("deux copies d'OpenMP chargées (" + " et ".join(paths) + ") : installe"
               " l'environnement conda-forge (README, « Installation »)")
    if os.getenv("KMP_DUPLICATE_LIB_OK", "").upper() == "TRUE":
        logger.warning("KMP_DUPLICATE_LIB_OK=TRUE, contournement non supporté : %s", message)
        return None
    return message


def _loaded_libraries() -> list[str]:
    if sys.platform == "darwin":
        system = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        system._dyld_image_count.restype = ctypes.c_uint32
        system._dyld_get_image_name.restype = ctypes.c_char_p
        system._dyld_get_image_name.argtypes = [ctypes.c_uint32]
        names = (system._dyld_get_image_name(i) for i in range(system._dyld_image_count()))
        return [name.decode() for name in names if name]
    if sys.platform.startswith("linux"):
        with open("/proc/self/maps") as maps:
            return list({line.split()[-1] for line in maps if "/" in line})
    return []


def memory_warning(index_path: Path) -> str | None:
    """Index exact trop gros pour la mémoire de la machine, avec MegaLoc chargé à côté."""
    import psutil

    total = psutil.virtual_memory().total
    needed = index_path.stat().st_size + MODEL_MEMORY_GB * 1e9
    if needed <= 0.7 * total:
        return None
    return (f"index + MegaLoc ≈ {needed / 1e9:.1f} Go pour {total / 1e9:.0f} Go de mémoire :"
            " index plus compact conseillé, VPR_INDEX_TYPE=flat16 puis ivfpq"
            " (README, « Index FAISS »)")


# ======================================================================== MegaLoc

TRANSFORM = tfm.Compose([
    tfm.ToTensor(),
    tfm.Normalize(mean=config.IMAGENET_MEAN, std=config.IMAGENET_STD),
    tfm.Resize([config.IMAGE_SIZE, config.IMAGE_SIZE], antialias=True),
])


class Model:
    """MegaLoc chargé une seule fois ; même prétraitement pour les références et les photos."""

    def __init__(self, network, device: str, repo: str):
        self.network = network
        self.device = device
        self.repo = repo
        self.fingerprint = _fingerprint(network)
        self._lock = threading.Lock()  # un seul calcul à la fois sur le GPU

    def embed(self, images: list[Image.Image], batch_size: int) -> np.ndarray:
        parts = [self._forward(images[start:start + batch_size])
                 for start in range(0, len(images), batch_size)]
        return np.concatenate(parts)

    @torch.inference_mode()
    def _forward(self, images: list[Image.Image]) -> np.ndarray:
        batch = torch.stack([TRANSFORM(image) for image in images]).to(self.device)
        with self._lock:
            vectors = self.network(batch)
        return vectors.cpu().numpy().astype(np.float32)


def select_device(requested: str) -> str:
    """Device demandé, sans repli silencieux sur le CPU."""
    if requested == "auto":
        if torch.cuda.is_available():
            return "cuda"
        if torch.backends.mps.is_available():
            return "mps"
        raise RuntimeError("Aucun GPU disponible (ni CUDA, ni MPS). Pour calculer sur le CPU,"
                           " indique-le explicitement : VPR_DEVICE=cpu dans .env")
    if requested == "mps" and not torch.backends.mps.is_available():
        reason = ("PyTorch installé sans MPS" if not torch.backends.mps.is_built()
                  else "MPS indisponible (puce Apple et macOS 14+ requis)")
        raise RuntimeError(f"VPR_DEVICE=mps impossible : {reason}")
    if requested == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("VPR_DEVICE=cuda impossible : CUDA indisponible (pilote ou build)")
    return requested


def load_model(settings: Settings) -> Model:
    """MegaLoc figé sur une révision (VPR_MEGALOC_REPO), ou copie locale du dépôt (hors ligne)."""
    device = select_device(settings.device)
    local = _local_repo(settings.megaloc_repo)
    network = torch.hub.load(str(local or settings.megaloc_repo), "get_trained_model",
                             source="local" if local else "github", trust_repo=True)
    return Model(network.to(device).eval(), device, settings.megaloc_repo)


def _local_repo(repo: str) -> Path | None:
    path = Path(repo).expanduser()
    path = path if path.is_absolute() else config.SERVICE_DIR / path
    return path if (path / "hubconf.py").is_file() else None


def _fingerprint(network) -> str:
    """Empreinte des poids chargés : même empreinte, mêmes vecteurs pour une même image."""
    digest = hashlib.sha256()
    for name, tensor in network.state_dict().items():
        digest.update(name.encode())
        digest.update(tensor.detach().cpu().contiguous().reshape(-1).view(torch.uint8).numpy())
    return digest.hexdigest()[:16]


# ======================================================================== FAISS

class VectorIndex:
    """Index FAISS : IDs PostgreSQL et similarité cosinus (vecteurs normalisés, produit scalaire).

    flat16 : IndexIDMap2(IndexScalarQuantizer fp16), recherche exacte, moitié de la mémoire ;
    flat   : IndexIDMap2(IndexFlatIP), recherche exacte en float32 ;
    ivfpq  : IndexIVFPQ, vecteurs compressés, recherche approchée et beaucoup moins de mémoire.
    """

    def __init__(self, raw, nprobe: int):
        self.raw = raw
        self.kind = index_kind(raw)
        self.nprobe = nprobe
        if self.kind == "ivfpq":
            ivf = faiss.extract_index_ivf(raw)
            if ivf.direct_map.type == faiss.DirectMap.NoMap:  # vecteurs relus par ID
                ivf.set_direct_map_type(faiss.DirectMap.Hashtable)

    @property
    def size(self) -> int:
        return int(self.raw.ntotal)

    @property
    def dimension(self) -> int:
        return int(self.raw.d)

    def search(self, vectors: np.ndarray, k: int,
               among: list[int] | None = None) -> list[list[tuple[int, float]]]:
        """Voisins de chaque vecteur. among : seuls ces IDs sont comparés (filtre dans FAISS)."""
        selector = None if among is None else faiss.IDSelectorBatch(np.asarray(among, "int64"))
        params = self._params(selector)
        scores, ids = self.raw.search(np.ascontiguousarray(vectors, dtype=np.float32), k,
                                      params=params)
        return [[(int(i), float(s)) for i, s in zip(row_ids, row_scores, strict=True) if i >= 0]
                for row_ids, row_scores in zip(ids, scores, strict=True)]

    def _params(self, selector):
        options = {} if selector is None else {"sel": selector}
        if self.kind == "ivfpq":
            # Recherche locale : toutes les listes sont ouvertes, seuls les IDs choisis comparés
            nlist = faiss.extract_index_ivf(self.raw).nlist
            return faiss.SearchParametersIVF(nprobe=nlist if selector else self.nprobe, **options)
        return faiss.SearchParameters(**options) if options else None

    def vectors(self, ids: list[int]) -> np.ndarray:
        """Vecteurs indexés (approchés pour ivfpq)."""
        return np.stack([self.raw.reconstruct(int(reference_id)) for reference_id in ids])

    def ids(self) -> np.ndarray:
        if self.kind != "ivfpq":
            return faiss.vector_to_array(self.raw.id_map)
        ivf = faiss.extract_index_ivf(self.raw)
        lists = ivf.invlists
        parts = [faiss.rev_swig_ptr(lists.get_ids(n), lists.list_size(n)).copy()
                 for n in range(ivf.nlist) if lists.list_size(n)]
        return np.concatenate(parts) if parts else np.empty(0, dtype=np.int64)


def index_kind(raw) -> str:
    if raw.metric_type != faiss.METRIC_INNER_PRODUCT:
        raise IndexUnavailable("index non cosinus (produit scalaire attendu) :"
                               " python pipeline.py index")
    unknown = "type d'index inconnu : flat16, flat ou ivfpq attendu"
    if hasattr(raw, "id_map"):
        inner = faiss.downcast_index(raw.index)
        if isinstance(inner, faiss.IndexFlat):
            return "flat"
        if (isinstance(inner, faiss.IndexScalarQuantizer)
                and inner.sq.qtype == faiss.ScalarQuantizer.QT_fp16):
            return "flat16"
        raise IndexUnavailable(unknown)
    try:
        faiss.extract_index_ivf(raw)
    except RuntimeError as error:
        raise IndexUnavailable(unknown) from error
    return "ivfpq"


def read_manifest(settings: Settings) -> dict | None:
    path = settings.manifest_path
    return json.loads(path.read_text()) if path.exists() else None


def manifest_problems(manifest: dict | None, index: VectorIndex | None,
                      fingerprint: str | None) -> tuple[list[str], list[str]]:
    """Erreurs bloquantes, puis avertissements, pour cet index et le modèle chargé."""
    if manifest is None:
        return [], ["index sans manifeste : compatibilité invérifiable (python pipeline.py index)"]
    errors, warnings = [], []
    if manifest.get("embedding_version") != config.EMBEDDING_VERSION:
        errors.append(f"prétraitement {manifest.get('embedding_version')!r} de l'index différent"
                      f" de {config.EMBEDDING_VERSION!r} : recalculer les embeddings")
    expected = manifest.get("model_fingerprint")
    if expected and fingerprint and expected != fingerprint:
        errors.append(f"index calculé avec le modèle {expected}, modèle chargé {fingerprint} :"
                      " vérifier VPR_MEGALOC_REPO")
    if manifest.get("legacy_unverified", manifest.get("legacy_files")) or not expected:
        warnings.append("embeddings anciens sans empreinte, non vérifiés :"
                        " python pipeline.py check --verify-legacy")
    if index is not None and (manifest.get("count"), manifest.get("dimension")) != (
            index.size, index.dimension):
        errors.append(f"index ({index.size} vecteurs) et manifeste ({manifest.get('count')})"
                      " désynchronisés : restaurer les fichiers .bak ou python pipeline.py index")
    return errors, warnings


def load_index(settings: Settings, fingerprint: str | None) -> tuple[VectorIndex, list[str]]:
    path = settings.index_path
    if not path.exists():
        raise IndexUnavailable(f"index FAISS introuvable : {path} (python pipeline.py index)")
    index = VectorIndex(faiss.read_index(str(path)), settings.ivf_nprobe)
    errors, warnings = manifest_problems(read_manifest(settings), index, fingerprint)
    if index.dimension != config.EMBEDDING_DIM:
        errors.append(f"dimension {index.dimension}, {config.EMBEDDING_DIM} attendue")
    if errors:
        raise IndexUnavailable(" ; ".join(errors))
    if index.kind != settings.index_type:
        warnings.append(f"VPR_INDEX_TYPE={settings.index_type} mais l'index chargé est"
                        f" {index.kind} : python pipeline.py index pour le reconstruire")
    return index, warnings


def check_dimension(model: Model, index: VectorIndex) -> None:
    """Premier calcul à vide : vérifie la dimension et évite d'attendre à la première photo."""
    produced = model.embed([Image.new("RGB", (config.IMAGE_SIZE, config.IMAGE_SIZE))], 1)
    if produced.shape[1] != index.dimension:
        raise IndexUnavailable(f"MegaLoc produit {produced.shape[1]} valeurs, l'index en attend"
                               f" {index.dimension}")


# ======================================================================== Images

def decode_photo(data: bytes) -> Image.Image:
    """Photo du touriste : orientation EXIF appliquée, réduite à 1024 px, jamais enregistrée."""
    try:
        with Image.open(BytesIO(data)) as raw:
            if raw.width * raw.height > MAX_PIXELS:
                raise InvalidImage("image trop grande")
            raw.draft("RGB", (QUERY_MAX_SIDE, QUERY_MAX_SIDE))  # JPEG : décodage déjà réduit
            image = ImageOps.exif_transpose(raw).convert("RGB")
    except InvalidImage:
        raise
    except Exception as error:  # fichier non fiable : toute erreur de décodage = image invalide
        raise InvalidImage("fichier illisible") from error
    image.thumbnail((QUERY_MAX_SIDE, QUERY_MAX_SIDE))
    return image


def decode_reference(data: bytes) -> Image.Image:
    """Image de référence S3 : décodage identique à celui des embeddings existants."""
    with Image.open(BytesIO(data)) as raw:
        return raw.convert("RGB")


def crop_images(photo: Image.Image, scales: tuple[float, ...]) -> list[Image.Image]:
    """Régions recadrées, toujours les mêmes pour une photo : 3 x 3 positions par échelle."""
    width, height = photo.size
    boxes = []
    for scale in scales:
        w, h = round(width * scale), round(height * scale)
        boxes += [(left, top, left + w, top + h)
                  for top in _offsets(height, h) for left in _offsets(width, w)]
    return [photo.crop(box) for box in dict.fromkeys(boxes)]


def _offsets(full: int, part: int) -> list[int]:
    return sorted({0, (full - part) // 2, full - part})


# ======================================================================== Candidats et sources

@dataclass(frozen=True)
class Candidate:
    reference: Reference
    score: float      # similarité cosinus MegaLoc, jamais une probabilité
    full: bool        # trouvée par la photo entière ; False : seulement par un recadrage
    photos: frozenset[int] = frozenset({1})  # photos de l'affinement qui l'ont retrouvée
    seen: "Sighting | None" = None           # lieu que montre la référence, s'il est connu

    @property
    def id(self) -> int:
        return self.reference.id

    @property
    def point(self) -> tuple[float, float]:
        return self.reference.point


def merge_candidates(*groups) -> list[Candidate]:
    """Une référence ne compte qu'une fois. Le score d'un recadrage ne remplace jamais celui de
    la photo entière : les deux ne sont pas directement comparables."""
    best: dict[int, Candidate] = {}
    for candidate in (item for group in groups for item in group):
        known = best.get(candidate.id)
        if known is None:
            best[candidate.id] = candidate
            continue
        if known.full != candidate.full:
            winner = known if known.full else candidate
        else:
            winner = known if known.score >= candidate.score else candidate
        best[candidate.id] = replace(winner, photos=known.photos | candidate.photos)
    return sorted(best.values(), key=lambda candidate: candidate.score, reverse=True)


@dataclass(frozen=True)
class Source:
    """Références qui ne se confirment pas l'une l'autre : même auteur Flickr, même auteur ou
    même séquence Mapillary, même image (quasi-doublons). Elles comptent pour une seule preuve."""

    key: str
    known: bool                        # provenance connue (auteur ou séquence)
    candidates: tuple[Candidate, ...]  # par score décroissant
    doubtful: str | None = None        # pourquoi son géotag n'est pas fiable

    @property
    def best(self) -> Candidate:
        return self.candidates[0]

    @property
    def score(self) -> float:
        return self.best.score

    @property
    def point(self) -> tuple[float, float]:
        return self.best.point

    @property
    def full(self) -> bool:
        return self.best.full


def provenance_keys(reference: Reference) -> set[str]:
    metadata = reference.metadata
    if reference.source == "flickr" and metadata.get("owner"):
        return {f"flickr:owner:{metadata['owner']}"}
    if reference.source == "mapillary":
        # Plusieurs séquences d'un même auteur restent corrélées : l'auteur prime
        return {f"mapillary:{kind}:{metadata[name]}"
                for kind, name in (("creator", "creator_id"), ("sequence", "sequence"))
                if metadata.get(name)}
    return set()


def doubtful_reason(reference: Reference, min_decimals: int) -> str | None:
    """Géotag inexploitable : coordonnées arrondies, précision Flickr inférieure à la rue, ou
    même point posé sur plusieurs photos."""
    if min(_decimals(reference.latitude), _decimals(reference.longitude)) < min_decimals:
        return "coordonnées arrondies"
    accuracy = str(reference.metadata.get("accuracy", ""))
    if (reference.source == "flickr" and accuracy.isdigit()
            and int(accuracy) < config.FLICKR_MIN_ACCURACY):
        return f"géotag Flickr approximatif (précision {accuracy}/16)"
    if (reference.same_spot_count or 0) >= 2:
        return f"géotag identique sur {reference.same_spot_count} photos du même auteur"
    return None


def group_sources(candidates: list[Candidate], duplicates, rules: Rules) -> list[Source]:
    """Regroupe par provenance commune ou quasi-doublon (union-find), sans perdre l'ordre."""
    parent = {candidate.id: candidate.id for candidate in candidates}

    def root(reference_id: int) -> int:
        while parent[reference_id] != reference_id:
            reference_id = parent[reference_id]
        return reference_id

    first_with_key: dict[str, int] = {}
    for candidate in candidates:
        for key in provenance_keys(candidate.reference):
            parent[root(candidate.id)] = root(first_with_key.setdefault(key, candidate.id))
    by_id = {candidate.id: candidate for candidate in candidates}
    diverging: set[int] = set()  # même image publiée deux fois avec des géotags éloignés
    for a, b in duplicates:
        if a in parent and b in parent:
            parent[root(a)] = root(b)
            if _far(by_id[a].point, by_id[b].point, rules.place_radius_m):
                diverging.update((a, b))

    groups: dict[int, list[Candidate]] = {}
    for candidate in sorted(candidates, key=lambda item: item.score, reverse=True):
        groups.setdefault(root(candidate.id), []).append(candidate)
    sources = [_source(members, rules, diverging) for members in groups.values()]
    return sorted(sources, key=lambda source: source.score, reverse=True)


def independent_count(sources) -> int:
    """Confirmations indépendantes : chaque provenance connue, et une seule pour les inconnues."""
    known = {source.key for source in sources if source.known}
    return len(known) + int(any(not source.known for source in sources))


def _source(members: list[Candidate], rules: Rules, diverging: set[int]) -> Source:
    keys = sorted({key for member in members for key in provenance_keys(member.reference)})
    doubtful = doubtful_reason(members[0].reference, rules.min_coordinate_decimals)
    if not doubtful and members[0].id in diverging:
        doubtful = "même image publiée avec des géotags éloignés"
    return Source("+".join(keys) or f"ref:{members[0].id}", bool(keys), tuple(members), doubtful)


def _decimals(value: float) -> int:
    return len(f"{value:.7f}".rstrip("0").split(".")[1])


# ======================================================================== Décision

@dataclass(frozen=True)
class Gps:
    """Position de prise de vue fournie par l'app : indice complémentaire, jamais une preuve."""

    latitude: float
    longitude: float
    accuracy_m: float | None = None
    source: str = "device"  # device : téléphone à la prise de vue ; exif : lue dans la photo

    @property
    def point(self) -> tuple[float, float]:
        return self.latitude, self.longitude

    def usable(self, rules: Rules) -> bool:
        return self.accuracy_m is None or self.accuracy_m <= rules.gps_max_accuracy_m

    def within(self, point: tuple[float, float], radius_m: float, rules: Rules) -> bool:
        accuracy = rules.gps_max_accuracy_m if self.accuracy_m is None else self.accuracy_m
        return distance_m(self.point, point) <= radius_m + accuracy


@dataclass(frozen=True)
class Area:
    latitude: float
    longitude: float
    radius_m: int


@dataclass(frozen=True)
class Location:
    """Où la photo a probablement été prise : jamais confondu avec le lieu photographié."""

    confidence: str = "LOW"
    area: Area | None = None
    confirmations: int = 0
    anchor: Source | None = None
    reason: str = ""


@dataclass(frozen=True)
class PlaceMatch:
    """Lieu du catalogue montré par la photo, quand il peut être nommé sans ambiguïté."""

    found: Place | None = None
    confidence: str | None = None
    voters: int = 0
    reference: Candidate | None = None
    reason: str = ""


@dataclass(frozen=True)
class Decision:
    status: str                     # MATCH_FOUND, PARTIAL_MATCH ou NO_MATCH
    visual: str = "LOW"
    location: Location = field(default_factory=Location)
    place: PlaceMatch = field(default_factory=PlaceMatch)
    reference: Candidate | None = None   # image montrée à côté de la photo du touriste
    sources: tuple[Source, ...] = ()
    best_score: float | None = None

    @property
    def confidence(self) -> str:
        basis = self.place.confidence if self.place.found else self.location.confidence
        return lowest(self.visual, basis)

    @property
    def destination(self) -> tuple[float, float] | None:
        """Coordonnées vérifiées du lieu, sinon centre de la zone de prise de vue."""
        if self.place.found:
            return self.place.found.point
        if self.location.area:
            return self.location.area.latitude, self.location.area.longitude
        return None


def decide(candidates: list[Candidate], rules: Rules, duplicates=(),
           gps: Gps | None = None) -> Decision:
    kept, conflict = concordant(candidates, rules)
    sources = group_sources(kept or candidates, duplicates, rules)
    best = sources[0].score if sources else None
    if best is None or best < rules.no_match_score:
        return Decision("NO_MATCH", sources=tuple(sources), best_score=best)

    gps = gps if gps and gps.usable(rules) else None
    visual = visual_level(sources[0], rules)
    if conflict:  # affinement : les photos montrent des endroits différents
        return Decision("PARTIAL_MATCH", visual, Location(reason=conflict),
                        PlaceMatch(reason=conflict), sources[0].best, tuple(sources), best)
    location = estimate_location(sources, rules, gps)
    place = identify_place(sources, rules, gps)
    matched = visual != "LOW" and (place.found is not None or location.confidence != "LOW")
    anchor = location.anchor or sources[0]
    return Decision("MATCH_FOUND" if matched else "PARTIAL_MATCH", visual, location, place,
                    place.reference or anchor.best, tuple(sources), best)


def visual_level(best: Source, rules: Rules) -> str:
    level = ("HIGH" if best.score >= rules.high_score
             else "MEDIUM" if best.score >= rules.medium_score else "LOW")
    # Score d'un recadrage : seuils non calibrés pour lui, jamais HIGH
    return level if best.full else lowest(level, "MEDIUM")


def lowest(*levels: str) -> str:
    return min(levels, key=LEVELS.index)


def concordant(candidates: list[Candidate], rules: Rules) -> tuple[list[Candidate], str | None]:
    """Affinement : seules restent les correspondances qu'aucune photo ne contredit.

    Une autre photo confirme une correspondance si elle retrouve, avec une ressemblance au moins
    moyenne, une référence qui montre le même lieu du catalogue ou prise à moins de deux rayons
    d'endroit (chaque photo à moins de place_radius_m du même endroit). Une photo sans
    ressemblance moyenne ne contredit rien.
    """
    photos = sorted({photo for candidate in candidates for photo in candidate.photos})
    if len(photos) < 2:
        return candidates, None
    strong = {photo: [c for c in candidates if photo in c.photos and c.score >= rules.medium_score]
              for photo in photos}
    voters = [photo for photo in photos if strong[photo]]

    def confirmed(candidate: Candidate, photo: int) -> bool:
        return photo in candidate.photos or any(
            _same_spot(candidate, other, rules) for other in strong[photo])

    kept = [c for c in candidates if all(confirmed(c, photo) for photo in voters)]
    if voters and not any(candidate.score >= rules.medium_score for candidate in kept):
        return [], "photos contradictoires : aucune correspondance commune aux photos"
    return kept, None


def _same_spot(a: Candidate, b: Candidate, rules: Rules) -> bool:
    if a.seen and b.seen and same_place(a.seen.place, b.seen.place, rules):
        return True
    return not _far(a.point, b.point, 2 * rules.place_radius_m)


def estimate_location(sources: list[Source], rules: Rules, gps: Gps | None) -> Location:
    top = sources[0].score
    credible = [source for source in sources if source.score >= top - rules.score_margin]
    reliable = [source for source in credible if not source.doubtful]
    if not reliable:
        return Location(reason=f"position inconnue : {credible[0].doubtful}")
    if gps:
        # Le GPS départage des scènes semblables situées ailleurs ; il ne prouve rien seul
        reliable = [s for s in reliable if gps.within(s.point, rules.gps_radius_m, rules)]
        if not reliable:
            return Location(reason="références les plus ressemblantes prises loin du GPS"
                                   " (lieu vu de loin ?)")

    anchor = reliable[0]
    rivals = [s for s in reliable[1:] if _far(s.point, anchor.point, rules.place_radius_m)]
    if rivals:
        return _contested(anchor, rivals, rules)

    supporters = [anchor, *(
        source for source in sources
        if source is not anchor and not source.doubtful and source.score >= rules.medium_score
        and not _far(source.point, anchor.point, rules.place_radius_m))]
    by_gps = bool(gps and gps.within(anchor.point, rules.place_radius_m, rules))
    confirmations = independent_count(supporters) + int(by_gps)
    reason = (f"{confirmations} confirmation(s) indépendante(s) à moins de"
              f" {rules.place_radius_m:.0f} m" + (", dont le GPS" if by_gps else ""))
    area = _area(supporters, rules)
    if not any(source.full for source in supporters):
        if confirmations < 2:  # un seul recadrage : trop faible, même pour une zone probable
            return Location(anchor=anchor, reason=reason + ", recadrage sans confirmation")
        return Location("MEDIUM", area, confirmations, anchor, reason + ", recadrages seulement")
    level = "HIGH" if confirmations >= rules.min_support_high else "MEDIUM"
    return Location(level, area, confirmations, anchor, reason)


def _contested(anchor: Source, rivals: list[Source], rules: Rules) -> Location:
    area = _area([anchor, *rivals], rules)
    reason = (f"{len(rivals)} source(s) aussi ressemblante(s) à plus de"
              f" {rules.place_radius_m:.0f} m")
    if area.radius_m > rules.max_area_radius_m:
        return Location(anchor=anchor, reason=reason + ", zone trop grande")
    return Location(area=area, anchor=anchor, reason=reason)


def _area(sources: list[Source], rules: Rules) -> Area:
    total = sum(source.score for source in sources)
    center = (sum(s.point[0] * s.score for s in sources) / total,
              sum(s.point[1] * s.score for s in sources) / total)
    spread = max(distance_m(center, source.point) for source in sources)
    radius = max(rules.place_radius_m, spread + rules.place_radius_m / 2)
    return Area(*center, int(ceil(radius / 10) * 10))


# ======================================================================== Lieu photographié

# Ce qui permet de dire qu'une référence montre un lieu, et sa force : poids de la source dans
# le vote, 2 au moins pour HIGH
EVIDENCE = {"dans le site": 3, "titre": 2, "face à": 2, "sur la place": 1, "dans le jardin": 1,
            "au pied de": 1}
TOKEN_SIMILARITY = 85     # rapidfuzz.fuzz.ratio, sur 100 : fautes, translittérations
MIN_FUZZY_LENGTH = 5      # mot plus court : il doit être identique (« bab », « dar »...)


@dataclass(frozen=True)
class Sighting:
    """Lieu qu'une référence montre : déduit à chaque recherche, jamais stocké."""

    place: Place
    evidence: str        # clé de EVIDENCE
    distance_m: float    # du géotag au lieu (0 : dans le lieu)

    @property
    def strength(self) -> int:
        return EVIDENCE[self.evidence]


class TitleIndex:
    """Noms des lieux repères, en mémoire : un titre est lu en quelques millisecondes, fautes et
    translittérations comprises (« Koutubia », « Kutubiya »), sans requête par référence."""

    MAX_CACHED_WORDS = 50_000

    def __init__(self, places: list[Place]):
        self.by_word: dict[str, list[tuple[Place, frozenset[str]]]] = {}
        for place in places:
            for name in place.name_words:
                for word in name:
                    self.by_word.setdefault(word, []).append((place, name))
        self.vocabulary = list(self.by_word)
        self._close: dict[str, dict[str, float]] = {}

    def named(self, words: tuple[str, ...]) -> list[tuple[float, Place]]:
        """Lieux dont tous les mots distinctifs d'un nom sont dans le titre, avec la ressemblance
        moyenne de ces mots (sur 100)."""
        present: dict[str, float] = {}
        for word in words:
            for match, score in self._close_words(word).items():
                present[match] = max(score, present.get(match, 0.0))
        found: dict[int, tuple[float, Place]] = {}
        for word in present:
            for place, name in self.by_word[word]:
                if all(part in present for part in name):
                    score = sum(present[part] for part in name) / len(name)
                    if score > found.get(place.id, (0.0, place))[0]:
                        found[place.id] = (score, place)
        return list(found.values())

    def _close_words(self, word: str) -> dict[str, float]:
        if word not in self._close:
            if len(self._close) >= self.MAX_CACHED_WORDS:
                self._close.clear()
            if len(word) < MIN_FUZZY_LENGTH:
                found = {word: 100.0} if word in self.by_word else {}
            else:
                found = {match: score for match, score, _ in process.extract(
                    word, self.vocabulary, scorer=fuzz.ratio, score_cutoff=TOKEN_SIMILARITY,
                    limit=None) if len(match) >= MIN_FUZZY_LENGTH or match == word}
            self._close[word] = found
        return self._close[word]


def sighting(reference: Reference, rules: Rules, titles: TitleIndex) -> Sighting | None:
    """Le lieu que nomme son titre, sinon celui que désignent son géotag et son cap. Un géotag
    douteux ne désigne rien ; le titre reste un indice."""
    titled = _titled(reference, rules, titles)
    if titled or doubtful_reason(reference, rules.min_coordinate_decimals):
        return titled
    return _positioned(reference, rules)


def _titled(reference: Reference, rules: Rules, titles: TitleIndex) -> Sighting | None:
    """« Mezquita Koutubia » -> Koutoubia, si ce lieu est à moins de title_max_m du géotag et
    qu'aucun autre lieu distinct ne porte ce nom."""
    title = reference.metadata.get("title") or ""
    words = repository.distinctive_words(title)
    named = [(score, place, distance_m(reference.point, place.point))
             for score, place in titles.named(words)] if words else []
    named = [item for item in named if item[2] <= rules.title_max_m]
    if not named:
        return None
    top = max(score for score, _, _ in named)
    best = sorted(((place, distance) for score, place, distance in named if score >= top - 1e-6),
                  key=lambda item: item[1])
    hinted = repository.category_hints(title)  # « Koutoubia Gardens » : le jardin, pas la mosquée
    best = [item for item in best if item[0].category in hinted] or best
    if any(not same_place(best[0][0], place, rules) for place, _ in best[1:]):
        return None  # deux lieux distincts portent ce nom : le titre ne tranche pas
    return Sighting(best[0][0], "titre", best[0][1])


def _positioned(reference: Reference, rules: Rules) -> Sighting | None:
    """Dans un site : ce site (le plus petit s'ils s'emboîtent). Sur une place ou dans un jardin :
    ce que la caméra regarde, sinon cet espace. Ailleurs : le lieu regardé, ou, sans cap, celui au
    pied duquel on est. Le plus proche l'emporte : il cache les autres."""
    inside = sorted((view for view in reference.views if view.inside),
                    key=lambda view: view.area_m2 or 0.0)
    site = next((view for view in inside if view.place.category not in config.OPEN_AREAS), None)
    if site:
        return Sighting(site.place, "dans le site", 0.0)
    heading = reference.heading
    if heading is not None:
        faced = [view for view in reference.views
                 if not view.inside and view.distance_m <= rules.facing_max_m
                 and _faces(reference.point, heading, view, rules)]
        if faced:
            view = min(faced, key=lambda item: item.distance_m)
            return Sighting(view.place, "face à", view.distance_m)
    if inside:
        space = inside[0].place
        return Sighting(space, "sur la place" if space.category == "square" else "dans le jardin",
                        0.0)
    near = [view for view in reference.views if view.distance_m <= rules.near_max_m]
    if heading is None and near:
        view = min(near, key=lambda item: item.distance_m)
        return Sighting(view.place, "au pied de", view.distance_m)
    return None


def _faces(point: tuple[float, float], heading: float, view: PlaceView, rules: Rules) -> bool:
    """Le point le plus proche du lieu ou son centre est dans le champ de la caméra."""
    return any(_angle(bearing_deg(point, target), heading) <= rules.camera_fov_deg / 2
               for target in (view.edge, view.place.point))


def bearing_deg(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Cap de a vers b, en degrés depuis le nord (sens horaire), comme compass_angle."""
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    x = sin(lon2 - lon1) * cos(lat2)
    y = cos(lat1) * sin(lat2) - sin(lat1) * cos(lat2) * cos(lon2 - lon1)
    return degrees(atan2(x, y)) % 360


def _angle(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


# Objets OSM du même lieu (mosquée et minaret, nœud et bâtiment) : un seul lieu
def same_place(a: Place, b: Place, rules: Rules) -> bool:
    if a.id == b.id:
        return True
    return not _far(a.point, b.point, rules.place_radius_m) and bool(a.words & b.words)


@dataclass
class _Vote:
    """Sources dont une référence assez ressemblante montre un même lieu."""

    place: Place
    sources: dict[str, Source] = field(default_factory=dict)
    scores: dict[str, float] = field(default_factory=dict)     # meilleur score, par source
    strengths: dict[str, int] = field(default_factory=dict)    # indice le plus fort, par source
    reference: Candidate | None = None   # la plus ressemblante de celles qui montrent le lieu
    evidence: set[str] = field(default_factory=set)
    full: bool = False

    @property
    def score(self) -> float:
        return self.reference.score

    @property
    def strength(self) -> int:
        return max(EVIDENCE[kind] for kind in self.evidence)

    @property
    def voters(self) -> int:
        return independent_count(self.sources.values())

    def support(self, floor: float) -> int:
        """Poids des sources indépendantes qui montrent ce lieu avec une référence d'au moins ce
        score : chacune pèse la force de son indice ; celles de provenance inconnue, ensemble,
        comptent comme une seule."""
        kept = [key for key, score in self.scores.items() if score >= floor]
        known = sum(self.strengths[key] for key in kept if self.sources[key].known)
        unknown = max((self.strengths[key] for key in kept if not self.sources[key].known),
                      default=0)
        return known + unknown

    def add(self, source: Source, candidate: Candidate, evidence: str) -> None:
        key = source.key
        self.sources.setdefault(key, source)
        self.scores[key] = max(candidate.score, self.scores.get(key, -1.0))
        self.strengths[key] = max(EVIDENCE[evidence], self.strengths.get(key, 0))
        if self.reference is None or candidate.score > self.reference.score:
            self.reference = candidate
        self.evidence.add(evidence)
        self.full = self.full or candidate.full

    def absorb(self, other: "_Vote") -> None:
        if len(other.sources) > len(self.sources):
            self.place = other.place  # le nom le plus soutenu représente le lieu
        for key, source in other.sources.items():
            self.sources.setdefault(key, source)
            self.scores[key] = max(other.scores[key], self.scores.get(key, -1.0))
            self.strengths[key] = max(other.strengths[key], self.strengths.get(key, 0))
        if other.score > self.score:
            self.reference = other.reference
        self.evidence |= other.evidence
        self.full = self.full or other.full


def identify_place(sources: list[Source], rules: Rules, gps: Gps | None) -> PlaceMatch:
    """Lieu montré par les références presque aussi ressemblantes que la meilleure (marge
    score_margin) : celui dont les sources indépendantes pèsent le plus, sans ex aequo."""
    votes = _merge_same_places(_place_votes(sources, rules), rules)
    if not votes:
        return PlaceMatch(reason="aucune référence ressemblante ne montre un lieu du catalogue")
    floor = _best_informative(sources) - rules.score_margin
    ranked = sorted(votes, key=lambda vote: (vote.support(floor), vote.score), reverse=True)
    top = ranked[0]
    label = top.place.label
    if not top.support(floor):
        return PlaceMatch(reason=f"{label} ({top.score:.4f}) : la meilleure correspondance ne"
                                 " montre aucun lieu du catalogue")
    conflict = (_rival_place(top, ranked[1:], floor) or _contradiction(top, sources, rules, gps)
                or _gps_conflict(top, gps, rules))
    if conflict:
        return PlaceMatch(reason=conflict)
    voters = top.voters
    if not top.full and voters < 2:
        return PlaceMatch(reason=f"{label} vu seulement dans un recadrage, sans confirmation")
    high = (top.full and top.score >= rules.high_score and voters >= rules.min_support_high
            and top.strength >= 2)
    evidence = ", ".join(sorted(top.evidence, key=lambda kind: -EVIDENCE[kind]))
    reason = f"{label} ({evidence}), {voters} source(s) indépendante(s)"
    return PlaceMatch(top.place, "HIGH" if high else "MEDIUM", voters, top.reference, reason)


def _place_votes(sources: list[Source], rules: Rules) -> list[_Vote]:
    """Une source au géotag douteux ne vote que par le titre de ses photos."""
    votes: dict[int, _Vote] = {}
    for source in sources:
        for candidate in source.candidates:
            seen = candidate.seen
            if (not seen or candidate.score < rules.medium_score
                    or (source.doubtful and seen.evidence != "titre")):
                continue
            vote = votes.setdefault(seen.place.id, _Vote(seen.place))
            vote.add(source, candidate, seen.evidence)
    return sorted(votes.values(), key=lambda vote: vote.score, reverse=True)


def _merge_same_places(votes: list[_Vote], rules: Rules) -> list[_Vote]:
    merged: list[_Vote] = []
    for vote in votes:
        same = next((kept for kept in merged if same_place(kept.place, vote.place, rules)), None)
        if same:
            same.absorb(vote)
        else:
            merged.append(vote)
    return merged


def _best_informative(sources: list[Source]) -> float:
    """Meilleur score parmi les sources qui renseignent : géotag fiable ou titre exploitable."""
    return max(source.score for source in sources if not source.doubtful or any(
        candidate.seen and candidate.seen.evidence == "titre" for candidate in source.candidates))


# Un autre lieu, au moins aussi soutenu parmi les références presque aussi ressemblantes :
# impossible de choisir sans se tromper
def _rival_place(top: _Vote, others: list[_Vote], floor: float) -> str | None:
    for other in others:
        if other.support(floor) >= top.support(floor):
            return f"lieux concurrents : {top.place.label} / {other.place.label}"
    return None


# Une référence fiable aussi ressemblante, prise trop loin de ce lieu pour le montrer
def _contradiction(top: _Vote, sources: list[Source], rules: Rules, gps: Gps | None) -> str | None:
    for source in sources:
        if (source.key in top.sources or source.doubtful
                or source.score < top.score - rules.score_margin
                or (gps and not gps.within(source.point, rules.gps_radius_m, rules))):
            continue
        distance = distance_m(source.point, top.place.point)
        if distance > rules.max_place_distance_m:
            return f"{top.place.label} contredit par une source à {distance:.0f} m"
    return None


def _gps_conflict(top: _Vote, gps: Gps | None, rules: Rules) -> str | None:
    place = top.place.point
    if gps and not gps.within(place, rules.max_place_distance_m, rules):
        return f"{top.place.label} à {distance_m(gps.point, place):.0f} m du GPS"
    return None


def _far(a: tuple[float, float], b: tuple[float, float], radius_m: float) -> bool:
    return distance_m(a, b) > radius_m


# ======================================================================== Reconnaissance

@dataclass
class Recognition:
    decision: Decision
    candidates: list[Candidate]
    timings: dict[str, float]
    search: str              # globale, ou locale (n références près du GPS) + globale
    crops: int = 0
    refined: bool = False    # combinée avec la photo précédente (jeton d'affinement)
    token: str | None = None


@dataclass(frozen=True)
class _Pending:
    candidates: tuple[Candidate, ...]
    gps: Gps | None
    photos: int
    expires_at: float


class RefinementStore:
    """Candidats d'une reconnaissance incertaine, gardés en mémoire pour la photo suivante.

    Borné en nombre et en durée, à usage unique, perdu au redémarrage. Jamais la photo : des
    identifiants, des scores et les métadonnées des références.
    """

    def __init__(self, ttl_s: int, max_entries: int):
        self.ttl_s = ttl_s
        self.max_entries = max_entries
        self._items: OrderedDict[str, _Pending] = OrderedDict()
        self._lock = threading.Lock()

    def put(self, candidates: list[Candidate], gps: Gps | None, photos: int) -> str | None:
        if photos >= MAX_PHOTOS:
            return None
        token = secrets.token_urlsafe(16)
        pending = _Pending(tuple(candidates), gps, photos, time.monotonic() + self.ttl_s)
        with self._lock:
            self._purge()
            self._items[token] = pending
            while len(self._items) > self.max_entries:
                self._items.popitem(last=False)
        return token

    def take(self, token: str) -> _Pending | None:
        with self._lock:
            self._purge()
            return self._items.pop(token, None)

    def __len__(self) -> int:
        return len(self._items)

    def _purge(self) -> None:
        now = time.monotonic()
        for token in [t for t, item in self._items.items() if item.expires_at <= now]:
            del self._items[token]


class Recognizer:
    def __init__(self, model: Model, index: VectorIndex, settings: Settings, with_places: bool):
        self.model = model
        self.index = index
        self.settings = settings
        self.rules = settings.rules
        self.with_places = with_places
        self.refinements = RefinementStore(settings.refinement_ttl_s, settings.refinement_max)
        self.titles = TitleIndex([])
        self._catalog: tuple | None = None   # version du catalogue lu dans titles

    def refresh_titles(self) -> None:
        """Noms des lieux relus seulement quand places a changé (python pipeline.py places)."""
        if not self.with_places:
            return
        version = repository.catalog_version()
        if version != self._catalog:
            self.titles = TitleIndex(repository.landmarks())
            self._catalog = version

    def references(self, ids: list[int]) -> dict[int, Reference]:
        """Références, avec les lieux repères à portée de leur caméra (contours compris)."""
        return repository.load_references(ids, self.rules.facing_max_m if self.with_places
                                          else None)

    def sighting(self, reference: Reference) -> Sighting | None:
        return sighting(reference, self.rules, self.titles) if self.with_places else None

    def recognize(self, photo: Image.Image, gps: Gps | None,
                  token: str | None = None) -> Recognition:
        timer = _Timer()
        previous = self.refinements.take(token) if token else None
        if token and previous is None:
            logger.info("jeton d'affinement expiré ou inconnu (redémarrage ?) : photo seule")
        gps = gps or (previous.gps if previous else None)
        number = previous.photos + 1 if previous else 1
        with timer.step("PostgreSQL"):
            self.refresh_titles()
        among = self._local_ids(gps, timer)

        found = self._search([photo], True, number, among, timer)
        candidates = merge_candidates(previous.candidates if previous else (), found)
        decision = self._decide(candidates, gps, timer)
        crops = 0
        if decision.status != "MATCH_FOUND" and self.settings.crop_scales:
            images = crop_images(photo, self.settings.crop_scales)
            crops = len(images)
            # Plus de recherches, plus de hasards favorables : un recadrage doit au moins
            # ressembler moyennement, sinon il n'apporte que du bruit
            found = [candidate for candidate in self._search(images, False, number, among, timer)
                     if candidate.score >= self.rules.medium_score]
            candidates = merge_candidates(candidates, found)
            decision = self._decide(candidates, gps, timer)

        token = None
        if decision.status == "PARTIAL_MATCH":
            token = self.refinements.put(candidates[:2 * self.settings.top_k], gps, number)
        search = "globale" if among is None else f"locale ({len(among)} références) + globale"
        return Recognition(decision, candidates, timer.steps, search, crops,
                           previous is not None, token)

    def _local_ids(self, gps: Gps | None, timer: "_Timer") -> list[int] | None:
        if not gps or not gps.usable(self.rules):
            return None
        accuracy = gps.accuracy_m if gps.accuracy_m is not None else self.rules.gps_max_accuracy_m
        with timer.step("PostGIS"):
            return repository.ids_near(gps.latitude, gps.longitude,
                                       self.rules.gps_radius_m + accuracy)

    def _search(self, images, full: bool, number: int, among, timer: "_Timer") -> list[Candidate]:
        suffix = "" if full else " (recadrages)"
        with timer.step("MegaLoc" + suffix):
            vectors = self.model.embed(images, self.settings.batch_size)
        with timer.step("FAISS" + suffix):
            results = self.index.search(vectors, self.settings.top_k)
            if among:
                results += self.index.search(vectors, self.settings.top_k, among)
        scores: dict[int, float] = {}
        for reference_id, score in (hit for row in results for hit in row):
            scores[reference_id] = max(score, scores.get(reference_id, -1.0))
        kept = sorted(scores, key=scores.get, reverse=True)[:2 * self.settings.top_k]
        with timer.step("PostgreSQL" + suffix):
            references = self.references(kept)
        missing = [reference_id for reference_id in kept if reference_id not in references]
        if missing:
            logger.warning("IDs FAISS absents de reference_images : %s (index et base"
                           " désynchronisés ?)", missing[:10])
        return [Candidate(references[i], scores[i], full, frozenset({number}),
                          self.sighting(references[i]))
                for i in kept if i in references]

    def _decide(self, candidates: list[Candidate], gps: Gps | None, timer: "_Timer") -> Decision:
        with timer.step("décision"):
            duplicates = self.near_duplicates([c.id for c in candidates[:2 * self.settings.top_k]])
            return decide(candidates, self.rules, duplicates, gps)

    def near_duplicates(self, ids: list[int]) -> list[tuple[int, int]]:
        """Paires de références presque identiques (même photo publiée deux fois, rafale)."""
        if len(ids) < 2:
            return []
        similarity = (vectors := self.index.vectors(ids)) @ vectors.T
        threshold = self.rules.duplicate_similarity
        return [(a, b) for i, a in enumerate(ids) for j, b in enumerate(ids)
                if i < j and similarity[i, j] >= threshold]


class _Timer:
    def __init__(self):
        self.steps: dict[str, float] = {}

    @contextmanager
    def step(self, name: str):
        started = time.perf_counter()
        try:
            yield
        finally:
            elapsed = (time.perf_counter() - started) * 1000
            self.steps[name] = self.steps.get(name, 0.0) + elapsed


# ======================================================================== Explications (logs)

def describe(recognition: Recognition, rules: Rules, top: int = 5) -> list[str]:
    """Lignes de diagnostic d'une reconnaissance : candidats, sources, raisons de la décision."""
    decision = recognition.decision
    head = f"recherche {recognition.search}"
    if recognition.crops:
        head += f" | {recognition.crops} recadrages"
    if recognition.refined:
        head += " | combinée avec la photo précédente"
    lines = [head]
    best = recognition.candidates[0] if recognition.candidates else None
    for rank, candidate in enumerate(recognition.candidates[:top], start=1):
        lines.append(describe_candidate(rank, candidate, best))
    if decision.sources:
        known = sum(1 for source in decision.sources if source.known)
        labels = [f"{s.key} x{len(s.candidates)} ({s.score:.4f})"
                  + (f" [{s.doubtful}]" if s.doubtful else "") for s in decision.sources[:top]]
        lines.append(f"{len(decision.sources)} source(s), {known} de provenance connue : "
                     + " ; ".join(labels))
    lines.append("décision : " + explain(decision, rules))
    return lines


def describe_candidate(rank: int, candidate: Candidate, best: Candidate | None) -> str:
    reference = candidate.reference
    parts = [f"{rank}. réf {reference.id} | {candidate.score:.4f}",
             "photo entière" if candidate.full else "recadrage",
             f"{reference.latitude:.6f}, {reference.longitude:.6f}",
             "+".join(sorted(provenance_keys(reference))) or f"{reference.source}, auteur inconnu"]
    if best:
        parts.append(f"{distance_m(best.point, candidate.point):.0f} m du 1er")
    if (reference.same_spot_count or 0) >= 2:
        parts.append(f"géotag partagé x{reference.same_spot_count}")
    if reference.heading is not None:
        parts.append(f"cap {reference.heading:.0f}°")
    if candidate.seen:
        seen = candidate.seen
        parts.append(f"montre {seen.place.label} ({seen.evidence}"
                     + (f", {seen.distance_m:.0f} m)" if seen.distance_m else ")"))
    return " | ".join(parts)


def explain(decision: Decision, rules: Rules) -> str:
    if decision.status == "NO_MATCH":
        if decision.best_score is None:
            return "NO_MATCH, aucune référence retrouvée"
        return (f"NO_MATCH, meilleur score {decision.best_score:.4f}"
                f" < {rules.no_match_score:.2f}")
    place = decision.place
    place_text = (f"lieu {place.confidence} : {place.reason}" if place.found
                  else f"lieu non identifié : {place.reason}")
    location = decision.location
    position = f"position {location.confidence} : {location.reason}"
    if location.area:
        position += (f", zone de {location.area.radius_m} m autour de"
                     f" {location.area.latitude:.6f}, {location.area.longitude:.6f}")
    text = (f"{decision.status} | ressemblance {decision.visual} ({decision.best_score:.4f})"
            f" | {place_text} | {position}")
    if decision.status == "MATCH_FOUND":
        target = "lieu vérifié" if place.found else "zone de prise de vue"
        latitude, longitude = decision.destination
        text += (f" | confiance {decision.confidence} | carte : {target}"
                 f" {latitude:.6f}, {longitude:.6f}")
    return text
