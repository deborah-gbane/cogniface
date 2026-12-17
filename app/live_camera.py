import os
import cv2
import numpy as np

from sqlalchemy import text

from app.face_embedding import app as face_app
from app.face_search import SEUIL_RECONNAISSANCE, FaceSearch
from app.database import engine
from app.attendance import enregistrer_arrivee



moteur = FaceSearch(dimension=512)


def charger_embeddings():
    """Charge les embeddings des personnes actives."""
    with engine.connect() as connexion:
        resultat = connexion.execute(text("""
            SELECT id, embedding_path
            FROM personnes
            WHERE actif = TRUE
              AND embedding_path IS NOT NULL
        """))
        personnes_db = resultat.fetchall()

    for personne in personnes_db:
        chemin = personne.embedding_path

        if not chemin or not os.path.exists(chemin):
            continue

        fichiers = (
            [chemin]
            if os.path.isfile(chemin)
            else [
                os.path.join(chemin, fichier)
                for fichier in sorted(os.listdir(chemin))
                if fichier.endswith(".npy")
            ]
        )

        for fichier in fichiers:
            try:
                embedding = np.load(fichier)
                moteur.ajouter_visage(embedding, personne.id)
            except Exception as erreur:
                print(f"⚠️ Embedding ignoré ({fichier}) : {erreur}")

    print(f"✅ {moteur.index.ntotal} embeddings chargés.")


def charger_personnes():
    """Charge les informations des personnes actives."""
    personnes = {}

    with engine.connect() as connexion:
        resultat = connexion.execute(text("""
            SELECT id, nom, prenom, matricule
            FROM personnes
            WHERE actif = TRUE
        """))

        for personne in resultat:
            personnes[personne.id] = {
                "nom": personne.nom,
                "prenom": personne.prenom,
                "matricule": personne.matricule
            }

    print(f"✅ {len(personnes)} personne(s) active(s) chargée(s).")
    return personnes


def charger_presences_du_jour():
    """Récupère les présences déjà enregistrées aujourd'hui."""
    presences = {}

    with engine.connect() as connexion:
        resultat = connexion.execute(text("""
            SELECT personne_id, heure_arrivee
            FROM presences
            WHERE date_presence = CURRENT_DATE
        """))

        for ligne in resultat:
            if ligne.heure_arrivee is not None:
                presences[ligne.personne_id] = str(
                    ligne.heure_arrivee
                )[:8]

    print(f"📋 {len(presences)} présence(s) déjà enregistrée(s) aujourd'hui.")
    return presences


def afficher_texte(image, texte, position, couleur, taille=0.7):
    cv2.putText(
        image,
        texte,
        position,
        cv2.FONT_HERSHEY_SIMPLEX,
        taille,
        couleur,
        2,
        cv2.LINE_AA
    )


charger_embeddings()
personnes = charger_personnes()
presences_du_jour = charger_presences_du_jour()


def lancer_camera():
    camera = cv2.VideoCapture(0)

    if not camera.isOpened():
        print("❌ Impossible d'ouvrir la caméra.")
        return

    print("📷 Cogniface est démarré.")
    print("Présente-toi devant la caméra.")
    print("Appuie sur Q pour quitter.")

    VERT = (0, 200, 0)
    ROUGE = (0, 0, 255)
    BLANC = (255, 255, 255)
    ORANGE = (0, 165, 255)

    try:
        while True:
            ok, image = camera.read()

            if not ok:
                print("❌ Impossible de lire l'image.")
                break

            visages = face_app.get(image)

            if len(visages) == 0:
                afficher_texte(
                    image,
                    "Aucun visage detecte",
                    (20, 35),
                    BLANC
                )

            elif len(visages) > 1:
                afficher_texte(
                    image,
                    "Une seule personne a la fois",
                    (20, 35),
                    ORANGE
                )

            else:
                visage = visages[0]
                x1, y1, x2, y2 = map(int, visage.bbox)

                personne_id, _ = moteur.rechercher(
                    visage.embedding,
                    seuil=SEUIL_RECONNAISSANCE
                )

                if personne_id is None:
                    cv2.rectangle(image, (x1, y1), (x2, y2), ROUGE, 2)
                    afficher_texte(
                        image,
                        "Visage non reconnu",
                        (20, 35),
                        ROUGE
                    )

                else:
                    personne = personnes.get(personne_id)

                    if personne is None:
                        afficher_texte(
                            image,
                            "Personne inactive ou introuvable",
                            (20, 35),
                            ROUGE
                        )
                    else:
                        nom_complet = (
                            f"{personne['prenom']} {personne['nom']}"
                        )
                        matricule = personne["matricule"]

                        # Enregistrement immédiat, une seule fois par jour.
                        if personne_id not in presences_du_jour:
                            try:
                                presence = enregistrer_arrivee(personne_id)

                                heure = presence.get("heure_arrivee")
                                if heure:
                                    presences_du_jour[personne_id] = str(
                                        heure
                                    )[:8]

                                # Même si elle existait déjà en base,
                                # on conserve le résultat pour éviter
                                # de répéter les requêtes à chaque image.
                                elif not presence.get("nouvelle_presence"):
                                    presences_du_jour[personne_id] = ""

                            except Exception as erreur:
                                print(
                                    "❌ Erreur d'enregistrement :",
                                    erreur
                                )
                                cv2.rectangle(
                                    image, (x1, y1), (x2, y2), ORANGE, 2
                                )
                                afficher_texte(
                                    image,
                                    "Erreur d'enregistrement",
                                    (20, 35),
                                    ORANGE
                                )
                                cv2.imshow("Cogniface - Presence", image)
                                if cv2.waitKey(1) & 0xFF == ord("q"):
                                    break
                                continue

                        heure = presences_du_jour.get(personne_id, "")

                        cv2.rectangle(
                            image, (x1, y1), (x2, y2), VERT, 2
                        )

                        afficher_texte(
                            image,
                            nom_complet,
                            (20, 35),
                            VERT
                        )
                        afficher_texte(
                            image,
                            f"Matricule : {matricule}",
                            (20, 70),
                            BLANC,
                            0.6
                        )
                        afficher_texte(
                            image,
                            "Presence enregistree avec succes",
                            (20, 110),
                            VERT,
                            0.6
                        )

                        if heure:
                            afficher_texte(
                                image,
                                f"Heure d'arrivee : {heure}",
                                (20, 145),
                                BLANC,
                                0.6
                            )

            cv2.imshow("Cogniface - Presence", image)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    finally:
        camera.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    lancer_camera()
