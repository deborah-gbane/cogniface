import faiss
import numpy as np


# Score cosinus minimal pour accepter une identité.
# Vérifié sur LFW : autant de reconnus qu'à 0,36, moins d'inconnus acceptés
# (rapports/evaluation.json).
SEUIL_RECONNAISSANCE = 0.45


def _normaliser(embedding):
    vecteur = np.array(embedding, dtype="float32").reshape(1, -1)
    faiss.normalize_L2(vecteur)
    return vecteur


class FaceSearch:
    """
    Moteur de recherche de visages avec FAISS
    et similarité cosinus.
    """

    def __init__(self, dimension=512):
        # Produit scalaire sur vecteurs normalisés = similarité cosinus.
        self.index = faiss.IndexFlatIP(dimension)

        # Identité associée à chaque embedding
        self.identites = []

    def ajouter_visage(self, embedding, identite):
        """Ajoute un embedding au moteur FAISS."""
        self.index.add(_normaliser(embedding))
        self.identites.append(identite)

    def rechercher(self, embedding, seuil=SEUIL_RECONNAISSANCE):
        """Renvoie (identité, score), ou (None, score) sous le seuil."""
        if self.index.ntotal == 0:
            return None, 0.0

        # Une personne vaut son meilleur score : le premier voisin suffit.
        scores, indices = self.index.search(_normaliser(embedding), 1)
        score = float(scores[0][0])

        if score >= seuil:
            return self.identites[int(indices[0][0])], score
        return None, score
