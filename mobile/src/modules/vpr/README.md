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
[VPR] POST http://192.168.1.23:8000/recognitions → HTTP 200 MATCH_FOUND en 1450 ms (envoi de la photo compris)
[VPR] image de référence S3 affichée
```

Une ligne `[VPR] MOCK actif` signale que le service n'est pas appelé ; une ligne `injoignable` indique que le téléphone n'atteint pas le service.

## Contrat API attendu

> Le contrat réel du microservice n'est pas dans ce dépôt. Celui-ci est le **contrat cible** implémenté par `api/contract.ts`. Si le backend diffère, seul ce fichier doit changer.

### Requête

`POST {EXPO_PUBLIC_VPR_API_URL}` en `multipart/form-data`, traitement synchrone.

| Champ / en-tête | Contenu |
| --- | --- |
| `image` | JPEG, côté le plus long ≤ 1600 px (≤ 1024 px après « Réduire et réessayer »), orientation EXIF appliquée |
| `refinement_token` | Optionnel : deuxième photo après un `PARTIAL_MATCH` (voir plus bas) |
| `Accept-Language` | `en`, `fr`, `es` ou `it` : pour localiser `place.name` et `place.category` |
| `Authorization` | `Bearer <token>` si l'utilisateur est connecté (voir dépendances) |

### Réponses 200 (états métier explicites)

```json
{
  "status": "MATCH_FOUND",
  "place": { "id": "place-id", "name": "Mosquée Koutoubia", "category": "Monument" },
  "location": { "latitude": 31.625, "longitude": -7.989, "label": "Médina, Marrakech" },
  "confidence": "HIGH",
  "referenceImage": {
    "url": "https://…",
    "source": "mapillary",
    "author": "nom de l'auteur",
    "license": "CC BY-SA 4.0",
    "pageUrl": "https://www.mapillary.com/app/?pKey=…"
  }
}
```

```json
{
  "status": "PARTIAL_MATCH",
  "area": { "center": { "latitude": 31.62, "longitude": -7.98 }, "radiusMeters": 250 },
  "refinementToken": "opaque-token"
}
```

```json
{ "status": "NO_MATCH" }
{ "status": "INVALID_IMAGE" }
```

Règles appliquées côté app :
- `confidence` vaut `HIGH`, `MEDIUM` ou `LOW` et est **décidée par le backend**. Un score brut (MegaLoc / FAISS) est refusé et traité comme une réponse invalide.
- `place`, `category`, `label`, `referenceImage` et `area` sont facultatifs : sans eux, l'app n'invente rien (coordonnées affichées, comparaison sans image, pas de zone).
- `referenceImage` ne doit contenir que des images **autorisées à l'affichage**. Les crédits (`author`, `license`, `pageUrl`) sont affichés sous l'image.
- Les alias snake_case (`reference_image`, `refinement_token`, `radius_meters`, `page_url`, `lat`/`lng`) sont acceptés.

### Erreurs

| HTTP / code | Expérience affichée |
| --- | --- |
| `429` ou `403` + `{ "code": "GUEST_QUOTA_EXCEEDED" }` | Quota invité : connexion / inscription, photo conservée |
| `429` sans ce code | « Trop de tentatives » + Réessayer |
| `413` | « Photo trop lourde » + Réduire et réessayer / Changer |
| `415`, `422` ou `{ "code": "INVALID_IMAGE" }` | « Photo non analysable » + Changer de photo |
| `5xx` | « Service indisponible » + Réessayer |
| Réseau coupé / délai de 30 s dépassé | Messages dédiés + Réessayer |

## Dépendances backend non satisfaites

1. **Endpoint VPR** : disponible en local dans `microservices/vpr-service` (`POST /recognitions`), qui fournit aussi les niveaux de confiance, la zone probable et les crédits d'image (points 4 et 6, seuils encore à calibrer). En production, il faudra passer par Laravel (auth, quota), qui relaiera vers FastAPI.
2. **Quota invité et rate limiting** côté backend, avec le code `GUEST_QUOTA_EXCEEDED`. L'app n'affiche aucun compteur et ne fixe aucune limite.
3. **Vraie authentification** : `authSlice` ne stocke pas de token. Dès que `state.auth.token` existe, il est envoyé en `Bearer`.
4. **Niveaux de confiance** `HIGH` / `MEDIUM` / `LOW` calculés côté backend (seuils propres au modèle).
5. **Fusion de la deuxième photo** : renvoyer `refinementToken` dans `PARTIAL_MATCH` et l'accepter en `refinement_token`. Sans ce jeton, la deuxième photo est analysée seule, et l'app le dit au touriste.
6. **Zone probable** (`area`) et **crédits d'image** fournis par le backend.
7. **Module « découverte »** (fiche lieu) : à brancher dans `services/discovery.ts`. Le bouton « Découvrir ce lieu » reste masqué tant qu'il n'existe pas.
8. **Itinéraire** : l'app ouvre l'application de cartes du téléphone (vrai calcul à pied). Pour afficher distance et durée dans Doroob, il faudra un service de routage (OSRM, Google Directions…).

## Confidentialité

- Les photos restent en mémoire et ne sont jamais stockées en Base64 ni dans Redux.
- Les fichiers temporaires (photo choisie, version réduite) sont supprimés dès qu'ils ne sont plus affichés. Sur le web, ce sont des URL `blob:`, qui sont libérées.
- L'historique (`AsyncStorage`) garde au plus 50 entrées : identifiant, nom, catégorie, coordonnées, niveau de confiance, date. Jamais de photo.
