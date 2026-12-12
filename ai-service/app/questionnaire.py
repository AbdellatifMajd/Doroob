"""Accès en lecture aux définitions officielles du questionnaire Travel Preferences."""

import json
from pathlib import Path


class QuestionnaireError(RuntimeError):
    pass


class QuestionnaireRepository:
    """Charge le JSON partagé et indexe questions et options par id."""

    def __init__(self, path: Path):
        try:
            document = json.loads(Path(path).read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise QuestionnaireError(f"Questionnaire introuvable : {path}") from error

        if not isinstance(document, dict) or not isinstance(document.get("questions"), list):
            raise QuestionnaireError(f"Questionnaire invalide : {path}")

        # Les dict Python conservent l'ordre d'insertion : ordre du questionnaire.
        self._questions: dict[int, dict] = {}
        self._options: dict[int, tuple[int, dict]] = {}

        for question in document["questions"]:
            question_id = question["id"]
            if question_id in self._questions:
                raise QuestionnaireError(f"Id de question dupliqué : {question_id}")
            self._questions[question_id] = question

            for option in question["options"]:
                if option["id"] in self._options:
                    raise QuestionnaireError(f"Id d'option dupliqué : {option['id']}")
                self._options[option["id"]] = (question_id, option)

    def questions(self) -> list[dict]:
        return list(self._questions.values())

    def question_ids(self) -> list[int]:
        return list(self._questions)

    def question(self, question_id: int) -> dict | None:
        return self._questions.get(question_id)

    def has_question(self, question_id: int) -> bool:
        return question_id in self._questions

    def option(self, question_id: int, option_id: int) -> dict | None:
        """Option d'une question donnée, ou None si elle n'appartient pas à cette question."""
        entry = self._options.get(option_id)
        return entry[1] if entry and entry[0] == question_id else None

    def find_option(self, option_id: int) -> tuple[int, dict] | None:
        """(question_id, option) pour un id d'option (unique dans tout le questionnaire)."""
        return self._options.get(option_id)

    def option_ids(self) -> list[int]:
        return list(self._options)
