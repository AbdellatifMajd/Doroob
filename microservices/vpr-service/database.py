import os

import psycopg
from dotenv import load_dotenv

load_dotenv()

REQUIRED = ("DB_NAME", "DB_USER")


class MissingDatabaseConfig(psycopg.OperationalError):
    """Variables DB_* absentes : erreur explicite au lieu d'une connexion par défaut."""


def get_connection():
    missing = [name for name in REQUIRED if not os.getenv(name)]
    if missing:
        raise MissingDatabaseConfig(f"variables manquantes dans .env : {', '.join(missing)}")

    return psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=int(os.getenv("DB_CONNECT_TIMEOUT") or os.getenv("PGCONNECT_TIMEOUT") or 5),
    )
