import os
import shutil
import tempfile
import cv2
import numpy as np
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from pathlib import Path
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database import engine
from app.schemas import PersonneCreate
from app import recognition_service
from app.recognition_service import (
    RACINE,
    actualiser_moteur_embeddings,
    face_app,
)


router = APIRouter(
    prefix="/api/v1/personnes",
    tags=["Personnes"]
)


@router.post("/")
def creer_personne(personne: PersonneCreate):
    """
    Crée une nouvelle personne.
    """

    try:
        with engine.begin() as connexion:

            resultat = connexion.execute(
                text("""
                    INSERT INTO personnes
                    (nom, prenom, matricule)
                    VALUES
                    (:nom, :prenom, :matricule)
                    RETURNING id, nom, prenom, matricule, actif
                """),
                {
                    "nom": personne.nom,
                    "prenom": personne.prenom,
                    "matricule": personne.matricule
                }
            )

            ligne = resultat.fetchone()

            return dict(ligne._mapping)

    except IntegrityError as erreur:
        raise HTTPException(
            status_code=409,
            detail="Ce matricule est déjà utilisé."
        ) from erreur


@router.get("/")
def lister_personnes():
    """
    Retourne toutes les personnes.
    """

    with engine.connect() as connexion:

        resultat = connexion.execute(
            text("""
                SELECT
                    id,
                    nom,
                    prenom,
                    matricule,
                    actif
                FROM personnes
                WHERE matricule NOT LIKE 'supprime-%'
                ORDER BY id
            """)
        )

        return [
            dict(ligne._mapping)
            for ligne in resultat
        ]


@router.get("/{personne_id}")
def obtenir_personne(personne_id: int):
    """
    Retourne une personne grâce à son identifiant.
    """

    with engine.connect() as connexion:

        resultat = connexion.execute(
            text("""
                SELECT
                    id,
                    nom,
                    prenom,
                    matricule,
                    actif
                FROM personnes
                WHERE id = :id
            """),
            {"id": personne_id}
        )

        ligne = resultat.fetchone()

        if ligne is None:
            raise HTTPException(
                status_code=404,
                detail="Personne introuvable"
            )

        return dict(ligne._mapping)


@router.put("/{personne_id}")
def modifier_personne(
    personne_id: int,
    personne: PersonneCreate
):
    """
    Modifie les informations d'une personne.
    """

    try:
        with engine.begin() as connexion:

            resultat = connexion.execute(
                text("""
                    UPDATE personnes
                    SET
                        nom = :nom,
                        prenom = :prenom,
                        matricule = :matricule
                    WHERE id = :id
                    RETURNING id, nom, prenom, matricule, actif
                """),
                {
                    "id": personne_id,
                    "nom": personne.nom,
                    "prenom": personne.prenom,
                    "matricule": personne.matricule
                }
            )

            ligne = resultat.fetchone()

            if ligne is None:
                raise HTTPException(
                    status_code=404,
                    detail="Personne introuvable"
                )

            return dict(ligne._mapping)

    except HTTPException:
        raise

    except IntegrityError as erreur:
        raise HTTPException(
            status_code=409,
            detail="Ce matricule est déjà utilisé."
        ) from erreur



