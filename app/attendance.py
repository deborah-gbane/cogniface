from datetime import datetime

from sqlalchemy import text

from app.database import engine


def enregistrer_arrivee(personne_id, maintenant=None):
    """
    Enregistre l'arrivée d'une personne reconnue.

    Règles :
    - heure de début : 09:00
    - marge : 5 minutes
    - après 09:05 : retard
    """

    maintenant = maintenant or datetime.now()

    date_presence = maintenant.date()
    heure_arrivee = maintenant.time()

    with engine.begin() as connexion:

        # Récupérer l'horaire configuré
        resultat = connexion.execute(
            text("""
                SELECT
                    heure_debut,
                    marge_minutes
                FROM horaires
                ORDER BY id
                LIMIT 1
            """)
        )

        horaire = resultat.fetchone()

        if horaire is None:
            raise ValueError(
                "Aucun horaire n'est configuré."
            )

        heure_debut = horaire.heure_debut
        marge_minutes = horaire.marge_minutes

        # Calcul du retard
        debut = datetime.combine(
            date_presence,
            heure_debut
        )

        arrivee = datetime.combine(
            date_presence,
            heure_arrivee
        )

        retard_minutes = max(
            0,
            int(
                (arrivee - debut).total_seconds() // 60
            )
        )

        # Déterminer le statut
        limite = debut.timestamp() + (
            marge_minutes * 60
        )

        if arrivee.timestamp() <= limite:
            statut_arrivee = "a_l_heure"
        else:
            statut_arrivee = "en_retard"

        # Seule une personne active est enregistrée, une seule fois par jour,
        # même si deux caméras la reconnaissent au même instant.
        presence_id = connexion.execute(
            text("""
                INSERT INTO presences (
                    personne_id,
                    date_presence,
                    heure_arrivee,
                    retard_minutes,
                    statut_arrivee
                )
                SELECT
                    id,
                    :date_presence,
                    :heure_arrivee,
                    :retard_minutes,
                    :statut_arrivee
                FROM personnes
                WHERE id = :personne_id
                  AND actif = TRUE
                ON CONFLICT (personne_id, date_presence) DO NOTHING
                RETURNING id
            """),
            {
                "personne_id": personne_id,
                "date_presence": date_presence,
                "heure_arrivee": heure_arrivee,
                "retard_minutes": retard_minutes,
                "statut_arrivee": statut_arrivee
            }
        ).scalar()

        if presence_id is None:

            presence_existante = connexion.execute(
                text("""
                    SELECT
                        id,
                        heure_arrivee,
                        statut_arrivee,
                        retard_minutes
                    FROM presences
                    WHERE personne_id = :personne_id
                      AND date_presence = :date_presence
                """),
                {
                    "personne_id": personne_id,
                    "date_presence": date_presence
                }
            ).fetchone()

            if presence_existante is None:
                raise ValueError("Personne inactive ou introuvable.")

            return {
                "nouvelle_presence": False,
                "message": "Présence déjà enregistrée.",
                "presence_id": presence_existante.id,
                "heure_arrivee": str(presence_existante.heure_arrivee),
                "statut_arrivee": presence_existante.statut_arrivee,
                "retard_minutes": presence_existante.retard_minutes
            }

    return {
        "nouvelle_presence": True,
        "presence_id": presence_id,
        "date_presence": str(date_presence),
        "heure_arrivee": str(heure_arrivee),
        "statut_arrivee": statut_arrivee,
        "retard_minutes": retard_minutes
    }
