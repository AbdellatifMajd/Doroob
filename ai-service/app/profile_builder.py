"""Construction du profil voyageur, sans IA.

Pour l'instant le profil ne contient que les restrictions (ce que le voyageur veut éviter) :
le questionnaire ne pose que des questions « à éviter », et on ne devine jamais ce qu'il aime.
Le budget n'est pas dans le profil : il dépend de chaque voyage (voir les détails du voyage).

1. Options prédéfinies → restrictions construites depuis les définitions officielles.
2. Réponses personnalisées → restrictions reprenant le texte tel qu'écrit par l'utilisateur,
   dans la catégorie de la question où il a été saisi.
3. Un texte identique (casse, accents, ponctuation ignorés) à une restriction déjà retenue
   n'est pas ajouté une seconde fois ; il est noté dans `merged_duplicates`.
4. `tags` : les tags des options cochées, chacun une seule fois, dans l'ordre d'apparition.
"""

from datetime import datetime, timezone

from app.questionnaire import QuestionnaireRepository
from app.restrictions import SOURCE_CUSTOM, make_restriction, normalize_predefined, normalize_title


def build_travel_profile(answers: dict[int, dict], questionnaire: QuestionnaireRepository) -> dict:
    """`answers` : réponses validées, {question_id: {"selected": [...], "custom": [...]}}."""
    restrictions = normalize_predefined(questionnaire, answers)
    merged_duplicates = []

    # Titre normalisé → id de la restriction déjà retenue.
    title_index = {}
    for restriction in restrictions:
        title_index.setdefault(normalize_title(restriction["title"]), restriction["id"])

    custom_counters: dict[int, int] = {}

    for question_id in questionnaire.question_ids():
        for text in answers.get(question_id, {}).get("custom", []):
            normalized = normalize_title(text)

            if normalized and normalized in title_index:
                merged_duplicates.append({
                    "origin_question_id": question_id,
                    "original_text": text,
                    "matched_restriction_id": title_index[normalized],
                })
                continue

            custom_counters[question_id] = custom_counters.get(question_id, 0) + 1
            restriction = make_restriction(
                id=f"custom_{question_id}_{custom_counters[question_id]}",
                category=question_id,
                category_label=questionnaire.question(question_id)["category"],
                title=text,
                description=None,
                tags=[],
                source=SOURCE_CUSTOM,
                origin_question_id=question_id,
                original_text=text,
            )
            restrictions.append(restriction)
            if normalized:
                title_index[normalized] = restriction["id"]

    tags = list(dict.fromkeys(tag for restriction in restrictions for tag in restriction["tags"]))

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "raw_answers": answers,
        "restrictions": restrictions,
        "tags": tags,
        "merged_duplicates": merged_duplicates,
    }
