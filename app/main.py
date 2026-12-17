from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse

from app.database import engine
from sqlalchemy import text

from app.routes.personnes import router as personnes_router
from app.routes.recognition import router as recognition_router
from app.routes.presences import router as presences_router
from app.securite import verifier_cle


# Création de l'application FastAPI
app = FastAPI(
    title="Cogniface API",
    description="API de gestion de présence par reconnaissance faciale",
    version="1.0.0"
)


# Enregistrement des routes
for router in (personnes_router, recognition_router, presences_router):
    app.include_router(router, dependencies=[Depends(verifier_cle)])


@app.get("/")
def accueil():
    """
    Route d'accueil de l'API.
    """

    return {
        "message": "Cogniface API fonctionne",
        "version": "1.0.0"
    }


@app.get("/health")
def health_check():
    """
    Vérifie que l'API et PostgreSQL fonctionnent.
    """

    try:
        with engine.connect() as connexion:
            connexion.execute(text("SELECT 1"))

        return {
            "status": "ok",
            "database": "connected"
        }

    except Exception as erreur:
        print(f"Base inaccessible : {erreur}")
        return JSONResponse(
            status_code=503,
            content={"status": "error", "database": "disconnected"},
        )
