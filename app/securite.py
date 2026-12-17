import os
import secrets

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

from app import database  # noqa: F401  (charge le fichier .env)


# Sans clé configurée, l'API refuse de démarrer.
CLE_API = os.environ["COGNIFACE_API_KEY"]
if len(CLE_API) < 20:
    raise RuntimeError("COGNIFACE_API_KEY doit contenir au moins 20 caractères.")


def verifier_cle(cle: str = Security(APIKeyHeader(name="X-API-Key"))):
    """Bloque toute requête sans la bonne clé."""
    if not secrets.compare_digest(cle.encode(), CLE_API.encode()):
        raise HTTPException(status_code=401, detail="Clé d'API invalide.")
