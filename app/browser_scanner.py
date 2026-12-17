import threading
import time
from datetime import date

import cv2
import streamlit as st
from sqlalchemy import text
from streamlit_webrtc import VideoProcessorBase

from app import recognition_service as recognition
from app.database import engine
from app.attendance import enregistrer_arrivee
from app.face_search import SEUIL_RECONNAISSANCE




@st.cache_data(ttl=30)
def charger_personnes_actives():
    with engine.connect() as connexion:
        lignes = connexion.execute(text("""
            SELECT id, nom, prenom, matricule
            FROM personnes
            WHERE actif = TRUE
        """)).fetchall()

    return {
        ligne.id: {
            "nom": ligne.nom,
            "prenom": ligne.prenom,
            "matricule": ligne.matricule,
        }
        for ligne in lignes
    }


class CognifaceVideoProcessor(VideoProcessorBase):
    def __init__(self):
        self.verrou = threading.RLock()
        self.resultat = {
            "message": "Placez un seul visage devant la caméra.",
            "personne": None,
            "heure": None,
            "statut": None,
        }
        self.derniere_personne = None
        self.derniere_date = date.today()
        # Le tableau de bord a son propre index FAISS, distinct de l'API :
        # sans ce rechargement, les nouveaux inscrits restent inconnus.
        recognition.actualiser_moteur_embeddings()
        charger_personnes_actives.clear()
        self.personnes = charger_personnes_actives()
        self.pause_jusqua = 0.0

    def recv(self, frame):
        image = frame.to_ndarray(format="bgr24")


        try:
            visages = recognition.face_app.get(image)

            if len(visages) == 0:
                self._definir_resultat(
                    "Aucun visage détecté.", None, None, None
                )

            elif len(visages) > 1:
                self._definir_resultat(
                    "Une seule personne à la fois, s'il vous plaît.",
                    None, None, None
                )

            else:
                visage = visages[0]
                x1, y1, x2, y2 = map(int, visage.bbox)

                personne_id, score = recognition.moteur.rechercher(
                    visage.embedding,
                    seuil=SEUIL_RECONNAISSANCE,
                )

                if personne_id is None:
                    cv2.rectangle(
                        image, (x1, y1), (x2, y2), (0, 0, 255), 2
                    )
                    self._definir_resultat(
                        "Visage non reconnu.", None, None, None
                    )

                else:
                    personne = self.personnes.get(personne_id)

                    if personne is None:
                        self.personnes = charger_personnes_actives()
                        personne = self.personnes.get(personne_id)

                    if personne is None:
                        self._definir_resultat(
                            "Personne inactive ou introuvable.",
                            None, None, None
                        )
                    else:
                        if date.today() != self.derniere_date:
                            self.derniere_date = date.today()
                            self.derniere_personne = None

                        with self.verrou:
                            if self.derniere_personne != personne_id:
                                try:
                                    presence = enregistrer_arrivee(
                                        personne_id
                                    )
                                    self.derniere_personne = personne_id

                                    heure = presence.get("heure_arrivee")
                                    statut = presence.get("statut_arrivee")

                                    message = (
                                        "Présence enregistrée."
                                        if presence.get("nouvelle_presence")
                                        else "Présence déjà enregistrée aujourd'hui."
                                    )

                                    self._definir_resultat(
                                        message, personne, heure, statut
                                    )
                                except Exception:
                                    self._definir_resultat(
                                        "Erreur lors de l'enregistrement.",
                                        personne, None, None
                                    )
                            else:
                                # Garder les informations visibles en direct
                                # sans enregistrer une nouvelle présence.
                                try:
                                    with engine.connect() as connexion:
                                        ligne = connexion.execute(
                                            text("""
                                                SELECT heure_arrivee, statut_arrivee
                                                FROM presences
                                                WHERE personne_id = :personne_id
                                                  AND date_presence = :date_presence
                                                ORDER BY id DESC
                                                LIMIT 1
                                            """),
                                            {
                                                "personne_id": personne_id,
                                                "date_presence": date.today(),
                                            },
                                        ).fetchone()

                                    if ligne:
                                        self._definir_resultat(
                                            "Présence déjà enregistrée aujourd'hui.",
                                            personne,
                                            ligne.heure_arrivee,
                                            ligne.statut_arrivee,
                                        )
                                    else:
                                        self._definir_resultat(
                                            "Visage reconnu.",
                                            personne,
                                            None,
                                            None,
                                        )
                                except Exception as erreur:
                                    print(f"Erreur de lecture de présence : {erreur}")
                                    self._definir_resultat(
                                        "Visage reconnu, mais présence à vérifier.",
                                        personne,
                                        None,
                                        None,
                                    )

                        # Pause visuelle de 3 secondes après reconnaissance.
                        self.pause_jusqua = time.monotonic() + 3.0

                        cv2.rectangle(
                            image, (x1, y1), (x2, y2), (60, 160, 60), 2
                        )

        except Exception:
            self._definir_resultat(
                "Erreur de traitement de l'image.", None, None, None
            )

        return frame.from_ndarray(image, format="bgr24")

    def _definir_resultat(self, message, personne, heure, statut):
        with self.verrou:
            self.resultat = {
                "message": message,
                "personne": personne,
                "heure": heure,
                "statut": statut,
            }

    def lire_resultat(self):
        with self.verrou:
            return dict(self.resultat)
