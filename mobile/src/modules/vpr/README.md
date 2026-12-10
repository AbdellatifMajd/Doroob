# Module VPR (Visual Place Recognition) — frontend mobile

Le touriste photographie un lieu et Doroob retrouve où il se trouve. Le scanner tient sur un **écran unique** : prévisualisation, analyse, résultat, erreurs. L'historique, la carte et l'agrandissement des photos s'ouvrent par-dessus.

## Points d'entrée

| Entrée | Fichier | Comportement |
| --- | --- | --- |
| Onglet « Scanner » (Bottom Navigation) | `src/app/(tabs)/scanner.jsx` → `pages/ScannerPage.jsx` | Ouvre `VprScannerScreen` |
| Landing page | `components/landing/PhotoScannerSection.jsx` | Même bottom sheet, puis le scanner s'ouvre sur la prévisualisation via `handOffPhoto` |

Aucune analyse ne démarre sans le bouton « Identifier le lieu ».

## Organisation

```
modules/vpr/
  api/          contract.ts (seul fichier qui connaît le JSON), recognizePlace.ts (HTTP), mock
  model/        scannerMachine.ts : machine d'états pure (IDLE … QUOTA_EXCEEDED)
  services/     picker, optimisation, nettoyage, historique, itinéraire, découverte, formats
  hooks/        useVprScanner (logique), usePhotoSource (sheet), useScanHistory, useUserLocation…
  components/   VprScannerScreen + une vue par état (views/), carte (map/), historique (history/)
  config.ts     variables d'environnement
```

Traductions : `src/i18next/vpr/{en,fr,esp,it}.json` (namespace `vpr`).

## Configuration

Copier `mobile/.env.example` vers `mobile/.env.local` :

| Variable | Rôle |
| --- | --- |
| `EXPO_PUBLIC_VPR_API_URL` | URL complète de l'endpoint de reconnaissance. HTTPS obligatoire hors mode développement. |
| `EXPO_PUBLIC_VPR_MOCK` | `true` pour utiliser le mock (ignoré en production). |
| `EXPO_PUBLIC_VPR_MOCK_SCENARIO` | `match`, `partial`, `none`, `invalid`, `quota`, `network`, `timeout`, `unavailable`, `too-large` |

Le mock (`api/mockRecognizePlace.ts`) est clairement identifié : le nom du lieu affiche « (mock) ». Pour le retirer, il suffit de supprimer ce fichier et le bloc `if (vprConfig.useMock)` dans `recognizePlace.ts`.

Les variables `EXPO_PUBLIC_*` sont copiées dans le bundle : après une modification, relancer `npx expo start --clear`.

### Traces de développement

En mode développement uniquement (`devLog.ts`), le terminal de `npx expo start` affiche des lignes `[VPR]` pour suivre un test réel :

```
[VPR] photo préparée : 1600 x 1200 px JPEG en 140 ms
[VPR] POST http://192.168.1.23:8000/recognitions → HTTP 200 MATCH_FOUND en 1450 ms (envoi de la photo compris) | position : exif, ±8 m | révision du service : 1a2b3c4
[VPR] image de référence S3 affichée
```

Une ligne `[VPR] MOCK actif` signale que le service n'est pas appelé ; une ligne `injoignable` indique que le téléphone n'atteint pas le service.

## Contrat API

> Implémenté par `microservices/vpr-service` (`POST /recognitions`) et lu par `api/contract.ts` : si le contrat change, seul ce fichier change côté app. Référence complète : `microservices/vpr-service/README.md`.

### Requête

`POST {EXPO_PUBLIC_VPR_API_URL}` en `multipart/form-data`, traitement synchrone.

| Champ / en-tête | Contenu |
| --- | --- |
| `image` | JPEG `photo.jpg`, côté le plus long ≤ 1600 px (≤ 1024 px après « Réduire et réessayer »), orientation EXIF appliquée. Natif : `File` d'expo-file-system envoyé par `expo/fetch` ; web : `Blob` du sélecteur |
| `refinement_token` | Deuxième photo après un `PARTIAL_MATCH` : le jeton reçu avec ce résultat |
| `latitude`, `longitude`, `location_accuracy_m`, `location_source` | Facultatifs (`services/photoLocation.ts`) : position enregistrée dans une photo de la galerie (`exif`), ou position du téléphone juste après une photo prise avec l'appareil (`device`), seulement si la localisation est déjà autorisée. Jamais la position actuelle pour une photo de la galerie ; jamais de demande d'autorisation pendant le scan |
| `Accept-Language` | `en`, `fr`, `es` ou `it` : langue de `place.name` |
| `Authorization` | `Bearer <token>` si l'utilisateur est connecté (voir dépendances) |

### Réponses 200 (états métier explicites)

Lieu identifié : `location` est la position **vérifiée du lieu** (catalogue), seule destination proposée avec un itinéraire.

```json
{
  "status": "MATCH_FOUND",
  "confidence": "MEDIUM",
  "visualConfidence": "HIGH",
  "placeConfidence": "MEDIUM",
  "locationConfidence": "LOW",
  "location": { "latitude": 31.6237, "longitude": -7.9934 },
  "place": {
    "id": "osm:way/42", "name": "Mosquée Koutoubia", "category": "mosque",
    "location": { "latitude": 31.6237, "longitude": -7.9934 },
    "source": "openstreetmap", "attribution": "© OpenStreetMap contributors (ODbL)"
  },
  "referenceImage": { "url": "https://…", "source": "flickr", "license": "CC BY 2.0", "pageUrl": "https://…" }
}
```

