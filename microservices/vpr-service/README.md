# Doroob — service VPR (Visual Place Recognition)

Retrouve où une photo a été prise à Marrakech et, quand c'est possible, quel lieu elle montre, en la comparant à des images de référence (Mapillary, Flickr).

## Fonctionnement

**Hors ligne** (scripts, dans l'ordre) :

| Étape | Script | Résultat |
| --- | --- | --- |
| Collecte | `collect.py` | lignes `reference_images` (position, source, métadonnées) |
| Images | `upload_images.py` | images JPEG dans S3 (`reference-images/{id}.jpg`) |
| Embeddings | `generate_embeddings.py` | vecteurs MegaLoc dans `data/embeddings/*.npz` |
| Index | `build_index.py` | `data/megaloc.index` + manifeste `megaloc.index.json` |
| Lieux | `import_places.py`, `link_places.py` | tables `places` et `reference_place_links` |
| Contrôles | `audit_references.py`, `check_pipeline.py` | rapports, sans aucune écriture |

**En ligne** : `POST /recognitions`
1. la photo est lue en mémoire, orientée (EXIF) et réduite ;
2. MegaLoc calcule son descripteur, FAISS retrouve les références les plus ressemblantes ;
3. PostgreSQL donne leur position, leur provenance et les lieux auxquels elles sont associées ;
4. le moteur de décision (`decision.py`) répond séparément à trois questions : ressemblance, position de la prise de vue, lieu photographié ;
5. la réponse donne le lieu et ses coordonnées vérifiées quand il est identifié, sinon une zone, avec l'image de référence (URL S3 temporaire) et ses crédits.

La photo du touriste n'existe que le temps de la requête : elle n'est ni conservée ni journalisée. Le service ne recalcule aucun embedding et ne reconstruit jamais l'index.

## Prérequis

- **Python 3.12**.
- **macOS 14 ou plus sur puce Apple** (calcul sur MPS), ou **Linux** (CUDA, ou CPU à choisir explicitement).
- **PostgreSQL avec PostGIS 3**, schéma créé par les migrations Laravel de `backend/` (PHP 8.1+, Composer).
- **Accès au bucket S3** des images de référence : lecture pour le service, écriture pour `upload_images.py`.
- **Les données** (base, images, embeddings, index) : voir « Données nécessaires ».
- **Internet au premier lancement** : `torch.hub` télécharge le code de MegaLoc et ses poids (mis en cache dans `~/.cache/torch` et `~/.cache/huggingface`).

## Installation

### macOS Apple Silicon (recommandé)

```bash
cd microservices/vpr-service
conda env create -f environment-macos.yml     # Miniforge : https://conda-forge.org/download
conda activate doroob-vpr
pip install -r requirements-dev.txt          # tests
python -c "import torch; print(torch.backends.mps.is_available())"   # True attendu
```

Pourquoi conda-forge : les wheels pip de PyTorch et de `faiss-cpu` embarquent chacune leur propre `libomp`. Dans le service, qui charge les deux, deux copies d'OpenMP s'initialisent (« OMP: Error #15 » ou plantage). Dans `environment-macos.yml`, PyTorch et FAISS dépendent du même paquet `llvm-openmp`. C'est vérifié dans les paquets osx-arm64 : `libtorch` 2.14.1 et `libfaiss` 1.14.3 chargent tous deux `@rpath/libomp.dylib`, et `libtorch` est lié à Metal et MPS. Ni lien symbolique ni `KMP_DUPLICATE_LIB_OK` ne sont nécessaires.

Le service vérifie au démarrage qu'une seule bibliothèque OpenMP est chargée. Sinon, il refuse de démarrer avec la marche à suivre, au lieu de planter plus tard.

### Linux

```bash
cd microservices/vpr-service
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-ml.txt -r requirements-dev.txt
```

Sans GPU NVIDIA, installer PyTorch en version CPU (voir l'en-tête de `requirements-ml.txt`) et mettre `VPR_DEVICE=cpu` dans `.env`.

### Versions

| Paquet | pip (Linux) | conda-forge (macOS) |
| --- | --- | --- |
| torch / pytorch | 2.14.0 | 2.14.1 |
| torchvision | 0.29.0 | 0.29.2 |
| faiss-cpu | 1.15.1 | 1.14.3 |
| numpy | 2.5.5 (Python ≥ 3.12) | 2.x |

Les wheels pip de torch 2.14 n'existent sur Mac que pour puce Apple et macOS ≥ 14. Sous Linux x86_64, la version PyPI tire les bibliothèques CUDA 13 (plusieurs Go). Après tout changement de PyTorch, `check_pipeline.py` vérifie que les embeddings existants restent compatibles.

## Configuration

```bash
cp -n .env.example .env      # sans écraser un .env existant
```

Chaque variable est documentée dans `.env.example`. Au démarrage, toutes les variables `VPR_*` sont validées ; une seule erreur liste toutes les valeurs fautives. Aucun chemin, aucune adresse IP, aucun identifiant ni aucune région n'est écrit dans le code.

| Variable | Rôle |
| --- | --- |
| `DB_*` | PostgreSQL (`DB_NAME` et `DB_USER` obligatoires) |
| `AWS_*` | S3 ; `AWS_DEFAULT_REGION` = région du bucket (indispensable aux URLs signées) |
| `VPR_DEVICE` | `auto` (CUDA, sinon MPS, sinon erreur), `mps`, `cuda`, `cpu` ; jamais de repli silencieux sur le CPU |
| `VPR_MEGALOC_REPO` | dépôt torch.hub ; `gmberton/MegaLoc:<commit>` le fige |
| `VPR_DATA_DIR`, `VPR_INDEX_PATH`, `VPR_EMBEDDINGS_DIR` | chemins des données (relatifs au dossier du service) |
| `VPR_ENV` | `development` (logs détaillés) ou `production` |
| `VPR_*_SCORE`, `VPR_*_M`... | règles de décision, voir « Calibrer les règles » |

## Base de données (PostgreSQL + PostGIS)

Le schéma est géré par les migrations Laravel du backend (`backend/.env` avec `DB_CONNECTION=pgsql`) :

```bash
cd backend && composer install && php artisan migrate
```

| Table | Contenu |
| --- | --- |
| `reference_images` | photos de référence : coordonnées d'origine (jamais modifiées), source, `source_metadata`, `storage_key`, `embedding_status` |
| `places` | catalogue des lieux : noms (par langue), catégorie, coordonnées vérifiées, source, licence, tags d'origine |
| `reference_place_links` | association photo ↔ lieu (plusieurs à plusieurs) : méthode, confiance, score, preuves, statut `auto` / `validated` / `rejected` |

Les informations d'un lieu ne sont stockées qu'une fois, dans `places`. Une photo y est seulement reliée.

## Données nécessaires

Le code seul ne suffit pas pour une reconnaissance réelle. Aucune de ces données n'est dans Git (`data/` est ignoré).

| Ressource | Obtenir | Volume indicatif |
| --- | --- | --- |
| Lignes `reference_images` | `collect.py` (jeton Mapillary, Flickr-Geo via DuckDB) | ~150 000 lignes |
| Images de référence | `upload_images.py` vers un bucket S3 privé | ~150 000 JPEG |
| Embeddings | `generate_embeddings.py` | 33,8 Ko par image (≈ 5,1 Go pour 151 202) |
| Index FAISS | `build_index.py` | même taille que les embeddings, chargée en RAM |
| Catalogue des lieux | `import_places.py` puis `link_places.py` | quelques milliers de lieux |
| Poids MegaLoc | automatique au premier lancement | ~1 Go en cache |

Pour éviter de tout recalculer, un développeur peut récupérer un instantané privé de l'équipe :

```bash
# Export (un membre de l'équipe)
pg_dump -Fc -t reference_images -t places -t reference_place_links "$DATABASE_URL" > vpr.dump
aws s3 sync data/ s3://<bucket-privé>/vpr-artifacts/<date>/ --exclude "*.lock" --exclude "*.bak"

# Import (nouveau développeur, après les migrations)
pg_restore --data-only -d "$DATABASE_URL" vpr.dump
aws s3 sync s3://<bucket-privé>/vpr-artifacts/<date>/ data/
python check_pipeline.py      # modèle, index et base compatibles ?
```

Ne jamais publier ces fichiers ni les images. Licences à respecter :
- Mapillary : CC BY-SA 4.0 ;
- Flickr : licence propre à chaque photo, gardée dans `source_metadata` ;
- OpenStreetMap : ODbL, avec la mention « © OpenStreetMap contributors » affichée dans l'app.

## Embeddings

```bash
python generate_embeddings.py                   # tout ce qui manque
python generate_embeddings.py --limit 200       # essai court
python generate_embeddings.py --batch-size 8 --workers 4
```

- **Reprise** : une référence déjà présente dans un `.npz` n'est jamais recalculée. Le script ne régénère rien de lui-même ; seules les images manquantes sont traitées.
- **Statuts** :
  - `pending`, puis `processing` pendant le calcul ;
  - `completed` : enregistrée dans un `.npz` ;
  - `failed` : erreur passagère, réessayée au lancement suivant ;
  - `unavailable` : image absente de S3, ignorée sauf avec `--include-unavailable`.

  Après une interruption, les lignes restées en `processing` repassent en `pending`.
- **Sûreté** : un seul lancement à la fois (verrou), écriture atomique de chaque lot, validation (dimension, valeurs finies, normalisation L2) avant écriture.
- **Versions** : chaque fichier porte la version du prétraitement (`embedding_format.py`) et l'empreinte des poids du modèle. Les fichiers plus anciens, sans version, sont acceptés et signalés ; leur compatibilité se vérifie par échantillon avec `check_pipeline.py`.

### Plantage « segmentation fault »

Un plantage natif ne se corrige pas en changeant des paramètres au hasard. La cause se lit dans la pile d'appels :

1. Relance le script. `faulthandler` est actif : au plantage, il affiche la pile Python de chaque thread. La dernière ligne `lot X..Y : ...` indique l'étape (« téléchargement » ou « MegaLoc ») et les références en cours.
2. Sur macOS, le rapport complet est dans Console.app, Rapports de plantage (`~/Library/Logs/DiagnosticReports/python*.ips`). La section « Crashed Thread » nomme la bibliothèque fautive : `libomp`, `libtorch_cpu`, `MPS`/`Metal`, `_imaging` (Pillow)…
3. Envoie ces deux sorties avec `pip list` (ou `conda list`). Pistes à confirmer par cette pile :
   - deux OpenMP (installation pip) ;
   - mémoire unifiée saturée : certaines images Flickr stockées en très grand format sont converties en tenseurs pleine résolution avant la réduction à 322 px ;
   - bug MPS propre à la version de macOS ou de PyTorch.

   `--batch-size` et `--workers` réduisent la mémoire utilisée sans désactiver MPS.

## Index FAISS

```bash
python build_index.py            # construit, valide, écrit le manifeste ; l'ancien index devient .bak
python build_index.py --test     # une référence au hasard doit retrouver son propre vecteur
```

Ce script ne charge pas PyTorch (sauf `--test`). Il refuse les dimensions inattendues, les valeurs non finies, les vecteurs non normalisés, les IDs en double et le mélange d'embeddings de modèles ou de prétraitements différents. Au démarrage, le service compare le manifeste au modèle chargé et refuse un index incompatible.

## Catalogue des lieux

1. **Auditer d'abord ce qui existe**, sans appel réseau :

   ```bash
   python audit_references.py
   ```

   Le rapport montre :
   - la couverture des métadonnées (auteur, séquence, titre…) ;
   - les géotags partagés ou arrondis ;
   - les mots de lieux les plus fréquents dans les titres ;
   - une fois les lieux associés, l'écart réel entre le géotag d'une photo et le lieu qu'elle montre.
2. **Importer les lieux OpenStreetMap**, en une seule requête Overpass pour toute la zone. La réponse brute est gardée dans `data/places/` :

   ```bash
   python import_places.py --dry-run
   python import_places.py
   python import_places.py --from-file data/places/osm-AAAAMMJJ-HHMMSS.json   # réimport hors ligne
   ```

3. **Associer les photos aux lieux** par leur titre :

   ```bash
   python link_places.py --dry-run
   python link_places.py
   ```

   - Un titre qui nomme un seul lieu plausible donne un lien `MEDIUM`. Les mots distinctifs sont comparés en plusieurs langues : « Mezquita Koutubia » ↔ « Koutoubia ».
   - Plusieurs lieux possibles donnent un lien `LOW` pour chacun. Ces liens sont à valider et ne servent jamais à nommer un lieu.
   - Jamais de lien automatique `HIGH`, et jamais « le lieu le plus proche » : le titre doit nommer le lieu.
   - Les liens validés ou rejetés à la main ne sont jamais réécrits.

   Validation humaine :

   ```sql
   UPDATE reference_place_links SET status = 'validated', updated_at = NOW() WHERE id = 123;
   UPDATE reference_place_links SET status = 'rejected',  updated_at = NOW() WHERE id = 456;
   ```

4. **Compléter Mapillary** avec la séquence et l'auteur de chaque image. Sans eux, les images Mapillary ne comptent ensemble que pour une confirmation :

   ```bash
   python backfill_mapillary.py      # mêmes zones que collect.py, une requête par zone
   ```

Les titres et descriptions Flickr ne sont pas collectés aujourd'hui (seulement `title`). Les tags ne peuvent donc pas servir. Wikidata et Overture Maps sont de bonnes sources complémentaires : leur import n'est pas encore écrit.

## Vérifier, puis démarrer

```bash
python check_pipeline.py            # lecture seule ; à lancer avant le service, pas en même temps
uvicorn main:app --host 0.0.0.0 --port 8000
```

`check_pipeline.py` vérifie, dans l'ordre :
1. la configuration ;
2. PostgreSQL, PostGIS et le catalogue ;
3. MegaLoc et l'index (device, OpenMP, version et empreinte du modèle, dimension) ;
4. la présence des IDs de l'index dans la base ;
5. la cohérence entre fichiers d'embeddings et index ;
6. plusieurs images de référence lues par URL S3 signée, comme dans l'app ;
7. le retour de ces images dans la chaîne : chacune doit retrouver son propre vecteur.

`GET /health` renvoie `ready` (moteur chargé et base joignable), puis le détail dans `checks` :
- `engine` : device et avertissements ;
- `database` : vérifiée à chaque appel ;
- `places` ;
- `index` : IDs retrouvés en base ;
- `s3` : une vraie image lue par URL signée au démarrage.

## Test réel depuis l'application

Ordinateur et téléphone sur le même Wi-Fi, service démarré avec `--host 0.0.0.0`.

1. Sur le téléphone, ouvre `http://<IP de l'ordinateur>:8000/health` dans le navigateur : `"ready": true` attendu.
2. Dans `mobile/.env.local` :

   ```
   EXPO_PUBLIC_VPR_API_URL=http://<IP de l'ordinateur>:8000/recognitions
   EXPO_PUBLIC_VPR_MOCK=false
   ```

   Pour le Web, utilise `http://localhost:8000/recognitions`.
3. `cd mobile && npx expo start --clear` : Android ou iOS par le QR code (mode LAN, pas `--tunnel`), Web avec la touche `w`.
4. Prends une vraie photo ou choisis-en une dans la galerie, valide, puis ouvre « See on map ».
   - Lieu identifié : marqueur sur ses coordonnées vérifiées et itinéraire à pied.
   - Sinon : une zone, sans itinéraire.

   La position actuelle du téléphone, si elle est autorisée, est affichée à part.
5. Suis le terminal du service (ci-dessous) et celui d'Expo (lignes `[VPR]`).

## Moteur de décision

Trois questions sont distinctes, avec une confiance chacune (`HIGH`, `MEDIUM`, `LOW`) :

| Question | Fondée sur | Ce que ce n'est pas |
| --- | --- | --- |
| Ressemblance (`visualConfidence`) | score cosinus de la meilleure référence | une probabilité |
| Position de la prise de vue (`locationConfidence`) | géotags de sources indépendantes et fiables | la position du lieu photographié |
| Lieu (`placeConfidence`) | liens vers le catalogue, coordonnées vérifiées | le point le plus proche |

- **Une source = une seule confirmation** : même photographe Flickr, même séquence Mapillary ou même image (quasi-doublons, similarité ≥ `VPR_DUPLICATE_SIMILARITY`). Toutes les références sans provenance connue ne comptent ensemble que pour une.
- **Les géotags douteux ne situent rien** :
  - coordonnées arrondies (moins de `VPR_MIN_COORDINATE_DECIMALS` décimales) ;
  - géotag identique sur plusieurs photos du même auteur (point posé à la main).
- **Position** :
  - `HIGH` : au moins `VPR_MIN_SUPPORT_HIGH` sources indépendantes et fiables à moins de `VPR_PLACE_RADIUS_M` ;
  - `MEDIUM` : une seule source ;
  - `LOW` : sources aussi ressemblantes ailleurs, ou géotags douteux.
- **Lieu** : nommé seulement si le meilleur lien utilisable a une ressemblance ≥ `VPR_MEDIUM_SCORE`, sans lieu concurrent presque aussi ressemblant et sans source fiable aussi ressemblante prise à plus de `VPR_MAX_PLACE_DISTANCE_M`.
  - `HIGH` exige une ressemblance élevée et plusieurs sources indépendantes, ou un lien validé à la main.
- **Statut** :
  - `MATCH_FOUND` si la ressemblance est au moins `MEDIUM` et que le lieu est identifié, ou que la position est au moins `MEDIUM` ;
  - sinon `PARTIAL_MATCH`, avec une zone quand elle reste sous `VPR_MAX_AREA_RADIUS_M` ;
  - `NO_MATCH` sous `VPR_NO_MATCH_SCORE`.
- `confidence` (globale) n'est jamais plus haute que l'élément le plus faible sur lequel le résultat repose.

Cas réel corrigé : trois photos Flickr d'un même auteur (« Mezquita Koutubia »), au même géotag posé à environ 640 m du monument, donnaient `MATCH_FOUND HIGH` à cette mauvaise position. Désormais, elles ne comptent que pour une source et leur géotag est jugé douteux. Le lieu nommé dans le titre (Koutoubia, catalogue OSM) donne une destination vérifiée avec une confiance `MEDIUM`. Sans catalogue, le résultat devient `PARTIAL_MATCH` sans zone. Ce cas est couvert par les tests (`tests/test_decision.py`).

## Contrat de l'API

`POST /recognitions` en `multipart/form-data`, champ `image`. L'en-tête `Accept-Language` (`en`, `fr`, `es`, `it`) choisit la langue de `place.name`.

| Cas | HTTP | Corps |
| --- | --- | --- |
| Lieu identifié | 200 | `MATCH_FOUND` + `place` (`id`, `name`, `category`, `location`, `source`, `attribution`) ; `location` = coordonnées du lieu |
| Position confirmée, lieu non identifié | 200 | `MATCH_FOUND` + `estimatedCameraLocation` (`center`, `radiusMeters`) ; `location` = centre de la zone |
| Lieu ou position incertains | 200 | `PARTIAL_MATCH` + `probableArea` si elle reste assez petite (`area` : ancien nom, conservé) |
| Aucune correspondance | 200 | `{"status": "NO_MATCH"}` |
| Photo illisible | 200 | `{"status": "INVALID_IMAGE"}` |
| Photo trop lourde | 413 | `{"code": "IMAGE_TOO_LARGE"}` |
| Moteur, base indisponible, ou index et base désynchronisés | 503 | `{"code": "SERVICE_UNAVAILABLE", "detail": "..."}` |

`MATCH_FOUND` contient toujours `confidence`, `visualConfidence` et `locationConfidence`. `placeConfidence` est présent avec `place`, et `referenceImage` (URL S3 temporaire et crédits) quand l'image est disponible. Les champs historiques (`status`, `location`, `confidence`, `referenceImage`, `area`) sont conservés. Avec `VPR_DEBUG=true`, la réponse liste aussi les candidats (calibrage uniquement).

## Logs

Au démarrage, le service affiche :
- les règles appliquées, marquées provisoires ;
- l'index (taille, références, device, temps de chargement) ;
- les avertissements du manifeste ;
- la concordance des IDs entre index et base ;
- le catalogue ;
- l'accès S3 vérifié.

Pour chaque photo, des lignes marquées du même identifiant (valeurs d'exemple) :

```
[3584eb] photo reçue de 192.168.1.42
[3584eb] photo de 412 Ko, 1024 x 768 px envoyés à MegaLoc
[3584eb] 5 meilleurs résultats FAISS :
[3584eb]   1. réf 31878 | score 0.6374 | 31.621465, -7.999988 | flickr:owner:22662305@N04 | 0 m du 1er | géotag partagé x3 | lieux : Koutoubia (title_match, MEDIUM, auto)
[3584eb] sources : 3 source(s), 2 de provenance connue : flickr:owner:22662305@N04 x3 (0.6374) [géotag identique sur 3 photos du même auteur] ; ...
[3584eb] décision : MATCH_FOUND, confiance MEDIUM | ressemblance HIGH (0.6374) | lieu MEDIUM : Koutoubia (title_match), 1 source(s) indépendante(s) | position LOW : position inconnue : géotag identique sur 3 photos du même auteur | carte : lieu vérifié 31.623670, -7.993720
[3584eb] image de référence : reference-images/31878.jpg (URL S3 signée, 3600 s)
[3584eb] temps : prétraitement 14 ms | MegaLoc 180 ms | FAISS 95 ms | PostgreSQL 6 ms | total 310 ms
```

Jamais de photo, d'URL signée ni de secret dans les logs. Avec `VPR_ENV=production`, le détail des candidats et des sources passe au niveau DEBUG ; la décision et les temps restent visibles.

## Calibrer les règles

Les valeurs de `.env.example` sont **provisoires**. Elles ne doivent pas être baissées pour obtenir plus de résultats positifs. On les ajuste sur des mesures :

1. **Jeu de test externe**, jamais dans le dépôt. Il comprend des photos réelles de lieux variés de Marrakech, sous plusieurs angles et lumières, et des photos hors de Marrakech :

   ```bash
   python benchmark_megaloc.py --dataset ~/doroob-evaluation --csv resultats.csv
   ```

   Le format de `ground_truth.csv` est décrit en tête du script. Le script mesure séparément :
   - le taux de reconnaissance, d'incertitude et de non-reconnaissance ;
   - les faux positifs hors zone ;
   - la justesse du lieu nommé ;
   - l'erreur de la destination en mètres ;
   - la justesse par niveau de confiance et par condition (nuit, angle…) ;
   - le recouvrement des scores justes et faux.
2. **Distances géotag → lieu** données par `audit_references.py` (médiane, 90 %) : elles fixent `VPR_MAX_PLACE_DISTANCE_M` et la distance maximale de `link_places.py`.
3. **Objectif de `HIGH`** : fixer une exigence mesurable, par exemple « au moins 95 % des résultats HIGH sont justes sur le jeu de test », et ne garder ce niveau que s'il la tient.

## Performance et passage à l'échelle

- **`IndexFlatIP`** : recherche exacte. Chaque requête parcourt tous les vecteurs : temps proportionnel à N × 8448, à mesurer dans les logs (`FAISS ... ms`).
- **Mémoire** : N × 8448 × 4 octets, soit 5,11 Go pour 151 202 références, chargés entièrement au démarrage.
- **Ajout** : sans réentraînement.
- **Concurrence** : MegaLoc est sérialisé par un verrou (un seul calcul GPU à la fois). Les requêtes HTTP restent synchrones.
- **Pistes à évaluer avant tout changement**, en comparant au Flat le rappel@10 sur un jeu de requêtes, la mémoire et la latence p95 :
  - `IVF` : recherche plus rapide, entraînement nécessaire, mémoire inchangée ;
  - `HNSW` : très rapide et bon rappel, construction lente, mémoire du graphe en plus ;
  - `PQ` / `IVF-PQ` (éventuellement avec OPQ et réordonnancement exact) : mémoire divisée par 50 à 200, au prix du rappel.

  Sous environ un million de références, le Flat reste le choix le plus simple tant que la RAM et la latence mesurées le permettent.

## Tests

```bash
python -m pytest
```

Les tests unitaires couvrent :
- le moteur de décision, dont le cas Koutoubia réel, les auteurs et séquences, les doublons, les métadonnées manquantes et les coordonnées douteuses ;
- les lieux concurrents ;
- le contrat de l'API ;
- les erreurs S3 et la désynchronisation index / base ;
- la reprise et les statuts des embeddings, et la construction de l'index ;
- le catalogue (lecture Overpass, association par titre) ;
- le contrôle OpenMP et la configuration.

Ils utilisent des doublures clairement identifiées : ni MegaLoc, ni PostgreSQL, ni S3. Un test avec doublure n'est jamais une reconnaissance réelle. La validation réelle passe par `check_pipeline.py`, puis par l'application.

## Problèmes connus

| Symptôme | Cause | Solution |
| --- | --- | --- |
| `Conflit OpenMP` au démarrage, ou `OMP: Error #15` | torch et faiss installés par pip sur macOS | environnement conda-forge (voir Installation) |
| `VPR_DEVICE=mps impossible` | PyTorch sans MPS ou macOS < 14 | `environment-macos.yml`, macOS 14+ ; sinon `VPR_DEVICE=cpu` explicite |
| `segmentation fault` pendant les embeddings | à identifier | section « Plantage » ci-dessus |
| `S3 refuse l'URL signée ... region` | région du bucket inconnue | `AWS_DEFAULT_REGION` dans `.env` |
| `PostGIS absent` | migrations non appliquées | `php artisan migrate` (PostgreSQL) |
| `Catalogue des lieux absent` | migrations `places` non appliquées | migrations, puis `import_places.py` et `link_places.py` |
| `Index incompatible avec le modèle chargé` | autre modèle ou autre prétraitement | revenir au modèle d'origine (`VPR_MEGALOC_REPO`) ou recalculer les embeddings |
| `ABSENTE de reference_images` | base modifiée depuis la construction de l'index | même base que l'index, ou nouvelle construction |
| Embeddings non indexés (`check_pipeline` étape 5) | index plus ancien que les embeddings | `python build_index.py` |
| `/health` injoignable depuis le téléphone | `--host 0.0.0.0` oublié, pare-feu, Wi-Fi isolé | voir « Test réel » ; sinon partage de connexion du téléphone |

## Limites actuelles

- Règles non encore calibrées sur un jeu de test réel.
- Fusion de la deuxième photo non gérée (`refinementToken`).
- Quota invité et authentification non gérés : ils passeront par Laravel.
- Catalogue : OSM seulement ; titres Flickr seulement (pas de tags ni de descriptions collectés). Wikidata et Overture restent à écrire.
- Mapillary sans séquence tant que `backfill_mapillary.py` n'a pas tourné.
- Index entièrement en mémoire (Flat).
