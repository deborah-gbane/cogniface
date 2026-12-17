from pathlib import Path

import numpy as np
from sqlalchemy import text

from app.database import engine
from app.face_embedding import app as face_app
from app.face_search import SEUIL_RECONNAISSANCE, FaceSearch


RACINE = Path(__file__).resolve().parents[1]

moteur = FaceSearch()


def actualiser_moteur_embeddings():
    """Reconstruit FAISS avec les empreintes des personnes actives."""
    global moteur

    nouveau_moteur = FaceSearch()

    with engine.connect() as connexion:
        lignes = connexion.execute(text("""
            SELECT id, embedding_path
            FROM personnes
            WHERE actif = TRUE
              AND embedding_path IS NOT NULL
        """)).fetchall()

    for personne in lignes:
        # Un chemin absolu remplace RACINE, un chemin relatif la complète.
        chemin = RACINE / personne.embedding_path
        fichiers = [chemin] if chemin.is_file() else sorted(chemin.glob("*.npy"))

        if not fichiers:
            print(f"⚠️ Empreintes introuvables pour personne_id={personne.id}")

        for fichier in fichiers:
            try:
                nouveau_moteur.ajouter_visage(np.load(fichier), personne.id)
            except (OSError, ValueError) as erreur:
                print(f"Embedding ignoré ({fichier}) : {erreur}")

    moteur = nouveau_moteur
    print(f"FAISS actualisé : {moteur.index.ntotal} empreinte(s).")


# Charger les empreintes au démarrage
actualiser_moteur_embeddings()


def reconnaitre_visage(image, seuil=SEUIL_RECONNAISSANCE):
    """
    Détecte et reconnaît les visages présents
    dans une image.
    """
    resultats = []

    for visage in face_app.get(image):
        personne_id, score = moteur.rechercher(visage.embedding, seuil=seuil)
        resultats.append({
            "personne_id": personne_id,
            "score": round(score, 4),
        })

    return resultats