Lieu non identifié mais position de prise de vue confirmée (une ruelle, par exemple) : la carte montre une **zone** (cercle), sans itinéraire.

```json
{
  "status": "MATCH_FOUND",
  "confidence": "HIGH",
  "location": { "latitude": 31.6238, "longitude": -7.9934 },
  "estimatedCameraLocation": { "center": { "latitude": 31.6238, "longitude": -7.9934 }, "radiusMeters": 100 },
  "referenceImage": { "url": "https://…", "source": "mapillary", "license": "CC BY-SA 4.0", "pageUrl": "https://…" }
}
```

Résultat incertain : l'app propose une deuxième photo, envoyée avec `refinement_token`.

```json
{
  "status": "PARTIAL_MATCH",
  "visualConfidence": "HIGH",
  "locationConfidence": "LOW",
  "probableArea": { "center": { "latitude": 31.62, "longitude": -7.98 }, "radiusMeters": 270 },
  "area": { "center": { "latitude": 31.62, "longitude": -7.98 }, "radiusMeters": 270 },
  "refinementToken": "kvNiQ547zdUlx2U891KrcA"
}
```

```json
{ "status": "NO_MATCH" }
{ "status": "INVALID_IMAGE" }
```

Règles appliquées côté app :
- **Résultat minimal** : photo du touriste, image comparative, nom et catégorie du lieu s'il est identifié, **une seule** confiance (`confidence`, décidée par le backend), « Voir sur la carte », « Nouveau scan », et la deuxième photo après un `PARTIAL_MATCH`. Ni score, ni source, ni auteur, ni identifiant à l'écran ; `visualConfidence`, `placeConfidence` et `locationConfidence` servent au diagnostic et ne sont pas lues par l'app.
- **Crédits obligatoires, en place discrète** : licence de l'image de référence et lien vers sa page d'origine dans la vue agrandie de l'image (`ImageViewer`) ; `place.attribution` (OpenStreetMap, ODbL) en bas de la carte.
- « See on map » (`services/mapTarget.ts`) : lieu identifié → marqueur sur `place.location` et itinéraire à pied, plus, sur mobile, un cercle « prise de vue (estimation) » si `estimatedCameraLocation` existe ; sinon `estimatedCameraLocation` → zone sans itinéraire ; sans l'un ni l'autre → pas de carte. Le point bleu reste la position réelle du touriste.
- `place`, `referenceImage`, `estimatedCameraLocation`, `probableArea` et `refinementToken` sont facultatifs : sans eux, l'app n'invente rien.
- `area` est l'ancien nom de `probableArea`, encore envoyé pour les versions précédentes de l'app. Les alias snake_case sont acceptés.
- En développement, chaque réponse affiche dans le terminal Expo la révision du service qui a répondu (en-tête `X-VPR-Revision`) : elle doit être celle de `GET /health` sur l'ordinateur.

### Erreurs

| HTTP / code | Expérience affichée |
| --- | --- |
| `429` ou `403` + `{ "code": "GUEST_QUOTA_EXCEEDED" }` | Quota invité : connexion / inscription, photo conservée |
| `429` sans ce code | « Trop de tentatives » + Réessayer |
| `413` | « Photo trop lourde » + Réduire et réessayer / Changer |
| `415`, `422` ou `{ "code": "INVALID_IMAGE" }` | « Photo non analysable » + Changer de photo |
| `503` (`SERVICE_UNAVAILABLE` ou `SERVICE_BUSY`) et autres `5xx` | « Service indisponible » + Réessayer |
| Réseau coupé / délai de 30 s dépassé | Messages dédiés + Réessayer |

## Dépendances backend non satisfaites

1. **Passage par Laravel** : en local, l'app appelle directement `microservices/vpr-service` (`python main.py`). En production, il faudra passer par Laravel (auth, quota, HTTPS), qui relaiera vers FastAPI.
2. **Quota invité et rate limiting** côté backend, avec le code `GUEST_QUOTA_EXCEEDED`. L'app n'affiche aucun compteur et ne fixe aucune limite.
3. **Vraie authentification** : `authSlice` ne stocke pas de token. Dès que `state.auth.token` existe, il est envoyé en `Bearer`.
4. **Calibrage** : les niveaux `HIGH` / `MEDIUM` / `LOW` viennent de règles encore provisoires côté service (README du service, « Calibrage »).
5. **Module « découverte »** (fiche lieu) : à brancher dans `services/discovery.ts`. Le bouton « Découvrir ce lieu » reste masqué tant qu'il n'existe pas.
6. **Itinéraire** : l'app ouvre l'application de cartes du téléphone (vrai calcul à pied). Pour afficher distance et durée dans Doroob, il faudra un service de routage (OSRM, Google Directions…).

## Confidentialité

- Les photos restent en mémoire et ne sont jamais stockées en Base64 ni dans Redux.
- Les fichiers temporaires (photo choisie, version réduite) sont supprimés dès qu'ils ne sont plus affichés. Sur le web, ce sont des URL `blob:`, qui sont libérées.
- L'historique (`AsyncStorage`) garde au plus 50 entrées : identifiant, nom, catégorie, coordonnées, niveau de confiance, date. Jamais de photo.
- La position de prise de vue n'est envoyée qu'avec la photo, pour cette seule reconnaissance : elle n'est ni stockée par l'app, ni écrite dans les logs du service en production.