@router.delete("/{personne_id}")
def supprimer_personne(personne_id: int):
    """
    Supprime la fiche et les empreintes de la personne.
    Conserve les historiques de présence et d'absence.
    """
    dossier_attendu = (
        RACINE / "data" / "embeddings" / f"personne_{personne_id}"
    ).resolve()

    with engine.connect() as connexion:
        personne = connexion.execute(
            text("""
                SELECT id, embedding_path
                FROM personnes
                WHERE id = :id
            """),
            {"id": personne_id},
        ).fetchone()

    if personne is None:
        raise HTTPException(status_code=404, detail="Personne introuvable.")

    chemin_enregistre = personne.embedding_path
    if chemin_enregistre:
        chemin = Path(chemin_enregistre)
        chemin_resolu = (
            chemin if chemin.is_absolute() else RACINE / chemin
        ).resolve()

        if (
            chemin_resolu != dossier_attendu
            and dossier_attendu not in chemin_resolu.parents
        ):
            raise HTTPException(
                status_code=400,
                detail="Chemin d'empreintes non autorisé. Suppression annulée.",
            )

    dossier_temporaire = None
    if dossier_attendu.exists():
        dossier_temporaire = Path(
            tempfile.mkdtemp(prefix="cogniface_suppression_")
        )
        shutil.move(
            str(dossier_attendu),
            str(dossier_temporaire / dossier_attendu.name),
        )

    try:
        with engine.begin() as connexion:
            # Une fiche liée à un historique ne peut pas être effacée :
            # on retire alors tout ce qui identifie la personne.
            historique = connexion.execute(
                text("""
                    SELECT EXISTS (SELECT 1 FROM presences WHERE personne_id = :id)
                        OR EXISTS (SELECT 1 FROM absences WHERE personne_id = :id)
                """),
                {"id": personne_id},
            ).scalar()
            resultat = connexion.execute(
                text("""
                    UPDATE personnes
                    SET nom = 'Personne', prenom = 'supprimée',
                        matricule = 'supprime-' || id,
                        actif = FALSE, embedding_path = NULL
                    WHERE id = :id
                    RETURNING id
                """ if historique else """
                    DELETE FROM personnes
                    WHERE id = :id
                    RETURNING id
                """),
                {"id": personne_id},
            ).fetchone()

            if resultat is None:
                raise HTTPException(
                    status_code=404,
                    detail="Personne introuvable.",
                )

    except Exception as erreur:
        if dossier_temporaire is not None:
            sauvegarde = dossier_temporaire / dossier_attendu.name
            if sauvegarde.exists():
                dossier_attendu.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(sauvegarde), str(dossier_attendu))
            shutil.rmtree(dossier_temporaire, ignore_errors=True)

        if isinstance(erreur, HTTPException):
            raise
        raise HTTPException(
            status_code=500,
            detail="Échec de la suppression en base ; restauration tentée.",
        ) from erreur

    (RACINE / "data" / "faces" / f"personne_{personne_id}.jpg").unlink(
        missing_ok=True
    )
    if dossier_temporaire is not None:
        shutil.rmtree(dossier_temporaire, ignore_errors=True)

    try:
        actualiser_moteur_embeddings()
    except Exception as erreur:
        raise HTTPException(
            status_code=500,
            detail=(
                "Fiche supprimée, mais actualisation FAISS échouée. "
                "Redémarre l'API et vérifie les logs."
            ),
        ) from erreur

    return {
        "message": (
            "Fiche et empreintes supprimées. "
            "L'historique des présences et absences est conservé."
        ),
        "id": personne_id,
    }


@router.patch("/{personne_id}/statut")
def changer_statut_personne(personne_id: int):
    """Active ou désactive une personne sans supprimer son historique."""
    try:
        with engine.begin() as connexion:
            resultat = connexion.execute(
                text("""
                    UPDATE personnes
                    SET actif = NOT COALESCE(actif, FALSE)
                    WHERE id = :id
                    RETURNING id, nom, prenom, matricule, actif
                """),
                {"id": personne_id},
            )
            ligne = resultat.fetchone()

            if ligne is None:
                raise HTTPException(
                    status_code=404,
                    detail="Personne introuvable",
                )

        actualiser_moteur_embeddings()
        return dict(ligne._mapping)

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Impossible de modifier le statut de cette personne.",
        )


