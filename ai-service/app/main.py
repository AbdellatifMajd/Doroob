"""Service FastAPI Doroob.

- POST /trips          : détails du voyage (dates, voyageurs, budget) → fichier du voyage créé.
- POST /travel-profile : réponses du questionnaire → profil (restrictions), ajouté au fichier du voyage.
"""

import logging
import os
from datetime import date
from functools import lru_cache
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.config import get_settings
from app.profile_builder import build_travel_profile
from app.questionnaire import QuestionnaireRepository
from app.trip_store import TripNotFoundError, TripStore

logger = logging.getLogger("uvicorn.error")  # journal affiché par uvicorn

app = FastAPI(title="Doroob travel profile service")

# Nécessaire pour la version web de l'application mobile (Expo web) en développement.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("CORS_ALLOW_ORIGINS", "*").split(",")],
    allow_methods=["POST"],
    allow_headers=["Content-Type", "Accept"],
)


# ----------------------------------------------------------------------
# Format de la requête
# ----------------------------------------------------------------------

class QuestionAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected: list[int] = []         # ids des options prédéfinies cochées
    custom: list[str | None] = []    # réponses personnalisées (texte libre)


class TravelPreferencesRequest(BaseModel):
    """{"trip_id": "...", "answers": {"<question_id>": {"selected": [...], "custom": [...]}}}"""

    model_config = ConfigDict(extra="forbid")

    trip_id: UUID | None = None      # si présent, le profil est enregistré dans le fichier de ce voyage
    answers: dict[int, QuestionAnswer]


class Travelers(BaseModel):
    model_config = ConfigDict(extra="forbid")

    adults: int = Field(ge=1, le=20)
    children: int = Field(ge=0, le=20)


class Budget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: float = Field(gt=0, le=10_000_000)
    currency: Literal["EUR", "MAD", "USD"]


class TripDetailsRequest(BaseModel):
    """Page « Détails du séjour »."""

    model_config = ConfigDict(extra="forbid")

    departure_date: date
    return_date: date
    travelers: Travelers
    budget: Budget

    @model_validator(mode="after")
    def check_dates(self):
        if self.return_date < self.departure_date:
            raise ValueError("La date de retour doit être après la date de départ.")
        return self


# ----------------------------------------------------------------------
# Dépendances
# ----------------------------------------------------------------------

@lru_cache
def get_questionnaire() -> QuestionnaireRepository:
    return QuestionnaireRepository(get_settings().questionnaire_path)


def get_trip_store() -> TripStore:
    return TripStore(get_settings().trips_dir)


# ----------------------------------------------------------------------
# Validation par rapport au questionnaire officiel
# ----------------------------------------------------------------------

def validate_and_normalize(request: TravelPreferencesRequest, questionnaire: QuestionnaireRepository) -> dict:
    """Vérifie questions et options ; écarte les textes vides.

    Lève RequestValidationError (HTTP 422) en cas d'id inconnu.
    """
    settings = get_settings()
    errors = []

    def error(loc: list, message: str, value) -> None:
        errors.append({"type": "value_error", "loc": ["body", *loc], "msg": message, "input": value})

    normalized: dict[int, dict] = {}

    for question_id, answer in request.answers.items():
        loc = ["answers", question_id]

        if not questionnaire.has_question(question_id):
            error(loc, f"Question inconnue : {question_id}.", question_id)
            continue

        seen = set()
        for index, option_id in enumerate(answer.selected):
            if questionnaire.option(question_id, option_id) is None:
                error([*loc, "selected", index], f"Option inconnue pour la question {question_id} : {option_id}.",
                      option_id)
            elif option_id in seen:
                error([*loc, "selected", index], f"Option sélectionnée deux fois : {option_id}.", option_id)
            seen.add(option_id)

        if len(answer.custom) > settings.custom_answers_max_per_question:
            error([*loc, "custom"], f"Au plus {settings.custom_answers_max_per_question} réponses personnalisées.",
                  len(answer.custom))

        custom = []
        for index, text in enumerate(answer.custom):
            text = (text or "").strip()
            if len(text) > settings.custom_answer_max_length:
                error([*loc, "custom", index], f"Au plus {settings.custom_answer_max_length} caractères.", text)
            elif text:
                custom.append(text)

        normalized[question_id] = {"selected": list(answer.selected), "custom": custom}

    if errors:
        raise RequestValidationError(errors)

    return normalized


# ----------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------

TRIP_NOT_FOUND = "Voyage introuvable : recommencez depuis la page « Détails du séjour »."


@app.post("/trips", status_code=201)
def create_trip(request: TripDetailsRequest, store: TripStore = Depends(get_trip_store)) -> dict:
    """Enregistre les détails du voyage dans un nouveau fichier et renvoie son contenu (avec trip_id)."""
    nights = (request.return_date - request.departure_date).days
    trip_details = {
        "departure_date": request.departure_date.isoformat(),
        "return_date": request.return_date.isoformat(),
        "duration": {"days": nights + 1, "nights": nights},
        "travelers": request.travelers.model_dump(),
        "budget": request.budget.model_dump(),
    }
    record = store.create(trip_details)
    logger.info("Voyage enregistré : %s", store.path_for(record["trip_id"]))
    return record


@app.post("/travel-profile")
def create_travel_profile(
    request: TravelPreferencesRequest,
    questionnaire: QuestionnaireRepository = Depends(get_questionnaire),
    store: TripStore = Depends(get_trip_store),
) -> dict:
    """Construit le profil voyageur (restrictions) et, si trip_id est fourni, l'ajoute au fichier du voyage."""
    answers = validate_and_normalize(request, questionnaire)
    if request.trip_id is not None:
        try:
            store.get(str(request.trip_id))
        except TripNotFoundError:
            raise HTTPException(status_code=404, detail=TRIP_NOT_FOUND)

    logger.info(
        "Profil demandé : %d option(s) cochée(s), %d réponse(s) personnalisée(s).",
        sum(len(answer["selected"]) for answer in answers.values()),
        sum(len(answer["custom"]) for answer in answers.values()),
    )
    profile = build_travel_profile(answers, questionnaire)

    if request.trip_id is not None:
        store.save_traveler_profile(str(request.trip_id), profile)
        logger.info("Profil ajouté au voyage %s", request.trip_id)

    return profile
