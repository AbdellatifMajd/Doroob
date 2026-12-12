"""Enregistrement temporaire des voyages dans des fichiers JSON (un fichier par voyage).

Solution provisoire pour analyser les données avant de choisir une vraie base :
    data/trips/<trip_id>.json
    {
      "trip_id": "...",
      "created_at": "...",
      "updated_at": "...",
      "trip_details": {...},        # page « Détails du séjour »
      "traveler_profile": null      # rempli à la fin du questionnaire
    }
"""

import json
import os
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class TripNotFoundError(LookupError):
    pass


class TripStore:
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self._lock = threading.Lock()

    def path_for(self, trip_id: str) -> Path:
        # trip_id est toujours un UUID validé : pas de chemin arbitraire possible.
        return self.directory / f"{uuid.UUID(str(trip_id))}.json"

    def _write(self, path: Path, record: dict) -> None:
        """Écriture atomique : fichier temporaire puis remplacement."""
        self.directory.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(record, file, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def create(self, trip_details: dict) -> dict:
        trip_id = str(uuid.uuid4())
        now = _now()
        record = {
            "trip_id": trip_id,
            "created_at": now,
            "updated_at": now,
            "trip_details": trip_details,
            "traveler_profile": None,
        }
        with self._lock:
            self._write(self.path_for(trip_id), record)
        return record

    def get(self, trip_id: str) -> dict:
        path = self.path_for(trip_id)
        if not path.is_file():
            raise TripNotFoundError(trip_id)
        return json.loads(path.read_text(encoding="utf-8"))

    def save_traveler_profile(self, trip_id: str, profile: dict) -> dict:
        """Ajoute (ou remplace, si le questionnaire est refait) le profil dans le fichier du voyage."""
        with self._lock:
            record = self.get(trip_id)
            record["traveler_profile"] = profile
            record["updated_at"] = _now()
            self._write(self.path_for(trip_id), record)
        return record