@router.post("/{personne_id}/visage")
async def enregistrer_visage(
    personne_id: int,
    image: UploadFile = File(...),
):
    """Enregistre une empreinte et conserve une photo de référence."""
    if not image.content_type or not image.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Le fichier doit être une image.")

    contenu = await image.read()
    if not contenu or len(contenu) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image vide ou trop volumineuse (maximum 8 Mo).")

    tableau = np.frombuffer(contenu, dtype=np.uint8)
    image_cv = cv2.imdecode(tableau, cv2.IMREAD_COLOR)
    if image_cv is None:
        raise HTTPException(status_code=400, detail="Impossible de lire l'image.")

    visages = face_app.get(image_cv)
    if len(visages) != 1:
        raise HTTPException(
            status_code=400,
            detail="La capture doit contenir exactement un visage.",
        )

    with engine.connect() as connexion:
        personne = connexion.execute(
            text("SELECT id, actif FROM personnes WHERE id = :id"),
            {"id": personne_id},
        ).fetchone()

    if personne is None:
        raise HTTPException(status_code=404, detail="Personne introuvable.")
    if not personne.actif:
        raise HTTPException(status_code=409, detail="Activez la personne avant l'inscription faciale.")

    # Un même visage sur deux fiches rendrait l'identification arbitraire.
    proche, _ = recognition_service.moteur.rechercher(visages[0].embedding)
    if proche not in (None, personne_id):
        raise HTTPException(
            status_code=409,
            detail=f"Ce visage ressemble trop à celui de la fiche {proche}.",
        )

    dossier = RACINE / "data" / "embeddings" / f"personne_{personne_id}"
    dossier.mkdir(parents=True, exist_ok=True)

    fichiers = sorted(
        nom for nom in os.listdir(dossier)
        if nom.startswith("visage_") and nom.endswith(".npy")
    )
    destination = dossier / f"visage_{len(fichiers) + 1:02d}.npy"
    temporaire = destination.with_suffix(".npy.tmp")

    with open(temporaire, "wb") as fichier_embedding:
        np.save(fichier_embedding, visages[0].embedding)
    os.replace(temporaire, destination)

    dossier_photos = RACINE / "data" / "faces"
    dossier_photos.mkdir(parents=True, exist_ok=True)
    photo_reference = dossier_photos / f"personne_{personne_id}.jpg"
    nouvelle_photo = not photo_reference.exists()

    try:
        with engine.begin() as connexion:
            connexion.execute(
                text("UPDATE personnes SET embedding_path = :chemin WHERE id = :id"),
                {"chemin": str(dossier), "id": personne_id},
            )

        if nouvelle_photo:
            ok, jpeg = cv2.imencode(".jpg", image_cv)
            if not ok:
                raise RuntimeError("Impossible de préparer la photo de référence.")
            temporaire_photo = photo_reference.with_suffix(".jpg.tmp")
            temporaire_photo.write_bytes(jpeg.tobytes())
            os.replace(temporaire_photo, photo_reference)

        actualiser_moteur_embeddings()

    except Exception as erreur:
        try:
            destination.unlink(missing_ok=True)
        except OSError:
            pass
        raise HTTPException(
            status_code=500,
            detail="Impossible d'enregistrer l'empreinte ou la photo de référence.",
        ) from erreur

    return {
        "message": "Empreinte faciale enregistrée.",
        "personne_id": personne_id,
        "visages_enregistres": len(fichiers) + 1,
        "photo_reference_enregistree": photo_reference.exists(),
    }


@router.get("/{personne_id}/photo")
def obtenir_photo_personne(personne_id: int):
    """Renvoie la photo de référence d'une personne."""
    photo = RACINE / "data" / "faces" / f"personne_{personne_id}.jpg"

    with engine.connect() as connexion:
        personne = connexion.execute(
            text("SELECT id FROM personnes WHERE id = :id"),
            {"id": personne_id},
        ).fetchone()

    if personne is None:
        raise HTTPException(status_code=404, detail="Personne introuvable.")
    if not photo.is_file():
        raise HTTPException(status_code=404, detail="Aucune photo de référence enregistrée.")

    return FileResponse(photo, media_type="image/jpeg")
