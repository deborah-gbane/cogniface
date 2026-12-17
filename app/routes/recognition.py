import cv2
import numpy as np

from fastapi import APIRouter, UploadFile, File, HTTPException
from sqlalchemy import text

from app.database import engine
from app.recognition_service import reconnaitre_visage
from app.attendance import enregistrer_arrivee


TAILLE_MAX = 8 * 1024 * 1024

router = APIRouter(
    prefix="/api/v1/recognition",
    tags=["Reconnaissance"]
)


@router.post("/")
def reconnaitre_et_enregistrer(
    image: UploadFile = File(...)
):
    """
    Reconnaît une personne à partir d'une image
    et enregistre automatiquement sa présence.
    """

    # ==========================================
    # 1. Vérifier le type de fichier
    # ==========================================

    if (
        not image.content_type
        or not image.content_type.startswith("image/")
    ):
        raise HTTPException(
            status_code=400,
            detail="Le fichier doit être une image."
        )

    # ==========================================
    # 2. Lire l'image
    # ==========================================

    contenu = image.file.read(TAILLE_MAX + 1)

    if not contenu or len(contenu) > TAILLE_MAX:
        raise HTTPException(
            status_code=400,
            detail="Image vide ou trop volumineuse (maximum 8 Mo)."
        )

    tableau = np.frombuffer(
        contenu,
        dtype=np.uint8
    )

    image_cv = cv2.imdecode(
        tableau,
        cv2.IMREAD_COLOR
    )

    if image_cv is None:
        raise HTTPException(
            status_code=400,
            detail="Impossible de lire l'image."
        )

    # ==========================================
    # 3. Reconnaissance faciale
    # ==========================================

    resultats = reconnaitre_visage(image_cv)

    # ==========================================
    # 4. Aucun visage
    # ==========================================

    if len(resultats) == 0:

        return {
            "reconnu": False,
            "presence_enregistree": False,
            "message": "Aucun visage détecté."
        }

    # ==========================================
    # 5. Plusieurs visages
    # ==========================================

    if len(resultats) > 1:

        return {
            "reconnu": False,
            "presence_enregistree": False,
            "message": "Plusieurs visages détectés."
        }

    # ==========================================
    # 6. Résultat de reconnaissance
    # ==========================================

    resultat = resultats[0]

    personne_id = resultat["personne_id"]

    # Le score est utilisé uniquement en interne.
    # Il n'est jamais envoyé à l'application cliente.

    # ==========================================
    # 7. Visage non reconnu
    # ==========================================

    if personne_id is None:

        return {
            "reconnu": False,
            "presence_enregistree": False,
            "message": "Visage non reconnu."
        }

    # ==========================================
    # 8. Chercher la personne dans PostgreSQL
    # ==========================================

    with engine.connect() as connexion:

        resultat_db = connexion.execute(
            text("""
                SELECT
                    id,
                    nom,
                    prenom,
                    matricule,
                    actif
                FROM personnes
                WHERE id = :personne_id
            """),
            {
                "personne_id": personne_id
            }
        )

        personne = resultat_db.fetchone()

    # ==========================================
    # 9. Personne introuvable
    # ==========================================

    if personne is None:

        return {
            "reconnu": False,
            "presence_enregistree": False,
            "message": "Personne introuvable."
        }

    # ==========================================
    # 10. Personne inactive
    # ==========================================

    if not personne.actif:

        return {
            "reconnu": False,
            "presence_enregistree": False,
            "message": "Cette personne est inactive."
        }

    # ==========================================
    # 11. Enregistrer la présence
    # ==========================================

    try:

        presence = enregistrer_arrivee(
            personne.id
        )

    except ValueError as erreur:

        raise HTTPException(
            status_code=400,
            detail=str(erreur)
        )

    except Exception:

        raise HTTPException(
            status_code=500,
            detail="Erreur lors de l'enregistrement de la présence."
        )

    # ==========================================
    # 12. Réponse API propre
    # ==========================================

    if presence["nouvelle_presence"]:

        message = (
            "Présence enregistrée avec succès."
        )

    else:

        message = (
            "Présence déjà enregistrée aujourd'hui."
        )

    return {
        "reconnu": True,
        "personne_id": personne.id,
        "nom": personne.nom,
        "prenom": personne.prenom,
        "matricule": personne.matricule,
        "presence_enregistree": presence["nouvelle_presence"],
        "message": message,
        "heure_arrivee": str(
            presence["heure_arrivee"]
        )[:8],
        "statut_arrivee": presence["statut_arrivee"],
        "retard_minutes": presence["retard_minutes"]
    }
