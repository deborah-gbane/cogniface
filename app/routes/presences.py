from datetime import date

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text

from app.database import engine
from app.attendance import enregistrer_arrivee


router = APIRouter(
    prefix="/api/v1/presences",
    tags=["Présences"]
)


@router.post("/arrivee/{personne_id}")
def enregistrer_presence(personne_id: int):
    """Enregistre l'arrivée d'une personne."""
    try:
        with engine.connect() as connexion:
            personne = connexion.execute(
                text("""
                    SELECT id, actif
                    FROM personnes
                    WHERE id = :personne_id
                """),
                {"personne_id": personne_id}
            ).fetchone()

        if personne is None:
            raise HTTPException(
                status_code=404,
                detail="Personne introuvable."
            )

        if not personne.actif:
            raise HTTPException(
                status_code=400,
                detail="Cette personne est inactive."
            )

        return enregistrer_arrivee(personne_id)

    except HTTPException:
        raise
    except ValueError as erreur:
        raise HTTPException(status_code=400, detail=str(erreur))
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Erreur lors de l'enregistrement de la présence."
        )


@router.get("/")
def lister_presences(
    date_presence: date | None = Query(default=None)
):
    """Liste les présences, avec filtre facultatif par date."""
    try:
        with engine.connect() as connexion:
            resultat = connexion.execute(
                text("""
                    SELECT
                        pr.id,
                        pr.personne_id,
                        p.nom,
                        p.prenom,
                        p.matricule,
                        pr.date_presence,
                        pr.heure_arrivee,
                        pr.retard_minutes,
                        pr.statut_arrivee,
                        pr.heure_sortie,
                        pr.statut_sortie
                    FROM presences pr
                    JOIN personnes p ON p.id = pr.personne_id
                    WHERE (
                        CAST(:date_presence AS DATE) IS NULL
                        OR pr.date_presence = :date_presence
                    )
                    ORDER BY pr.date_presence DESC, pr.heure_arrivee ASC
                """),
                {"date_presence": date_presence}
            )
            lignes = resultat.mappings().all()

        return {
            "total": len(lignes),
            "presences": [
                {
                    cle: str(valeur) if valeur is not None else None
                    for cle, valeur in ligne.items()
                }
                for ligne in lignes
            ]
        }

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Erreur lors de la consultation des présences."
        )


@router.get("/personne/{personne_id}")
def presences_par_personne(personne_id: int):
    """Consulte l'historique de présence d'une personne."""
    try:
        with engine.connect() as connexion:
            personne = connexion.execute(
                text("""
                    SELECT id, nom, prenom, matricule
                    FROM personnes
                    WHERE id = :personne_id
                """),
                {"personne_id": personne_id}
            ).mappings().first()

            if personne is None:
                raise HTTPException(
                    status_code=404,
                    detail="Personne introuvable."
                )

            resultat = connexion.execute(
                text("""
                    SELECT
                        id,
                        date_presence,
                        heure_arrivee,
                        retard_minutes,
                        statut_arrivee,
                        heure_sortie,
                        statut_sortie
                    FROM presences
                    WHERE personne_id = :personne_id
                    ORDER BY date_presence DESC
                """),
                {"personne_id": personne_id}
            )
            lignes = resultat.mappings().all()

        return {
            "personne": dict(personne),
            "total": len(lignes),
            "presences": [
                {
                    cle: str(valeur) if valeur is not None else None
                    for cle, valeur in ligne.items()
                }
                for ligne in lignes
            ]
        }

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Erreur lors de la consultation de l'historique."
        )
