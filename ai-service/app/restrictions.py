"""Structure commune des restrictions et normalisation des options prédéfinies (sans IA)."""

import re
import unicodedata

from app.questionnaire import QuestionnaireRepository

SOURCE_PREDEFINED = "predefined"
SOURCE_CUSTOM = "custom"

_LEADING_ARTICLES = {"le", "la", "les", "l", "un", "une", "des", "du", "de", "d"}


def make_restriction(
    *,
    id: int | str,
    category: int,
    category_label: str,
    title: str,
    description: str | None,
    tags: list[str],
    source: str,
    origin_question_id: int,
    matched_option_id: int | None = None,
    original_text: str | None = None,
) -> dict:
    """Même structure pour toutes les restrictions, quelle que soit leur source."""
    return {
        "id": id,
        "category": category,
        "category_label": category_label,
        "title": title,
        "description": description,
        "tags": tags,
        "source": source,
        # Réservé : correspondance d'un texte libre avec une option prédéfinie (toujours None pour l'instant).
        "matched_option_id": matched_option_id,
        # Question dans laquelle la réponse a été donnée.
        "origin_question_id": origin_question_id,
        # Texte libre d'origine (None pour une option prédéfinie).
        "original_text": original_text,
    }


def _words(text: str) -> list[str]:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return [word for word in re.split(r"[^a-z0-9]+", ascii_text.lower()) if word]


def normalize_title(title: str) -> str:
    """Normalisation pour la détection de doublons : casse, accents, ponctuation, article initial."""
    words = _words(title)
    while words and words[0] in _LEADING_ARTICLES:
        words.pop(0)
    return " ".join(words)


def normalize_predefined(questionnaire: QuestionnaireRepository, answers: dict[int, dict]) -> list[dict]:
    """IDs sélectionnés → restrictions structurées depuis les définitions officielles.

    Ordre : ordre du questionnaire, puis ordre de sélection de l'utilisateur.
    """
    restrictions = []
    for question_id in questionnaire.question_ids():
        for option_id in answers.get(question_id, {}).get("selected", []):
            option = questionnaire.option(question_id, option_id)
            if option is None:  # Impossible après validation ; garde-fou.
                continue
            restrictions.append(make_restriction(
                id=option["id"],
                category=question_id,
                category_label=questionnaire.question(question_id)["category"],
                title=option["title"],
                description=option["description"],
                tags=list(option["tags"]),
                source=SOURCE_PREDEFINED,
                origin_question_id=question_id,
            ))
    return restrictions
