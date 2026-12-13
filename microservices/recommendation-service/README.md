# Doroob — service de recommandation (FastAPI)

Recommande des lieux de Marrakech (à visiter, où manger, où dormir) en **évitant ce que le
voyageur a refusé** dans le questionnaire *Travel Preferences*.

- **Lieux** : OpenStreetMap (Marrakech, désert d'Agafay, Ourika, Imlil), importés **une fois**
  dans `data/places.json` ; aucune requête OpenStreetMap pendant une recommandation.
- **Refus** : les `tags` du profil renvoyé par `POST /travel-profile` (ai-service).
- **Photos** : Wikimedia (Commons / Wikidata), avec auteur et licence.

## Lancer

```bash
cd microservices/recommendation-service
pip install -r requirements.txt
python -m app.osm_import                      # une fois (~1 min) : crée data/places.json
python -m uvicorn app.main:app --host 0.0.0.0 --port 8002
```

Ports : 8001 = ai-service, 8002 = ce service.

### Enrichissement (recommandé, une fois après l'import)

```powershell
$env:WIKIMEDIA_CONTACT = "https://github.com/<votre-depot>"
python -m app.enrich              # quelques minutes ; reprend là où il s'est arrêté
python -m app.enrich --refresh    # recommence tout
```

Sans scraping : uniquement les API officielles de Wikimedia. Le script crée `data/enrichment.json` :

- **liens Wikidata** pour les lieux à visiter qu'OpenStreetMap ne relie pas (via le lien Wikipedia
  d'OSM, sinon recherche du nom gardée seulement si l'élément est à moins de 300 m) ;
- **guide Wikivoyage** (anglais, français) : description, prix, horaires, accès, associés au lieu par
  lien Wikidata, sinon par nom + distance (< 200 m) + type (voir / manger / dormir).

Il affiche un bilan par type de lieu ; les fiches Wikivoyage non associées sont listées dans
`unmatched_listings`. Un lieu relié à Wikidata gagne +3 de popularité, un lieu cité par le guide +1.
Relancer le service ensuite (il lit le fichier au démarrage).

### Photos

Wikimedia refuse les requêtes sans contact dans le User-Agent ([règle](https://meta.wikimedia.org/wiki/User-Agent_policy)).
Définir une URL ou un e-mail de l'équipe avant de lancer le service :

```powershell
$env:WIKIMEDIA_CONTACT = "https://github.com/<votre-depot>"
```

Sans cette variable, le service fonctionne mais renvoie `photo: null` (et l'explique dans `photos_note`).

## Comment ça marche

### 1. Table de correspondance (`app/rules.py`)

Les tags du questionnaire ne sont pas des tags OpenStreetMap : chaque tag est relié à une règle.

| Effet | Quand | Exemples |
|---|---|---|
| **exclude** : lieu retiré | le lieu **est** ce qui est refusé | bar → `alcohol`, musée → `museums`, auberge → `shared-rooms`, riad → `riads` |
| **penalty** : lieu descendu | le lieu a **probablement** ce défaut | site très connu en ville → `crowds` (−6), à plus de 30 km → `long-journeys` (−3) |
| **itinéraire** : rien n'est retiré | contrainte sur le **voyage**, pas sur un lieu | `early-wake-up`, `busy-schedule`, `groups`, `public-transport` |

Tag partagé par plusieurs options : `desert` vient aussi de « Bivouac and camping ». Le désert
n'est **exclu** qu'avec `heat` (option « Desert and intense heat ») ; sinon il est seulement pénalisé.

Alcool : seul un tag OpenStreetMap explicite compte. La plupart des restaurants n'indiquent rien,
ce qui ne veut pas dire « sans alcool ».

`GET /rules` renvoie la table complète.

### 2. Score

```
score = popularité − pénalités
```

Popularité (0 à ~10), à partir de signaux gratuits : lien Wikidata (+3), article Wikipédia (+2),
nombre de langues du nom, patrimoine, site web… Les lieux exclus n'apparaissent pas.

### 3. Photos (cascade, `app/photos.py`)

1. photo indiquée dans OpenStreetMap (`wikimedia_commons`, `image`) ;
2. image principale Wikidata (P18) ;
3. photo géolocalisée sur Commons à moins de 100 m (`source: "commons_nearby"` : proche,
   pas forcément le lieu lui-même) ;
4. sinon `photo: null` → l'application affiche une image de la catégorie.

**À afficher sous chaque photo** : `author` et `license` (licences CC BY-SA). Résultats mis en
cache dans `data/photos.json`.

### Zones (`app/geo.py`)

`medina` (contour approximatif des remparts), `city`, `desert` (Agafay), `mountains` (sud de
31,42° N), `countryside`. Volontairement simples : assez pour écarter « le désert » ou « la montagne ».

## API

`POST /recommendations`

```json
{
  "avoid_tags": ["crowds", "alcohol", "museums"],
  "kinds": ["visit", "eat", "stay"],
  "limit_per_kind": 10,
  "with_photos": true
}
```

Réponse :

- `results.visit|eat|stay` : lieux classés (`name`, `category`, `zone`, `distance_km`, `score`,
  `penalties` avec la raison, `photo`, `osm_url`) ;
- `applied_rules` : règles déclenchées et nombre de lieux touchés ;
- `itinerary_constraints` : contraintes pour le futur planning ;
- `unknown_tags` : tags sans règle (à ajouter dans `rules.py`) ;
- `attribution` : à afficher dans l'application (OpenStreetMap, Wikimedia).

`GET /places/{type}/{id}?lang=fr` (ex. `/places/way/41922120`) : fiche détaillée d'un lieu.

- `info` : infos pratiques OpenStreetMap (horaires, téléphone, site web, cuisine, étoiles, entrée payante…) ;
- `wikipedia` : résumé de l'article dans la langue demandée (sinon anglais, puis français), avec lien ;
- `facts` : description Wikidata, date de construction, statut patrimonial ;
- `gallery` : photo principale puis photos de la catégorie Commons du lieu, sinon photos prises à
  moins de 100 m (`source: "commons_nearby"`).

`wikipedia`, `facts` et la galerie demandent `WIKIMEDIA_CONTACT`. `wikipedia` et `facts` n'existent
que pour les lieux liés à Wikidata (une trentaine, surtout les grands monuments) ; les autres n'ont
que la galerie « nearby ». Cache : `data/details.json`.

`GET /route?from_lat=..&from_lon=..&to_lat=..&to_lon=..` : itinéraire à pied (distance, durée,
tracé `[[lat, lon], ...]`, étapes), dessiné dans l'application. Calculé par un serveur **OSRM**
(moteur de routage sur les données OpenStreetMap) ; par défaut le serveur public de la FOSSGIS
(`routing.openstreetmap.de`, profil piéton, usage raisonnable). Pour la production, héberger son
propre OSRM (extrait Maroc de Geofabrik) et définir `ROUTING_URL`. Refusé au-delà de 60 km.

`GET /health` : nombre de lieux et date de l'import.

## Limites connues

- Les **réponses personnalisées** (texte libre) du questionnaire ne sont pas encore utilisées.
- Les **restaurants** ont peu de signaux de popularité : leur classement est peu discriminant.
- Pas encore de photos venant des **images de référence du service VPR** (base PostgreSQL).
- Données OpenStreetMap © contributeurs OpenStreetMap, licence ODbL : mention obligatoire.
