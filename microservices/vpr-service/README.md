# Service VPR de Doroob

Le touriste envoie une photo depuis Doroob Mobile ; le service dit **quel lieu** elle montre et,
quand les preuves le permettent, **d'où** elle a été prise. MegaLoc décrit la photo, FAISS
retrouve les photos de référence qui lui ressemblent (Mapillary, Flickr), PostgreSQL/PostGIS donne
leur provenance et le catalogue des lieux (OpenStreetMap, avec leurs contours), S3 garde les
images. Deux tables seulement : `reference_images` et `places`. Le lieu que montre une référence
n'est jamais stocké : il se calcule à chaque reconnaissance.

## Sommaire

1. [Architecture](#1-architecture)
2. [Installation](#2-installation)
3. [Configuration et accès nécessaires](#3-configuration-et-accès-nécessaires)
4. [Réutiliser les ressources existantes](#4-réutiliser-les-ressources-existantes)
5. [Reconstruction complète](#5-reconstruction-complète)
6. [Commandes du pipeline](#6-commandes-du-pipeline)
7. [Démarrer le service](#7-démarrer-le-service)
8. [Contrat de l'API](#8-contrat-de-lapi)
9. [Moteur de reconnaissance](#9-moteur-de-reconnaissance)
10. [Index FAISS : flat16, flat ou IVF-PQ](#10-index-faiss--flat16-flat-ou-ivf-pq)
11. [Mémoire et ressources (Mac 8 Go)](#11-mémoire-et-ressources-mac-8-go)
12. [Logs](#12-logs)
13. [Validation depuis Doroob Mobile](#13-validation-depuis-doroob-mobile)
14. [Calibrage](#14-calibrage)
15. [Production](#15-production)
16. [Données, licences et Git](#16-données-licences-et-git)
17. [Dépannage](#17-dépannage)
18. [Limites connues](#18-limites-connues)

## 1. Architecture

Cinq fichiers Python, rien d'autre :

| Fichier | Rôle | Dépend de |
| --- | --- | --- |
| `config.py` | Variables d'environnement, chemins, format des embeddings, paramètres du modèle et de FAISS, règles de décision, limites ; validation complète au chargement | — |
| `repository.py` | PostgreSQL/PostGIS (références, recherche locale, catalogue des lieux et contours, lieux proches de chaque référence), S3 (images, URLs signées), verrous de fichiers | `config` |
| `engine.py` | MegaLoc, prétraitement, FAISS (recherche globale et locale), recadrages, décision multicritère, affinement par une deuxième photo, explications pour les logs | `config`, `repository` |
| `main.py` | FastAPI : démarrage contrôlé, `POST /recognitions`, `GET /health`, validation des requêtes, réponses JSON, concurrence bornée, logs HTTP | `config`, `repository`, `engine` |
| `pipeline.py` | Collecte, S3, enrichissement, lieux, embeddings, index, contrôles, `setup` (sous-commandes) | `config`, `repository`, `engine` (seulement `embed`, `check`) |

Aucun module ne dépend de `pipeline.py`, et aucune API externe (Mapillary, Flickr, Overpass)
n'intervient pendant une reconnaissance. Les autres fichiers : `requirements*.txt`,
`environment-macos.yml`, `.env.example`, ce README. Les données générées vivent dans `data/`
(ignoré par Git).

Chemin d'une photo :

```
photo ─► MegaLoc (embedding) ─► FAISS : recherche globale
                                 └─ + recherche locale si position exploitable (PostGIS → sélecteur FAISS)
        ─► références (PostgreSQL : provenance, géotag, cap, lieux repères et contours à portée)
        ─► lieu montré par chaque référence (titre, dans le site, face à, sur la place, au pied de)
        ─► décision : ressemblance / position de prise de vue / lieu
        ─► incertaine ? 18 recadrages déterministes, mêmes recherches, décision finale
        ─► JSON : MATCH_FOUND, PARTIAL_MATCH (+ jeton pour une 2e photo) ou NO_MATCH
```

## 2. Installation

### macOS Apple Silicon (MPS) : Miniforge / Conda

Les wheels pip de PyTorch et de faiss-cpu embarquent chacune leur `libomp` : chargées ensemble, deux
OpenMP coexistent et le processus peut planter. Les paquets conda-forge partagent une seule
`libomp` ; le service vérifie au démarrage qu'une seule est chargée.

```bash
# Miniforge : https://conda-forge.org/download
cd microservices/vpr-service
conda env create -f environment-macos.yml        # PyTorch + torchvision + FAISS + NumPy (conda-forge)
conda activate doroob-vpr
python -c "import torch; print(torch.backends.mps.is_available())"   # True attendu
```

Ne pas installer `torch`, `torchvision` ou `faiss-cpu` avec pip dans cet environnement (pas de
`pip install -r requirements-ml.txt` sur Mac) : c'est ce mélange qui réintroduit le conflit.
`KMP_DUPLICATE_LIB_OK=TRUE` n'est jamais nécessaire.

### Linux (CUDA ou CPU)

```bash
cd microservices/vpr-service
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-ml.txt -r requirements.txt
# Sans GPU : PyTorch CPU (voir l'en-tête de requirements-ml.txt), puis VPR_DEVICE=cpu dans .env
```

| Composant | macOS (conda-forge) | Linux (pip) |
| --- | --- | --- |
| Python | 3.12 | 3.12 |
| PyTorch / torchvision | 2.14.1 / 0.29.2 | 2.14.0 / 0.29.0 |
| FAISS (CPU) | 1.14.3 | 1.15.1 |
| NumPy | 2.x | 2.5.5 |

FAISS calcule sur le CPU ; MegaLoc, lui, reste sur le GPU (MPS ou CUDA). Il n'y a aucun repli
silencieux sur le CPU : sans GPU, le service refuse de démarrer tant que `VPR_DEVICE=cpu` n'est
pas écrit explicitement.

## 3. Configuration et accès nécessaires

```bash
cp -n .env.example .env     # puis remplir ; .env n'est jamais commité
```

Toutes les variables sont décrites dans `.env.example`. Au chargement, une seule erreur liste
toutes les valeurs invalides (`python main.py` et `python pipeline.py` s'arrêtent avant de charger
quoi que ce soit). Aucun chemin, IP, identifiant ou nom de bucket n'est écrit dans le code.

Accès dont un nouveau développeur a réellement besoin :

| Ressource | Pour quoi | Obligatoire |
| --- | --- | --- |
| PostgreSQL + PostGIS (`DB_*`) | références, catalogue, recherche locale | oui |
| Bucket S3 privé (`AWS_*`, lecture ; écriture pour `upload`) | images de référence, image comparative, embeddings | oui pour `embed` ; facultatif pour le service |
| GitHub + Hugging Face (une fois) | télécharger MegaLoc figé (`VPR_MEGALOC_REPO`) et ses poids | au premier lancement |
| Jeton Mapillary (`MAPILLARY_TOKEN`) | `collect`, `enrich` | seulement pour la collecte |
| Fichiers `data/` (embeddings, index, manifeste) | éviter de tout recalculer | recommandé |

## 4. Réutiliser les ressources existantes

C'est le cas normal : base, images, embeddings et index existent déjà. Rien n'est supprimé ni
recalculé sans raison.

1. **Base** : la même base PostgreSQL (ou une copie : `pg_dump -Fc` puis `pg_restore` sur une
   base où PostGIS est installé). Les migrations Laravel restent la source du schéma :
   `cd backend && php artisan migrate` ne fait qu'ajouter ce qui manque.
2. **Images** : le bucket S3 existant (`AWS_S3_BUCKET`, `AWS_DEFAULT_REGION`).
3. **Embeddings et index** : copier `data/embeddings/*.npz`, `data/megaloc.index` et
   `data/megaloc.index.json` (ou pointer `VPR_DATA_DIR`, `VPR_INDEX_PATH`,
   `VPR_EMBEDDINGS_DIR` vers eux). Pour partager entre machines, un préfixe privé du bucket
   convient : `aws s3 sync data/ s3://<bucket>/vpr-artifacts/data/ --exclude "*.lock"`.
4. **Modèle** : `VPR_MEGALOC_REPO` fige MegaLoc sur la révision `5fe0dd6` (tag v1.1), celle des
   embeddings existants. Au premier lancement, torch.hub télécharge cette révision une fois.
   L'empreinte des poids chargés est comparée à celle du manifeste : un autre modèle est refusé.
5. **Contrôle** : `python pipeline.py check` (le service arrêté : il charge lui aussi le modèle).

### Migration du catalogue (2026-12-08)

Deux migrations Laravel : `2026_12_08_100000` ajoute la colonne `places.area` (contour, ajout
seul : aucune ligne modifiée) ; `2026_12_08_100100` supprime `reference_place_links`. Rien
d'autre n'est touché : ni `reference_images` (géotags compris), ni les lignes de `places`, ni S3,
ni les embeddings, ni l'index.

```bash
# 1. Sauvegarde de la table supprimée (mot de passe demandé, rien d'écrit en clair)
pg_dump -h <hôte> -p <port> -U <utilisateur> -d doroob_db -t reference_place_links -Fc \
        -f reference_place_links.dump
# 2. Migrations
cd backend && php artisan migrate
# 3. Contours : la réponse OSM gardée date d'avant les contours, places la redemande seule
cd ../microservices/vpr-service && python pipeline.py places
```

Récupération : `php artisan migrate:rollback --step=1` recrée `reference_place_links` vide (même
structure), puis
`pg_restore -h <hôte> -p <port> -U <utilisateur> -d doroob_db --data-only -t reference_place_links reference_place_links.dump`
recharge ses lignes. Le code de cette version ne lit plus cette table.

Entre `migrate` et `places`, seuls les nœuds OSM peuvent être nommés (les chemins et relations
attendent leur contour) : `/health` l'indique.

### Anciens embeddings et index

```bash
python pipeline.py check --verify-legacy --samples 0 --retrieval 0   # un vecteur par ancien fichier
python pipeline.py index                                             # VPR_INDEX_TYPE (flat16)
```

Pourquoi `--verify-legacy` : les fichiers d'embeddings écrits avant le suivi des versions n'ont
pas d'empreinte de modèle. Ils ne sont pas déclarés compatibles parce qu'ils ont la bonne
dimension : un vecteur par fichier est recalculé avec le modèle chargé (≈ 1 téléchargement S3 et
1 passage MegaLoc par fichier, soit ~1 300 pour ~20 000 anciens embeddings). Similarité ≥ 0,99 :
le fichier est conforme et noté dans `data/embeddings/legacy-verification.json`. Un fichier
différent est signalé : le supprimer, puis `python pipeline.py embed` le recalcule. Sans
vérification, `index` refuse ces fichiers (ou les accepte sciemment avec
`--allow-unverified-legacy`) ; l'index actuel reste utilisable en attendant, avec un
avertissement dans `/health`.

## 5. Reconstruction complète

Sur une base vide (schéma créé par les migrations Laravel, PostGIS requis) :

```bash
python pipeline.py setup          # état des lieux, puis chaque étape manquante, dans l'ordre
```

`setup` enchaîne `collect` (si aucune référence), `upload`, `enrich`, `places` (si le catalogue
est vide ou importé sans contours), `embed` (qui actualise l'index). Chaque étape coûteuse
annonce son ampleur et demande confirmation ; sans terminal interactif, rien de coûteux ne
démarre sans `--yes`. Interrompu, il reprend là où il s'est arrêté.

## 6. Commandes du pipeline

| Commande | Fait | Reprise / idempotence | Coût |
| --- | --- | --- | --- |
| `collect [--source mapillary\|flickr\|all] [--grid 10] [--max-files N] [--refresh]` | Références Mapillary (zones découpées quand une réponse est pleine) et Flickr-Geo (licences CC BY, BY-SA, CC0) | Zones et fichiers terminés notés dans `data/pipeline-state.json`, jamais repassés sauf `--refresh` ; une zone en échec ou encore saturée reste à refaire ; doublons ignorés par `(source, external_id)` | API, quotas |
| `upload` | Images manquantes vers S3 (`reference-images/<id>.jpg`, JPEG) | Le bucket est listé d'abord : une image déjà présente n'est jamais retéléchargée ; 404/410 → `unavailable` | réseau, S3 |
| `enrich [--grid 10]` | Séquence, auteur et cap recalculé (`computed_compass_angle`) des références Mapillary, dans `source_metadata` ; géotags jamais modifiés | Seules les références d'une version d'enrichissement antérieure (`enrich_v`) sont redemandées ; une zone à jour n'est pas interrogée | API |
| `places [--refresh] [--from-file F] [--dry-run]` | Lieux OpenStreetMap avec leur contour (une requête Overpass, `out geom`) ; aucune association stockée | Réponse gardée dans `data/places/` et réutilisée (redemandée si elle date d'avant les contours) ; mise à jour par `(source, external_id)` : identifiants internes conservés, aucune ligne supprimée | 1 requête |
| `embed [--batch-size] [--workers] [--limit] [--include-unavailable] [--no-index] [--force]` | Embeddings manquants, puis index actualisé si les fichiers ont changé | Fichiers `.npz` atomiques, statuts `pending → processing → completed / failed / unavailable`, reprise après interruption, un seul lancement à la fois ; disque et mémoire vérifiés avant | S3, GPU |
| `index [--type flat16\|flat\|ivfpq] [--evaluate N] [--allow-unverified-legacy] [--force]` | Reconstruit l'index depuis les fichiers d'embeddings (aucun recalcul MegaLoc) | Validation complète avant écriture ; index et manifeste précédents gardés en `.bak` | CPU, mémoire |
| `check [--samples 3] [--retrieval 100] [--place NOM] [--verify-legacy] [--force]` | Contrôle des ressources, couverture de chaque lieu repère, pertinence de FAISS et de la décision (voir §13) | Lecture seule (sauf le fichier de vérification) | MegaLoc, N recherches |
| `setup [--yes]` | Étapes manquantes, dans l'ordre | voir §5 | selon les étapes |

Les appels aux API externes reprennent sur 429, 500, 502, 503, 504, délai dépassé, JSON invalide
ou incomplet (Overpass `remark`), en respectant `Retry-After`, avec une attente croissante et un
nombre de tentatives borné. `embed`, `index` et `check` refusent de tourner pendant que le service
tient MegaLoc et l'index en mémoire (`--force` pour passer outre).

## 7. Démarrer le service

```bash
conda activate doroob-vpr
cd microservices/vpr-service && python main.py   # ou python <chemin>/main.py depuis ailleurs
```

Ordre au démarrage : configuration → verrou (un seul service par dossier de données) → OpenMP →
PostgreSQL et PostGIS → MegaLoc (une fois, device affiché) → index FAISS (manifeste, empreinte,
dimension, premier calcul à vide) → IDs de l'index présents dans `reference_images` → S3 → FastAPI
sur `VPR_HOST:VPR_PORT` (défaut `0.0.0.0:8000`, joignable depuis le téléphone).

Composants indispensables : MegaLoc, FAISS, PostgreSQL. S'il en manque un, le service démarre
quand même pour l'expliquer : `/health` répond `"ready": false` avec la raison, et
`/recognitions` répond 503. S3 et le catalogue sont facultatifs : sans eux, pas d'image
comparative ou pas de nom de lieu, mais la reconnaissance fonctionne.

`GET /health` : `ready`, `reason`, `revision` (commit Git du code chargé), `device`,
`indexedReferences`, `checks` (megaloc, faiss, consistency, database, catalog, s3), `warnings`,
`load` (calculs en cours, en attente, capacité, jetons d'affinement). Chaque réponse porte aussi
l'en-tête `X-VPR-Revision` : c'est la preuve que le téléphone parle au bon processus.

## 8. Contrat de l'API

### `POST /recognitions` (multipart/form-data, synchrone)

| Champ | Obligatoire | Contenu |
| --- | --- | --- |
| `image` | oui | Photo (JPEG, PNG…), 10 Mo au plus (`VPR_MAX_UPLOAD_MB`) |
| `refinement_token` | non | Jeton reçu avec un `PARTIAL_MATCH` : la photo est combinée à la précédente |
| `latitude`, `longitude` | non | Position de prise de vue (les deux, ou aucune) |
| `location_accuracy_m` | non | Précision en mètres ; au-delà de `VPR_GPS_MAX_ACCURACY_M`, la position est ignorée |
| `location_source` | non | `device` (téléphone juste après la photo) ou `exif` (position enregistrée dans la photo) |
| en-tête `Accept-Language` | non | Langue du nom du lieu (puis anglais, français, nom principal) |

Une position invalide est ignorée (avertissement dans les logs), jamais bloquante.

### Réponses 200

```json
{
  "status": "MATCH_FOUND",
  "confidence": "MEDIUM",
  "visualConfidence": "HIGH",
  "locationConfidence": "LOW",
  "placeConfidence": "MEDIUM",
  "location": { "latitude": 31.6237, "longitude": -7.9934 },
  "place": {
    "id": "osm:way/1", "name": "Mosquée Koutoubia", "category": "mosque",
    "location": { "latitude": 31.6237, "longitude": -7.9934 },
    "source": "openstreetmap", "attribution": "© OpenStreetMap contributors (ODbL)"
  },
  "estimatedCameraLocation": { "center": { "latitude": 31.6236, "longitude": -7.9952 }, "radiusMeters": 100 },
  "referenceImage": { "url": "https://…signée…", "source": "flickr", "license": "CC BY 2.0",
                      "pageUrl": "https://www.flickr.com/photos/…" }
}
```

| Champ | Signification |
| --- | --- |
| `confidence` | La seule confiance montrée au touriste : jamais plus haute que la plus faible des confiances dont le résultat dépend (ressemblance et lieu, ou ressemblance et position) |
| `visualConfidence` | Ressemblance de la meilleure référence (similarité cosinus classée par seuils, jamais un pourcentage) |
| `locationConfidence` | Fiabilité de la position de **prise de vue** |
| `placeConfidence`, `place` | Présents seulement si un lieu du catalogue est identifié sans ambiguïté ; `place.location` = coordonnées vérifiées du lieu |
| `location` | Destination de la carte : coordonnées du lieu identifié, sinon centre de la zone de prise de vue |
| `estimatedCameraLocation` | Zone où la photo a probablement été prise (absente si la position est incertaine) |
| `referenceImage` | Image de référence la plus représentative, URL S3 signée temporaire, licence et page d'origine (crédits) |

```json
{ "status": "PARTIAL_MATCH", "visualConfidence": "HIGH", "locationConfidence": "LOW",
  "probableArea": { "center": { "latitude": 31.62, "longitude": -7.98 }, "radiusMeters": 270 },
  "area": { "center": { "latitude": 31.62, "longitude": -7.98 }, "radiusMeters": 270 },
  "refinementToken": "kvNiQ547zdUlx2U891KrcA" }
{ "status": "NO_MATCH" }
{ "status": "INVALID_IMAGE" }
```

`probableArea` n'est envoyée que si elle aide (rayon ≤ `VPR_MAX_AREA_RADIUS_M`) ; `area` est
l'ancien nom, gardé pour les versions précédentes de l'app. Une information inconnue est absente,
jamais inventée. La position du téléphone n'est jamais renvoyée.

### Erreurs

| HTTP | `code` | Cas |
| --- | --- | --- |
| 413 | `IMAGE_TOO_LARGE` | Photo au-delà de la limite |
| 422 | `INVALID_REQUEST` | Champ `image` absent |
| 503 | `SERVICE_UNAVAILABLE` | Composant indispensable absent (`detail` dit lequel), PostgreSQL injoignable |
| 503 | `SERVICE_BUSY` | Calcul et file d'attente pleins (`Retry-After: 5`) |
| 500 | `INTERNAL_ERROR` | Erreur inattendue (détail dans les logs, jamais dans la réponse) |

Une indisponibilité n'est jamais présentée comme `NO_MATCH`.

## 9. Moteur de reconnaissance

Trois questions, jamais confondues : **ressemblance** (la photo ressemble-t-elle à une
référence ?), **position de prise de vue** (où était l'appareil ?), **lieu** (quel lieu est
photographié ?). Le géotag d'une référence est la position de *son* appareil, pas celle du
monument ; le GPS du téléphone n'est que la position du touriste.

**Preuves indépendantes.** Les références d'un même auteur Flickr, d'un même auteur Mapillary (même
sur plusieurs séquences) ou d'une même séquence forment une seule source ; deux quasi-doublons
(similarité ≥ `VPR_DUPLICATE_SIMILARITY`) aussi. Toutes les références sans provenance connue
comptent ensemble pour une seule confirmation.

**Géotags douteux.** Coordonnées arrondies (moins de `VPR_MIN_COORDINATE_DECIMALS` décimales),
précision Flickr plus vague que la rue (`accuracy` < 16), même point posé sur plusieurs photos
d'un même auteur, ou même image publiée avec des géotags éloignés : la source compte pour la
ressemblance, jamais pour la position ; elle ne nomme un lieu que par son titre.

**Position de prise de vue.** Sources crédibles = score à moins de `VPR_SCORE_MARGIN` du meilleur.
Deux sources crédibles fiables à plus de `VPR_PLACE_RADIUS_M` l'une de l'autre : position
contestée (`LOW`, zone probable si elle reste utile). Sinon les confirmations indépendantes à
moins de `VPR_PLACE_RADIUS_M` font `HIGH` (≥ `VPR_MIN_SUPPORT_HIGH`) ou `MEDIUM`.

**Lieu montré par une référence.** Calculé à chaque recherche pour les références retrouvées,
à partir de `reference_images` (titre, géotag, cap) et de `places` (noms, contour) ; rien n'est
stocké. Les noms des lieux sont gardés en mémoire et relus dès que `places` change ; les contours
sont lus pour chaque recherche, à portée de caméra (`VPR_FACING_MAX_M`). Seuls les lieux repères comptent (mosquée, porte, palais, musée, tombeau, jardin, parc,
place, souk, fontaine, monument, point de vue, attraction) : ni restaurant, ni café, ni hôtel. Un
contour de plus de 1,5 km² (médina, palmeraie…) ne nomme rien ; un chemin ou une relation sans
contour (rempart, ligne ouverte) non plus. Dans l'ordre :

| Indice | Condition | Force |
| --- | --- | --- |
| titre | tous les mots distinctifs d'un nom du lieu dans le titre Flickr (fautes tolérées), lieu à moins de `VPR_TITLE_MAX_M` du géotag, un seul lieu possible (un mot comme « gardens » ou « mosquée » départage deux lieux de même nom) | 2 |
| dans le site | géotag dans le contour d'un site fermé : palais, mosquée, musée, tombeau, porte… (le plus petit si plusieurs s'emboîtent) | 3 |
| face à | cap de la caméra (Mapillary, recalculé si possible) vers le lieu, dans un champ de `VPR_CAMERA_FOV_DEG`, à moins de `VPR_FACING_MAX_M` ; le plus proche l'emporte | 2 |
| sur la place, dans le jardin | géotag dans un espace ouvert (place, jardin, parc), caméra tournée vers aucun autre lieu : on y voit souvent autre chose (le minaret depuis le jardin) | 1 |
| au pied de | sans cap (Flickr, panorama), à moins de `VPR_NEAR_MAX_M` du lieu | 1 |

**Lieu de la photo.** Votent les sources dont une référence ressemble au moins moyennement
(`VPR_MEDIUM_SCORE`) et montre un lieu ; les objets OpenStreetMap d'un même lieu (même nom
distinctif, à moins de `VPR_PLACE_RADIUS_M`) sont réunis. Parmi les références presque aussi
ressemblantes que la meilleure (marge `VPR_SCORE_MARGIN`), chaque source indépendante pèse la
force de son indice (dans le site 3, titre ou face à 2, sinon 1) ; le lieu retenu est celui qui
pèse le plus. Aucun lieu n'est nommé si la meilleure correspondance ne montre aucun lieu, si deux
lieux sont à égalité, si une source fiable aussi ressemblante a été prise à plus de
`VPR_MAX_PLACE_DISTANCE_M`, ou si le GPS en est trop loin. `HIGH` exige une ressemblance élevée,
`VPR_MIN_SUPPORT_HIGH` sources indépendantes et un indice de force 2 au moins ; sinon `MEDIUM`. Le
lieu le plus proche du touriste n'est jamais choisi par défaut.

**Position facultative (recherche hybride).** Avec une position assez précise, PostGIS sélectionne
les références prises à moins de `VPR_GPS_RADIUS_M` (+ précision) et FAISS ne compare la photo
qu'à elles (sélecteur d'IDs dans FAISS, pas un filtrage après coup), en plus de la recherche
globale habituelle. Le GPS départage deux scènes semblables situées ailleurs et compte pour une
confirmation s'il est proche de la prise de vue estimée ; s'il contredit les meilleures
références, le résultat reste incertain. Sans position, tout fonctionne en recherche globale.

**Recadrages (monument lointain, petit dans la photo).** Seulement si la photo entière donne
`PARTIAL_MATCH` ou `NO_MATCH` : 3 × 3 positions par échelle de `VPR_CROP_SCALES` (défaut 0,6 et
0,4 : 18 régions, un seul passage MegaLoc par lots). Un recadrage ne compte que s'il atteint
`VPR_MEDIUM_SCORE` (plus de recherches = plus de hasards favorables) ; son score ne remplace jamais
celui de la photo entière ; une preuve issue seulement de recadrages n'atteint jamais `HIGH` et
doit être confirmée par une seconde source pour nommer un lieu ou estimer une position.

**Deuxième photo.** Un `PARTIAL_MATCH` renvoie un jeton opaque (128 bits, usage unique,
`VPR_REFINEMENT_TTL_S`, au plus `VPR_REFINEMENT_MAX` en mémoire, perdu au redémarrage : la photo
est alors analysée seule). Avec ce jeton, seules restent les correspondances qu'aucune photo ne
contredit (même lieu du catalogue, ou prises à moins de deux rayons d'endroit) : la confiance
monte si les photos concordent, l'incertitude demeure si elles se contredisent. Seuls des
identifiants et des scores sont gardés, jamais la photo.

## 10. Index FAISS : flat16, flat ou IVF-PQ

| | `flat16` (défaut) | `flat` | `ivfpq` |
| --- | --- | --- | --- |
| Structure | `IndexIDMap2(IndexScalarQuantizer fp16)` | `IndexIDMap2(IndexFlatIP)` | `IndexIVFPQ`, produit scalaire, IDs PostgreSQL |
| Recherche | exacte sur des vecteurs en float16 (écart de score de l'ordre de 10⁻⁴) | exacte | approchée (`VPR_IVF_NPROBE` listes sur `VPR_IVF_NLIST`) |
| Mémoire par référence | 16,9 Ko | 33,8 Ko | ≈ 0,6 Ko (`VPR_PQ_M` = 528 octets de code) |
| 47 641 références | 0,8 Go | 1,6 Go | ≈ 70 Mo |
| 151 293 références | 2,6 Go | 5,1 Go | ≈ 130 Mo |

Les seuils de décision supposent des similarités cosinus exactes : `flat16` les garde, `ivfpq`
les approche.

Les embeddings ne changent pas avec le type d'index, et l'app non plus. Paramètres IVF-PQ :
`VPR_IVF_NLIST=1024` (≈ 4 √N listes, ramené à N/39 sur un petit jeu) ; `VPR_PQ_M=528`
sous-vecteurs de 16 dimensions (doit diviser 8448 ; 264 = plus petit et moins précis, 1056 =
l'inverse) ; `VPR_PQ_NBITS=8` (256 centroïdes, au moins 9 984 vecteurs pour l'entraînement) ;
`VPR_IVF_NPROBE=32`. La recherche locale ouvre toutes les listes mais ne compare que les IDs
sélectionnés.

Avant de basculer, mesurer sur tes données :

```bash
python pipeline.py index --type ivfpq --evaluate 500   # rappel@10 face à la recherche exacte
# satisfaisant : VPR_INDEX_TYPE=ivfpq dans .env ; sinon : python pipeline.py index (retour au type de .env)
```

L'évaluation compare, sur 500 vecteurs de la base, les 10 premiers résultats IVF-PQ à la recherche
exacte calculée en flux, sans charger un second gros index. L'index précédent reste en `.bak`.

## 11. Mémoire et ressources (Mac 8 Go)

- Un seul processus, un seul MegaLoc, un seul index ; un verrou empêche un second service sur le
  même dossier de données. `VPR_MAX_CONCURRENT=1` : une inférence à la fois, `VPR_MAX_WAITING`
  requêtes en attente au plus, `VPR_QUEUE_TIMEOUT_S` d'attente, puis 503 `SERVICE_BUSY`. Le calcul
  tourne hors de la boucle d'événements de FastAPI.
- MegaLoc + PyTorch ≈ 1,5 Go. Au démarrage, le service prévient si index + modèle dépassent 70 %
  de la mémoire de la machine. Sur 8 Go : `flat16` (≈ 2,6 Go pour 151 000 références) ; `ivfpq`
  seulement si la mémoire manque encore, après l'avoir évalué (§10).
- `embed`, `index` et `check` ne tournent pas en même temps que le service (verrou), et `embed`
  libère MegaLoc avant de construire l'index. `embed` vérifie avant de commencer l'espace disque
  (≈ 34 Ko par embedding) et la mémoire disponible (2 Go minimum), et annonce le volume S3.
- Les recadrages coûtent un passage MegaLoc sur 18 images, seulement pour les photos
  incertaines : 7,5 s mesurées sur un CPU à 2 cœurs, nettement moins attendu sur MPS (à lire dans
  les logs, ligne « temps »). `VPR_CROP_SCALES=0.5` (9 régions) les allège, une valeur vide les
  désactive.

## 12. Logs

Module `logging` uniquement. Chaque reconnaissance a un identifiant court (`[3fa1c2]`).

- `VPR_ENV=development` : taille et dimensions de la photo, device, position fournie ou non (source
  et précision, jamais les coordonnées), recherche locale ou globale, 5 meilleurs candidats (score,
  photo entière ou recadrage, géotag de la référence, provenance, distance au premier, cap, lieu
  montré et indice),
  sources indépendantes, raisons de la décision (ressemblance, lieu, position), image de
  référence (clé S3, jamais l'URL signée), temps par étape et total.
- `VPR_ENV=production` : identifiant, statut, durée, avertissements et erreurs ; le détail passe au
  niveau DEBUG. Ni photo, ni secret, ni URL signée, ni coordonnées du touriste.

Exemple de décision en développement :

```
[bc6fef] 1. réf 96 | 0.9070 | photo entière | 31.618590, -7.986011 | flickr:owner:A1 | 0 m du 1er
  | montre Palais El Badi (dans le site)
[bc6fef] décision : MATCH_FOUND | ressemblance HIGH (0.9070) | lieu HIGH : Palais El Badi (dans le
  site), 2 source(s) indépendante(s) | position HIGH : 2 confirmation(s) indépendante(s) à moins de
  100 m, zone de 100 m autour de … | confiance HIGH | carte : lieu vérifié 31.618500, -7.985800
```

## 13. Validation depuis Doroob Mobile

1. Service arrêté : `python pipeline.py check` — base, catalogue, embeddings, manifeste, MegaLoc,
   index, IDs, URL S3 signée, 3 références passées dans la vraie chaîne (similarité ≥ 0,95 avec
   leur vecteur), adresse à mettre dans l'app. Puis :
   - **couverture** de chaque lieu repère : références prises dans son contour ou à
     `VPR_PLACE_RADIUS_M`, avec image S3, avec embedding, réellement dans l'index (les 10 moins
     couverts ; `--place "badi"` pour un lieu précis). Un lieu sans référence indexée ne peut pas
     être reconnu, quelles que soient les règles ;
   - **pertinence** : N références (`--retrieval`, 100 par défaut) servent de photos de test, sans
     elles-mêmes, leur auteur, leur séquence ni leurs quasi-doublons : part des premières voisines
     prises au même endroit, scores, décisions, et lieu juste / autre lieu / aucun lieu pour celles
     qui montrent un lieu, avec les lieux les plus souvent manqués. C'est un test optimiste (une
     référence n'est pas une photo de touriste) : il montre où chercher, il ne calibre rien.
2. `python main.py`, puis sur le téléphone (même Wi-Fi) : `http://<IP du Mac>:8000/health` →
   `"ready": true` et la `revision` attendue (`ipconfig getifaddr en0` donne l'IP Wi-Fi du Mac).
3. `mobile/.env.local` : `EXPO_PUBLIC_VPR_API_URL=http://<IP>:8000/recognitions`,
   `EXPO_PUBLIC_VPR_MOCK=false`, puis `npx expo start --clear`. Chaque scan affiche dans le terminal
   Expo la révision du service qui a répondu : elle doit être celle de `/health`.
4. Pour chaque scénario, noter l'identifiant de la ligne de log et vérifier **séparément** :

| Scénario | Identité du lieu | Destination « See on map » | Position estimée | Confiance cohérente | Latence (log « en … ms ») |
| --- | --- | --- | --- | --- | --- |
| Monument de près | nom attendu | coordonnées du lieu | cercle proche de toi | HIGH ou MEDIUM | |
| Même monument à distance | idem (recadrages dans le log) | lieu, pas ta position | absente ou large | MEDIUM au plus si recadrages | |
| Autre angle, nuit | idem ou incertain | — | — | baisse plutôt que se tromper | |
| Dans un site (palais, jardin, musée) | nom du site | lieu | cercle dans le site | HIGH si plusieurs auteurs | |
| Hôtel, riad, restaurant | jamais nommés (pas des repères) | zone | zone | | |
| Ruelle sans nom | « Lieu reconnu » | zone sans itinéraire | zone | | |
| Lieu inconnu, hors zone | « Lieu non reconnu » | aucune | — | — | |
| GPS autorisé / refusé | identiques ou mieux avec GPS | — | — | log : « locale (n références) » ou « globale » | |
| Deuxième photo après PARTIAL | log : « combinée avec la photo précédente » | — | — | monte seulement si concordance | |

   Mémoire : moniteur d'activité (processus `python`) avant et pendant les scans. Erreurs : couper
   PostgreSQL → 503 et « Service indisponible » dans l'app, jamais « Lieu non reconnu ».
5. Une reconnaissance n'est pas « réussie » parce que HTTP 200 : seul compte un lieu juste, à la
   bonne destination, avec une confiance qui ne surestime pas.

## 14. Calibrage

Les seuils de `.env` sont provisoires et ne doivent pas être baissés pour « faire passer » des
photos. Méthode :

1. Constituer un jeu de vraies photos de touristes, jamais utilisées comme références : plusieurs
   centaines, monuments, ruelles, jardins, de jour et de nuit, de près et de loin, plus des photos
   hors de Marrakech ; noter pour chacune le lieu réel et la position de prise de vue.
2. Les envoyer au service avec `VPR_DEBUG=true` (candidats et scores dans la réponse) et
   l'identifiant de log.
3. Mesurer séparément : taux de `MATCH_FOUND` justes et faux, lieux justes, erreur de position
   (médiane, 90e centile), faux positifs hors zone, et la justesse de chaque niveau de confiance.
4. N'accepter `HIGH` que si sa justesse atteint un objectif fixé à l'avance (par exemple 95 %) ;
   sinon relever `VPR_HIGH_SCORE` ou `VPR_MIN_SUPPORT_HIGH`, pas l'inverse.
5. Mesurer à part l'apport des recadrages et de la position (comparer avec `VPR_CROP_SCALES=`
   vide, et sans position).

## 15. Production

- Un seul processus (`python main.py`), derrière une passerelle HTTPS (Laravel ou reverse proxy) qui
  gère l'authentification, les quotas et la taille maximale des requêtes ; `VPR_HOST=127.0.0.1`,
  `VPR_ENV=production`, `VPR_CORS_ORIGINS` restreint, `VPR_DEBUG=false`.
- Modèle figé : garder `VPR_MEGALOC_REPO` sur une révision, et `HF_HUB_OFFLINE=1` une fois les
  poids en cache (pas de mise à jour silencieuse des poids).
- Données versionnées dans un stockage privé : base (`pg_dump`), embeddings, index et manifeste.

## 16. Données, licences et Git

- Ne jamais commiter : `.env`, environnements (`.venv`, conda), `data/` (embeddings, index,
  manifestes, réponses OSM, verrous), poids, images de référence. `.gitignore` les exclut.
- Images : Mapillary (CC BY-SA 4.0) et Flickr (CC BY 2.0/4.0, CC BY-SA 2.0/4.0, CC0), dans un bucket
  privé, montrées par URL signée temporaire. L'app affiche discrètement la licence et un lien vers
  la page d'origine (qui crédite l'auteur) dans la vue agrandie de l'image. Lieux : © OpenStreetMap
  contributors (ODbL), mention en bas de la carte.
- Les photos des touristes ne sont jamais écrites : décodées en mémoire, oubliées après la
  réponse ; le fichier temporaire du formulaire est supprimé par le serveur à la fin de la requête.
- Les géotags d'origine ne sont jamais modifiés ; `enrich` n'ajoute que des métadonnées. Aucune
  association photo → lieu n'est stockée : corriger un lieu, c'est corriger `places` (nom,
  contour) ou OpenStreetMap, puis relancer `places`.

## 17. Dépannage

| Symptôme | Cause et remède |
| --- | --- |
| `conflit OpenMP` au démarrage | PyTorch ou FAISS installés par pip sur Mac : recréer l'environnement conda (§2) |
| `MegaLoc indisponible : VPR_DEVICE=mps impossible` | Python non arm64 ou PyTorch sans MPS : `conda activate doroob-vpr` |
| `index calculé avec le modèle …` | Autre révision ou autres poids : vérifier `VPR_MEGALOC_REPO`, le cache torch.hub |
| `index et manifeste désynchronisés` | Écriture interrompue : restaurer `megaloc.index.bak` et `megaloc.index.json.bak`, ou `python pipeline.py index` |
| `embeddings anciens … non vérifiés` | `python pipeline.py check --verify-legacy`, puis `index` |
| Le téléphone donne un ancien résultat | Comparer `revision` de `/health` et la révision dans le terminal Expo ; vérifier `EXPO_PUBLIC_VPR_MOCK=false` et l'IP |
| Plantage natif pendant `embed` | `faulthandler` affiche la pile de chaque thread et la dernière ligne `lot …` ; relancer avec `--batch-size 4 --workers 2`, envoyer la sortie et le rapport `.ips` de macOS |
| `SERVICE_BUSY` fréquent | Augmenter `VPR_MAX_WAITING` ou `VPR_QUEUE_TIMEOUT_S` ; sur GPU dédié, `VPR_MAX_CONCURRENT=2` |

## 18. Limites connues

- Règles non calibrées (§14) : le sens réel de `HIGH` reste à mesurer sur de vraies photos.
- Recadrages : leurs scores ne sont pas calibrés ; ils sont pour cela plafonnés à `MEDIUM`.
- Position facultative : sur Android, le sélecteur de photos retire souvent la position EXIF ; la
  recherche est alors globale. Le téléphone ne demande jamais la localisation pendant un scan.
- IVF-PQ : à évaluer sur les données réelles avant de l'activer (§10) ; ses vecteurs reconstruits
  sont approchés (détection des quasi-doublons moins précise).
- Panoramas Mapillary : décrits en une seule image équirectangulaire, moins bien reconnus.
- Lieu montré par une référence : déduit de son titre, de sa position et de son cap, jamais vu
  dans l'image. Une photo Flickr sans titre utile, prise hors d'un contour et à plus de
  `VPR_NEAR_MAX_M` d'un lieu, ne nomme rien ; un monument vu de loin (au-delà de
  `VPR_FACING_MAX_M`) n'est nommé que par des titres. Le champ de vision est supposé
  (`VPR_CAMERA_FOV_DEG`), et rien ne détecte un bâtiment qui en cache un autre.
- Contours : ceux d'OpenStreetMap ; un lieu mal tracé ou absent d'OSM ne peut pas être nommé.
- Jetons d'affinement en mémoire : perdus au redémarrage (la photo suivante est analysée seule).
