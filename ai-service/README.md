# Doroob — service des voyages et profils voyageur (FastAPI)

1. `POST /trips` : la page « Détails du séjour » (dates, voyageurs, budget) crée un voyage.
2. `POST /travel-profile` : les réponses du questionnaire **Travel Preferences** deviennent un
   profil (les restrictions : ce que le voyageur veut éviter), sans IA, ajouté au même voyage.

Enregistrement **provisoire** (pour analyse) : un fichier par voyage dans `data/trips/<trip_id>.json`
(ignoré par Git ; dossier modifiable avec `TRIPS_DIR`). Le budget est dans le voyage, pas dans le
profil, car il change d'un voyage à l'autre.

- Options prédéfinies → restrictions construites depuis
  `../shared/questionnaire/travel_preferences.json` (titres, descriptions et tags officiels).
  Questions et options sont identifiées par des nombres (1, 2, 3…).
- Réponses personnalisées → restrictions reprenant le texte **tel qu'écrit**, dans la
  catégorie de la question où il a été saisi.
- Un texte identique à une restriction déjà retenue (casse, accents, ponctuation et article
  initial ignorés) n'est pas ajouté deux fois : il est noté dans `merged_duplicates`.
- `tags` : les tags des options cochées, chacun une seule fois.
- Aucune restriction cochée n'est supprimée, et on ne devine jamais ce que le voyageur aime.

## Lancer

```bash
cd ai-service
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8001
```

`--host 0.0.0.0` permet à un téléphone du même réseau Wi-Fi d'appeler le service.
L'application mobile utilise, dans l'ordre : `EXPO_PUBLIC_AI_SERVICE_URL` (par ex. dans
`mobile/.env.local`), sinon l'adresse IP du PC qui fait tourner Expo sur le port 8001,
sinon `localhost` (`10.0.2.2` depuis l'émulateur Android).

## Tests

```bash
cd ai-service
python -m pytest
```

## API

`POST /trips` → 201, renvoie le contenu du fichier (dont `trip_id`)

```json
{
  "departure_date": "2026-05-15",
  "return_date": "2026-05-22",
  "travelers": {"adults": 2, "children": 0},
  "budget": {"amount": 1500, "currency": "EUR"}
}
```

`POST /travel-profile` (`trip_id` facultatif ; inconnu → 404)

```json
{
  "trip_id": "18bc1473-48d0-4f86-add4-24d7015cd02f",
  "answers": {
    "3": {
      "selected": [11],
      "custom": ["Villas de luxe"]
    }
  }
}
```

Réponse : `raw_answers`, `restrictions` (`source` : `predefined` | `custom`), `tags`,
`merged_duplicates`. Ids de question ou d'option inconnus → HTTP 422.
