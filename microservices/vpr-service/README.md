# Doroob — service VPR (Visual Place Recognition)

Retrouve la position d'une photo prise à Marrakech en la comparant à des images de référence (Mapillary, Flickr).

## Fonctionnement

**Hors ligne** (scripts, dans l'ordre) :

| Étape | Script | Résultat |
| --- | --- | --- |
| 1 | `collect.py --source all` | Références Mapillary et Flickr dans PostgreSQL (`reference_images`) |
| 2 | `upload_images.py` | Images converties en JPEG dans S3 (`reference-images/{id}.jpg`) |
| 3 | `generate_embeddings.py` | Vecteurs MegaLoc (8448 dimensions) dans `data/embeddings/*.npz` |
| 4 | `build_index.py` (`--test` pour vérifier) | Index FAISS `data/megaloc.index` |

**En ligne** : `POST /recognitions`
1. La photo est lue (10 Mo max), son orientation EXIF est corrigée, puis elle est réduite.
2. MegaLoc calcule son vecteur et FAISS renvoie les 10 références les plus ressemblantes.
3. PostgreSQL donne leurs positions. `decision.py` décide :
   - le meilleur score est trop bas : `NO_MATCH` ;
   - une autre référence presque aussi ressemblante se trouve ailleurs : `PARTIAL_MATCH`, avec une zone probable si elle fait moins de 500 m de rayon ;
   - sinon : `MATCH_FOUND`, au centre des références qui confirment le lieu, avec une confiance `HIGH`, `MEDIUM` ou `LOW`.
4. L'image de référence est renvoyée par une URL S3 temporaire, avec les crédits de sa licence.

Le service réutilise l'index existant : il ne recalcule aucun embedding et ne reconstruit jamais l'index.
La photo du touriste n'existe que le temps de la requête : elle n'est ni conservée ni journalisée.

## Installation

```bash
cd microservices/vpr-service
python3 -m venv .venv
source .venv/bin/activate
pip install torch torchvision numpy faiss-cpu fastapi "uvicorn[standard]" python-multipart \
            pillow "psycopg[binary]" python-dotenv boto3 tqdm requests duckdb matplotlib
pip install -r requirements-dev.txt     # tests
cp -n .env.example .env                 # sans écraser un .env existant ; remplir DB_* et AWS_*
```

Au premier lancement, `torch.hub` télécharge MegaLoc : il faut Internet.

## Premier test réel depuis le téléphone

Venv actif, depuis `microservices/vpr-service`, avec le Mac et le téléphone sur le même Wi-Fi.

**1. Vérifier la chaîne.** Cette étape ne fait que lire : rien n'est écrit dans la base, l'index ou S3.

```bash
python check_pipeline.py
```

Le script contrôle, dans l'ordre :
- PostgreSQL ;
- l'index FAISS existant avec MegaLoc ;
- les IDs FAISS dans `reference_images` ;
- une image de référence lue par URL S3 signée ;
- le retour de cette image dans la chaîne du service, où elle doit retrouver son propre vecteur.

Il affiche ensuite l'adresse à mettre dans l'app. Comme il charge lui aussi l'index en mémoire, lance-le avant le service, pas en même temps.

**2. Lancer le service.**

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

- `--host 0.0.0.0` est indispensable pour que le téléphone joigne le Mac.
- Pas de `--reload` : chaque redémarrage recharge MegaLoc et l'index FAISS.
- Si macOS demande d'autoriser Python à accepter les connexions entrantes, accepte.
- Test rapide depuis le Mac, sans l'app : `curl -F "image=@/chemin/vers/une/photo.jpg" http://localhost:8000/recognitions`.

**3. Tester le réseau depuis le téléphone.** Ouvre `http://<IP du Mac>:8000/health` dans son navigateur : la réponse doit contenir `"ready": true`. Pour l'IP du Mac, en Wi-Fi : `ipconfig getifaddr en0`.

**4. Brancher l'app.** Dans `mobile/.env.local` :

```
EXPO_PUBLIC_VPR_API_URL=http://<IP du Mac>:8000/recognitions
EXPO_PUBLIC_VPR_MOCK=false
```

Puis lance `npx expo start --clear` en mode LAN, celui par défaut (pas de `--tunnel`).

**5. Scanner une vraie photo** et suivre deux terminaux : celui du service (logs ci-dessous) et celui d'Expo (lignes `[VPR]`).

## Lire les logs

Au démarrage, le service affiche les seuils appliqués, l'index chargé, la concordance des IDs et le bucket S3 :

```
INFO vpr : Seuils provisoires, à calibrer (VPR_* dans .env) : NO_MATCH < 0.35 | MEDIUM >= 0.45 | HIGH >= 0.60 avec 2 réf. | ...
INFO vpr : Index FAISS existant : .../data/megaloc.index (<taille> Go, modifié le <date>) | <N> références, dimension 8448 | MegaLoc sur mps | prêt en <s> s
INFO vpr : IDs FAISS présents dans reference_images : <N> / <N> (avec image S3 : <N>)
INFO vpr : S3 : bucket <bucket>, région <région>, URLs signées valables 3600 s
```

Puis, pour chaque photo, des lignes marquées du même identifiant (valeurs d'exemple) :

```
INFO vpr : [3584eb] photo reçue de 192.168.1.42
INFO vpr : [3584eb] photo de 412 Ko, 1024 x 768 px envoyés à MegaLoc
INFO vpr : [3584eb] 5 meilleurs résultats FAISS :
INFO vpr : [3584eb]   1. réf 48213 | score 0.7123 | 31.624010, -7.993120 | mapillary | 0 m du meilleur
INFO vpr : [3584eb]   2. réf 48214 | score 0.6950 | 31.624180, -7.993050 | mapillary | 20 m du meilleur
...
INFO vpr : [3584eb] décision : MATCH_FOUND, confiance HIGH, position 31.624095, -7.993085 | meilleur score 0.7123, 2 réf. à moins de 100 m | seuils ...
INFO vpr : [3584eb] image de référence : reference-images/48213.jpg (URL S3 signée, 3600 s)
INFO vpr : [3584eb] temps : prétraitement 14 ms | MegaLoc 180 ms | FAISS 95 ms | PostgreSQL 6 ms | total 310 ms
INFO:     192.168.1.42:53422 - "POST /recognitions HTTP/1.1" 200 OK
```

| Étape | Ce qui est mesuré |
| --- | --- |
| prétraitement | lecture de l'envoi, décodage, orientation EXIF, réduction à 1024 px |
| MegaLoc | redimensionnement en 322 × 322 et calcul du vecteur (`megaloc.generate_embedding`) |
| FAISS | recherche des `VPR_TOP_K` références les plus proches dans l'index |
| PostgreSQL | positions et sources de ces références |
| total | de la réception de la photo à la réponse, sans le transfert réseau |

L'adresse `192.168.x.x` confirme que la requête vient du téléphone.

Certaines lignes signalent un problème :
- `ABSENTE de reference_images` : l'index et la base sont désynchronisés.
- `aucune image de référence` : l'image n'a pas pu être lue dans S3.
- `service non prêt` : la raison est donnée par `/health`.

## Contrat de `POST /recognitions`

Requête : `multipart/form-data` avec le champ `image`.

| Cas | HTTP | Corps |
| --- | --- | --- |
| Lieu identifié | 200 | `{"status": "MATCH_FOUND", "location": {"latitude", "longitude"}, "confidence", "referenceImage": {"url", "source", "license", "pageUrl"}}` |
| Lieu incertain | 200 | `{"status": "PARTIAL_MATCH", "area": {"center": {...}, "radiusMeters"}}` (`area` absent si la zone est trop grande) |
| Aucune correspondance | 200 | `{"status": "NO_MATCH"}` |
| Fichier illisible | 200 | `{"status": "INVALID_IMAGE"}` |
| Photo trop lourde | 413 | `{"code": "IMAGE_TOO_LARGE"}` |
| Champ `image` manquant | 422 | erreur de validation FastAPI |
| Index, MegaLoc ou PostgreSQL indisponible, ou index et base désynchronisés | 503 | `{"code": "SERVICE_UNAVAILABLE", "detail": "..."}` |

Ce contrat est celui que l'app attend (`mobile/src/modules/vpr/README.md`).

## Seuils de décision (provisoires)

Les seuils de `config.Rules` sont des valeurs de départ : ils ne sont pas encore validés sur de vraies photos. Chacun se règle dans `.env`, sans toucher au code, puis on redémarre le service. Les variables sont :
- `VPR_NO_MATCH_SCORE`, `VPR_MEDIUM_SCORE`, `VPR_HIGH_SCORE` ;
- `VPR_MIN_SUPPORT_HIGH`, `VPR_SCORE_MARGIN` ;
- `VPR_PLACE_RADIUS_M`, `VPR_MAX_AREA_RADIUS_M`.

Les scores affichés dans les logs servent à les ajuster.

`benchmark_megaloc.py` est un outil facultatif. Il évalue un lot de photos dont la position est connue (`benchmark/ground_truth.csv`) et propose un `VPR_NO_MATCH_SCORE`. Le service n'en dépend pas.

Avec `VPR_DEBUG=true`, chaque réponse liste aussi les candidats (identifiant, score, distance). À n'utiliser que pendant le calibrage.

## Tests

```bash
python -m pytest
```

Les tests unitaires n'utilisent ni MegaLoc, ni PostgreSQL, ni S3 : ces dépendances sont remplacées par des doublures.
La vérification sur les vraies données est `python check_pipeline.py`.

## Pas encore géré

- Fusion d'une deuxième photo : aucun `refinementToken` n'est renvoyé, donc l'app analyse la nouvelle photo seule.
- Nom et catégorie du lieu : il faudra un catalogue de lieux. L'app affiche pour l'instant « Lieu identifié » et les coordonnées.
- Authentification et quota invité : ils passeront par Laravel devant ce service.
- Index FAISS « flat » : environ 5 Go en mémoire pour 150 000 images. Une version compressée sera utile en production.
