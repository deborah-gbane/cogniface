import os

import requests

from app import database  # noqa: F401  (charge le fichier .env)


API_URL = "http://127.0.0.1:8000/api/v1"

api = requests.Session()
api.headers["X-API-Key"] = os.environ["COGNIFACE_API_KEY"]


def detail_erreur(reponse):
    """Message lisible renvoyé par l'API."""
    try:
        return reponse.json()["detail"]
    except (ValueError, KeyError):
        return f"HTTP {reponse.status_code}"
