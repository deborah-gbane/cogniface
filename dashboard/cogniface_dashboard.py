import base64
import html
import requests
import pandas as pd
import streamlit as st
from streamlit_webrtc import webrtc_streamer
from app.browser_scanner import CognifaceVideoProcessor
from captures_faciales import afficher_captures
from client import API_URL, api, detail_erreur
from datetime import date, datetime


st.set_page_config(
    page_title="Cogniface | Présences",
    page_icon="👤",
    layout="wide",
    initial_sidebar_state="expanded",
)

VERT = "#4F7A5C"
VERT_CLAIR = "#E3EAE0"
FOND = "#F4F6F1"
TEXTE = "#2F4538"

# ---------- Style vert sauge ----------
st.markdown(
    f"""
    <style>
    .stApp {{
        background: {FOND};
        color: {TEXTE};
    }}

    .block-container {{
        padding-top: 2rem;
        max-width: 1300px;
    }}

    [data-testid="stHeader"] {{
        background: {FOND};
    }}

    [data-testid="stSidebar"] {{
        background: {VERT_CLAIR};
        border-right: 1px solid #cfd9cb;
    }}

    [data-testid="stSidebar"] .stRadio > div {{
        gap: 0.25rem;
    }}

    [data-testid="stSidebar"] .stRadio label {{
        padding: 10px 14px;
        border-radius: 10px;
        width: 100%;
        font-weight: 500;
        cursor: pointer;
    }}

    [data-testid="stSidebar"] .stRadio label:hover {{
        background: #d3dfce;
    }}

    [data-testid="stSidebar"] .stRadio label:has(input:checked) {{
        background: {VERT};
        color: white;
    }}

    [data-testid="stSidebar"] .stRadio label:has(input:checked) p {{
        color: white;
    }}

    [data-testid="stSidebar"] .stRadio [data-baseweb="radio"] > div:first-child {{
        display: none;
    }}

    [data-testid="stMetric"] {{
        background: white;
        border: 1px solid #d7e0d3;
        border-radius: 12px;
        padding: 16px 20px;
        box-shadow: 0 1px 3px rgba(47,69,56,0.06);
    }}

    [data-testid="stMetricLabel"] {{
        color: #6b7f72;
        font-size: 0.85rem;
    }}

    [data-testid="stMetricValue"] {{
        color: {TEXTE};
        font-weight: 700;
    }}

    [data-testid="stDataFrame"] {{
        border: 1px solid #d7e0d3;
        border-radius: 10px;
        overflow: hidden;
    }}

    h1, h2, h3 {{
        color: {TEXTE};
    }}

    div.stButton > button {{
        background: {VERT};
        color: white;
        border: 1px solid {VERT};
        border-radius: 9px;
    }}

    div.stButton > button:hover {{
        background: #3D6349;
        color: white;
        border-color: #3D6349;
    }}

    div[data-testid="stDownloadButton"] button {{
        background: {VERT_CLAIR};
        color: {TEXTE};
        border: 1px solid #cfd9cb;
        border-radius: 9px;
    }}
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------- Connexion à l'API ----------

@st.cache_data(ttl=15)
def charger_personnes():
    response = api.get(
        f"{API_URL}/personnes/",
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


@st.cache_data(ttl=15)
def charger_presences(date_filtre):
    response = api.get(
        f"{API_URL}/presences/",
        params={"date_presence": date_filtre.isoformat()},
        timeout=10,
    )
    response.raise_for_status()
    donnees = response.json()
    return donnees.get("presences", [])


def fmt_heure(valeur):
    """Affiche une heure au format HH:MM:SS."""
    if valeur is None or pd.isna(valeur) or str(valeur).strip() in ("", "None"):
        return "—"

    texte = str(valeur).strip()

    try:
        if "T" in texte:
            return datetime.fromisoformat(
                texte.replace("Z", "+00:00")
            ).strftime("%H:%M:%S")

        return datetime.strptime(
            texte[:8], "%H:%M:%S"
        ).strftime("%H:%M:%S")
    except ValueError:
        return texte[:8]


def fmt_duree(minutes):
    """Convertit une durée en minutes en heures et minutes."""
    if minutes is None or pd.isna(minutes):
        return "—"

    minutes = int(minutes)

    if minutes <= 0:
        return "—"

    heures, reste = divmod(minutes, 60)

    if heures:
        return f"{heures} h {reste:02d} min"

    return f"{reste} min"


def statut_libelle(statut):
    statuts = {
        "a_l_heure": "🟢 À l'heure",
        "en_retard": "🟠 En retard",
        "absent": "🔴 Absent",
    }
    if statut is None or pd.isna(statut):
        return "—"
    return statuts.get(str(statut), str(statut).replace("_", " ").capitalize())


STATUTS = {
    "a_l_heure": "🟢 À l'heure",
    "en_retard": "🟠 En retard",
    "absent": "🔴 Absent",
}

# ---------- Chargement des données réelles ----------

try:
    personnes = charger_personnes()
    donnees_presences = charger_presences(date.today())

except requests.RequestException as erreur:
    st.error(
        "Impossible de récupérer les données de Cogniface. "
        "Vérifie que l'API FastAPI est démarrée."
    )
    with st.expander("Détails de l'erreur"):
        st.code(str(erreur))
    st.stop()

personnel = pd.DataFrame(personnes)
presences = pd.DataFrame(donnees_presences)

# Préparer les colonnes même si l'API ne renvoie aucune présence.
colonnes_presence = [
    "personne_id", "nom", "prenom", "matricule",
    "date_presence", "heure_arrivee", "retard_minutes",
    "statut_arrivee", "heure_sortie", "statut_sortie",
]

for colonne in colonnes_presence:
    if colonne not in presences.columns:
        presences[colonne] = pd.Series(dtype="object")

if personnel.empty:
    personnel = pd.DataFrame(
        columns=["id", "nom", "prenom", "matricule", "actif"]
    )

for colonne in ["nom", "prenom", "matricule"]:
    if colonne not in personnel.columns:
        personnel[colonne] = ""

if "actif" not in personnel.columns:
    personnel["actif"] = False

personnel["actif"] = personnel["actif"].fillna(False).astype(bool)

# Harmoniser les noms de colonnes reçus de l'API.
presences["retard_minutes"] = pd.to_numeric(
    presences["retard_minutes"], errors="coerce"
).fillna(0)

# ---------- Barre latérale ----------

with st.sidebar:
    st.markdown("## 👤 Cogniface")
    st.caption("Gestion intelligente des présences")
    st.divider()

    page = st.radio(
        "Navigation",
        [
            "📊  Vue d'ensemble",
            "📋  Présences",
            "📷  Scanner un visage",
            "👥  Personnel",
            "🆕  Nouvelle inscription",
        ],
        key="navigation_cogniface",
        label_visibility="collapsed",
    )

    st.divider()

    if st.button("🔄 Actualiser les données", width="stretch"):
        st.cache_data.clear()
        st.rerun()

    st.caption(f"Dernière mise à jour : {datetime.now():%H:%M:%S}")

# ---------- Calcul des indicateurs ----------

personnel_actif = personnel[personnel["actif"] == True]
actifs = len(personnel_actif)

presents = len(presences)

retards = int(
    (presences["statut_arrivee"].astype(str) == "en_retard").sum()
)

# Les personnes sans présence enregistrée ne sont pas nécessairement absentes.
sans_presence = max(actifs - presents, 0)

taux = round(presents / actifs * 100) if actifs else 0

# ---------- Préparation du tableau des présences ----------

def table_presences(df_source, recherche="", statuts=None):
    df = df_source.copy()

    if df.empty:
        return pd.DataFrame(
            columns=[
                "Employé", "Matricule", "Arrivée",
                "Retard", "Statut", "Sortie",
            ]
        )

    df["nom"] = df["nom"].fillna("").astype(str)
    df["prenom"] = df["prenom"].fillna("").astype(str)
    df["matricule"] = df["matricule"].fillna("").astype(str)

    df["Employé"] = (
        df["prenom"].str.strip() + " " + df["nom"].str.strip()
    ).str.strip()

    df["Arrivée"] = df["heure_arrivee"].apply(fmt_heure)
    df["Retard"] = df["retard_minutes"].apply(fmt_duree)
    df["Statut"] = df["statut_arrivee"].apply(statut_libelle)
    df["Sortie"] = df["heure_sortie"].apply(fmt_heure)

    if recherche:
        masque = (
            df["Employé"].str.contains(recherche, case=False, na=False)
            | df["matricule"].str.contains(recherche, case=False, na=False)
        )
        df = df[masque]

    if statuts:
        df = df[df["Statut"].isin(statuts)]

    return df[
        ["Employé", "matricule", "Arrivée", "Retard", "Statut", "Sortie"]
    ].rename(columns={"matricule": "Matricule"})


# ---------- Page : Vue d'ensemble ----------

if page.startswith("📊"):
    st.title("Vue d'ensemble")
    st.caption(f"Situation du {date.today():%d/%m/%Y}")

    k1, k2, k3, k4 = st.columns(4)

    k1.metric("Effectif actif", actifs)
    k2.metric("Présences enregistrées", presents)
    k3.metric("Retards", retards)
    k4.metric("Sans présence enregistrée", sans_presence)

    st.write("")
    st.markdown(f"**Taux de présence enregistré : {taux} %**")
    st.progress(taux / 100)

    st.caption(
        "Le nombre « Sans présence enregistrée » désigne les employés actifs "
        "pour lesquels aucune présence n'est enregistrée aujourd'hui. "
        "Il ne confirme pas à lui seul une absence."
    )

    st.subheader("Présences du jour")
    st.dataframe(
        table_presences(presences),
        width="stretch",
        hide_index=True,
    )

# ---------- Page : Présences ----------

elif page.startswith("📋"):
    st.title("Présences du jour")
    st.caption(f"Date : {date.today():%d/%m/%Y}")

    c1, c2 = st.columns([2, 2])

    recherche = c1.text_input(
        "Rechercher",
        placeholder="Nom, prénom ou matricule…",
    )

    statuts_disponibles = [
        STATUTS["a_l_heure"],
        STATUTS["en_retard"],
        "—",
    ]

    statuts = c2.multiselect(
        "Statut",
        statuts_disponibles,
        default=statuts_disponibles,
    )

    vue = table_presences(presences, recherche, statuts)

    st.dataframe(
        vue,
        width="stretch",
        hide_index=True,
    )

    st.download_button(
        "⬇️ Exporter en CSV",
        data=vue.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"presences_{date.today():%Y-%m-%d}.csv",
        mime="text/csv",
        width="stretch",
    )

# ---------- Page : Nouvelle inscription ----------

elif page.startswith("🆕"):
    st.title("Nouvelle inscription")
    st.caption("Créer une fiche et préparer l'enregistrement facial.")

    with st.form("form_nouvelle_inscription", clear_on_submit=False):
        nom = st.text_input("Nom *")
        prenom = st.text_input("Prénom *")
        matricule = st.text_input("Matricule *")
        consentement = st.checkbox(
            "Je confirme que la personne a été informée et consent "
            "à l'enregistrement de ses données biométriques."
        )
        valider = st.form_submit_button("Créer la fiche")

    if valider:
        if not all([nom.strip(), prenom.strip(), matricule.strip()]):
            st.warning("Remplissez le nom, le prénom et le matricule.")
        elif not consentement:
            st.warning("Le consentement explicite est requis.")
        else:
            try:
                reponse = api.post(
                    f"{API_URL}/personnes/",
                    json={
                        "nom": nom.strip(),
                        "prenom": prenom.strip(),
                        "matricule": matricule.strip(),
                    },
                    timeout=15,
                )
                reponse.raise_for_status()
                personne = reponse.json()
                st.session_state["nouvelle_inscription_personne"] = personne
                st.session_state["consentement_nouvelle_inscription"] = True
                st.success(
                    f"Fiche créée pour {personne.get('prenom', prenom)} "
                    f"{personne.get('nom', nom)}. Vous pouvez maintenant "
                    "capturer les photos ci-dessous."
                )
                st.cache_data.clear()
            except requests.RequestException as erreur:
                st.error("Impossible de créer la fiche.")
                reponse_erreur = getattr(erreur, "response", None)

                if reponse_erreur is not None:
                    try:
                        detail = reponse_erreur.json().get(
                            "detail", reponse_erreur.text
                        )
                    except ValueError:
                        detail = reponse_erreur.text

                    st.caption(f"Détail : {detail}")
                else:
                    st.caption(str(erreur))

    personne = st.session_state.get("nouvelle_inscription_personne")
    if personne and st.session_state.get("consentement_nouvelle_inscription"):
        st.divider()
        st.subheader("Captures faciales")
        st.info(
            "Préparez jusqu'à cinq photos. Chaque photo doit montrer "
            "exactement un visage. Aucune photo n'est envoyée à l'API "
            "avant le clic sur « Enregistrer les empreintes »."
        )

        afficher_captures(personne["id"])

# ---------- Page : Personnel ----------


elif page.startswith("📷"):
    import time

    st.title("Scanner un visage")
    st.caption(
        "Reconnaissance faciale et enregistrement automatique des présences."
    )

    # La caméra reste visible pendant toute la session.
    ctx = webrtc_streamer(
        key="cogniface_scanner",
        video_processor_factory=CognifaceVideoProcessor,
        media_stream_constraints={
            "video": {
                "width": {"ideal": 1280},
                "height": {"ideal": 720},
                "frameRate": {"ideal": 30, "max": 30},
            },
            "audio": False,
        },
        async_processing=True,
    )

    st.divider()
    st.subheader("Résultat de la reconnaissance")
    zone_resultat = st.container()

    MESSAGES_FINAUX = (
        "Présence enregistrée.",
        "Présence déjà enregistrée aujourd'hui.",
        "Erreur lors de l'enregistrement.",
        "Visage reconnu, mais présence à vérifier.",
    )
    DUREE_AFFICHAGE = 6.0

    @st.fragment(run_every="500ms")
    def afficher_resultat_scanner():
        processeur = ctx.video_processor

        if not ctx.state.playing or processeur is None:
            zone_resultat.info(
                "Cliquez sur START pour lancer le scanner."
            )
            return

        resultat = processeur.lire_resultat() or {}
        message = resultat.get("message", "Recherche d'un visage...")
        personne = resultat.get("personne") or {}

        signature = (
            message,
            personne.get("matricule"),
            str(resultat.get("heure")),
            str(resultat.get("statut")),
        )

        maintenant = time.monotonic()

        # Mémoriser le dernier résultat final pour ne pas le réafficher
        # indéfiniment à chaque actualisation.
        if message in MESSAGES_FINAUX:
            if st.session_state.get("scanner_signature") != signature:
                st.session_state["scanner_signature"] = signature
                st.session_state["scanner_affichage_jusqua"] = (
                    maintenant + DUREE_AFFICHAGE
                )

        affichage_jusqua = st.session_state.get(
            "scanner_affichage_jusqua", 0.0
        )

        with zone_resultat:
            if (
                message in MESSAGES_FINAUX
                and maintenant < affichage_jusqua
            ):
                nom = (
                    f"{personne.get('prenom', '')} "
                    f"{personne.get('nom', '')}"
                ).strip() or "Personne reconnue"

                if message == "Présence enregistrée.":
                    st.success(f"✅ Présence enregistrée : {nom}")
                elif "déjà enregistrée" in message.lower():
                    st.info(f"ℹ️ Présence déjà enregistrée : {nom}")
                else:
                    st.warning(message)

                col1, col2 = st.columns(2)
                col1.metric("Nom et prénom", nom)
                col2.metric(
                    "Matricule",
                    personne.get("matricule") or "—",
                )

                col3, col4 = st.columns(2)
                col3.metric(
                    "Heure d'arrivée",
                    str(resultat.get("heure") or "—"),
                )
                col4.metric(
                    "Statut",
                    str(resultat.get("statut") or "En vérification"),
                )
            else:
                st.info("🔎 Scanner actif : placez un seul visage devant la caméra.")
                if message not in MESSAGES_FINAUX:
                    st.caption(message)

    afficher_resultat_scanner()

else:
    st.title("Personnel enregistré")

    st.caption("Ajouter, modifier, rechercher et trier les fiches du personnel.")

    # Actualiser les données depuis l'API
    col_actualiser, col_compteur = st.columns([1, 3])
    if col_actualiser.button("🔄 Actualiser le personnel"):
        st.cache_data.clear()
        st.rerun()

    st.caption(f"{len(personnel)} personne(s) enregistrée(s)")


    st.divider()

    # Recherche et tri
    gauche, milieu, droite = st.columns([2, 1, 1])
    recherche_personnel = gauche.text_input(
        "🔎 Rechercher",
        placeholder="Nom, prénom ou matricule…",
        key="recherche_personnel",
    )
    champ_tri = milieu.selectbox(
        "Trier par",
        ["ID", "Nom", "Prénom", "Matricule", "Statut"],
        key="tri_personnel",
    )
    ordre_tri = droite.selectbox(
        "Ordre",
        ["Croissant", "Décroissant"],
        key="ordre_tri_personnel",
    )

    perso = personnel.rename(
        columns={
            "id": "ID",
            "nom": "Nom",
            "prenom": "Prénom",
            "matricule": "Matricule",
            "actif": "Actif",
        }
    ).copy()

    if recherche_personnel:
        masque = (
            perso["Nom"].astype(str).str.contains(
                recherche_personnel, case=False, na=False
            )
            | perso["Prénom"].astype(str).str.contains(
                recherche_personnel, case=False, na=False
            )
            | perso["Matricule"].astype(str).str.contains(
                recherche_personnel, case=False, na=False
            )
        )
        perso = perso[masque]

    perso["Statut"] = perso["Actif"].map(
        {True: "Actif", False: "Inactif"}
    )

    colonne_tri = {"Statut": "Statut"}.get(champ_tri, champ_tri)
    perso = perso.sort_values(
        by=colonne_tri,
        ascending=(ordre_tri == "Croissant"),
        na_position="last",
        kind="stable",
    )

    st.caption(f"{len(perso)} employé(s) affiché(s)")

    if perso.empty:
        st.info("Aucun employé ne correspond à la recherche.")
    else:
        for _, ligne in perso.iterrows():
            identifiant = int(ligne["ID"])
            gauche, droite = st.columns([2, 5], vertical_alignment="center")

            with gauche:
                try:
                    reponse_photo = api.get(
                        f"{API_URL}/personnes/{identifiant}/photo",
                        timeout=5,
                    )
                    if reponse_photo.status_code == 200:
                        photo_base64 = base64.b64encode(reponse_photo.content).decode("utf-8")
                        st.markdown(
                            f"""
                            <style>
                            .photo-cogniface {{
                                width: 250px;
                                max-width: 100%;
                                height: auto;
                                border-radius: 8px;
                                cursor: zoom-in;
                                transition: transform 0.2s;
                            }}
                            .photo-cogniface:hover {{ opacity: 0.9; }}
                            .photo-modal-cogniface {{
                                display: none;
                                position: fixed;
                                z-index: 999999;
                                inset: 0;
                                background: rgba(0, 0, 0, 0.85);
                                align-items: center;
                                justify-content: center;
                                cursor: zoom-out;
                            }}
                            .photo-modal-cogniface:target {{
                                display: flex;
                            }}
                            .photo-modal-cogniface img {{
                                max-width: 90vw;
                                max-height: 90vh;
                                object-fit: contain;
                                border-radius: 10px;
                                cursor: default;
                            }}
                            </style>
                            <a href="#photo-grande-{identifiant}">
                                <img class="photo-cogniface"
                                     src="data:image/jpeg;base64,{photo_base64}"
                                     alt="Photo de {html.escape(str(ligne['Prénom']) + ' ' + str(ligne['Nom']))}">
                            </a>
                            <a class="photo-modal-cogniface"
                               id="photo-grande-{identifiant}"
                               href="#"
                               aria-label="Fermer la photo agrandie">
                                <img src="data:image/jpeg;base64,{photo_base64}"
                                     alt="Photo agrandie">
                            </a>
                            """,
                            unsafe_allow_html=True,
                        )
                    else:
                        st.caption("Photo non disponible")
                except requests.RequestException:
                    st.caption("Photo indisponible")

            with droite:
                st.markdown(f"**{ligne['Prénom']} {ligne['Nom']}**")
                st.caption(f"Matricule : {ligne['Matricule']} · ID : {identifiant}")
                statut = "🟢 Actif" if ligne["Actif"] else "⚪ Inactif"
                st.write(statut)
            st.divider()


    # Une inscription interrompue doit pouvoir être reprise plus tard
    st.subheader("📸 Enregistrer un visage")
    fiches_actives = {
        f'{ligne["prenom"]} {ligne["nom"]} ({ligne["matricule"]})': int(ligne["id"])
        for _, ligne in personnel[personnel["actif"]].iterrows()
    }
    choix_visage = st.selectbox(
        "Choisir une personne active",
        options=list(fiches_actives),
        index=None,
        placeholder="Nom ou matricule…",
        key="personne_visage",
    )
    if choix_visage and st.checkbox(
        "Je confirme que la personne a été informée et consent "
        "à l'enregistrement de ses données biométriques.",
        key=f"consentement_{fiches_actives[choix_visage]}",
    ):
        afficher_captures(fiches_actives[choix_visage])

    # Activer ou désactiver une personne sans supprimer son historique
    st.divider()
    st.subheader("🔐 Statut du personnel")

    if personnel.empty:
        st.info("Aucune personne enregistrée.")
    else:
        options_statut = {
            f'{int(ligne["id"])} — {ligne["prenom"]} {ligne["nom"]} ({ligne["matricule"]})':
            int(ligne["id"])
            for _, ligne in personnel.iterrows()
        }

        choix_statut = st.selectbox(
            "Choisir une personne pour changer son statut",
            options=list(options_statut.keys()),
            key="personne_statut",
        )
        id_statut = options_statut[choix_statut]
        ligne_statut = personnel[
            personnel["id"].astype(int) == id_statut
        ].iloc[0]
        est_actif = bool(ligne_statut["actif"])

        st.write(
            f"Statut actuel : **{'Actif' if est_actif else 'Inactif'}**"
        )

        libelle_action = "Désactiver cette personne" if est_actif else "Activer cette personne"
        if st.button(libelle_action, key="bouton_changer_statut"):
            try:
                reponse = api.patch(
                    f"{API_URL}/personnes/{id_statut}/statut",
                    timeout=10,
                )
                reponse.raise_for_status()
                nouveau_statut = reponse.json().get("actif")
                st.success(
                    "Personne activée." if nouveau_statut
                    else "Personne désactivée. Son historique est conservé."
                )
                st.cache_data.clear()
                st.rerun()
            except requests.RequestException as erreur:
                st.error("Impossible de changer le statut.")
                st.caption(str(erreur))

    # SUPPRESSION_DEFINITIVE_PERSONNEL
    st.divider()
    st.subheader("🗑️ Supprimer définitivement une personne")
    st.warning(
        "Cette action supprime la fiche et ses empreintes faciales. "
        "L'historique des présences et des absences est conservé."
    )

    if personnel.empty:
        st.info("Aucune personne à supprimer.")
    else:
        options_suppression = {
            f'{int(ligne["id"])} — {ligne["prenom"]} '
            f'{ligne["nom"]} ({ligne["matricule"]})': int(ligne["id"])
            for _, ligne in personnel.iterrows()
        }

        with st.form("form_suppression_personne"):
            libelle_suppression = st.selectbox(
                "Sélectionner la personne à supprimer",
                options=list(options_suppression.keys()),
                key="personne_a_supprimer",
            )
            confirmer_suppression = st.checkbox(
                "Je confirme la suppression définitive de cette fiche.",
                key="confirmation_suppression_personne",
            )
            lancer_suppression = st.form_submit_button(
                "🗑️ Supprimer définitivement"
            )

        if lancer_suppression:
            if not confirmer_suppression:
                st.warning("Coche la confirmation avant de continuer.")
            else:
                id_a_supprimer = options_suppression[libelle_suppression]
                try:
                    reponse = api.delete(
                        f"{API_URL}/personnes/{id_a_supprimer}",
                        timeout=30,
                    )
                    reponse.raise_for_status()
                    st.success(
                        "Fiche supprimée. L'historique est conservé."
                    )
                    charger_personnes.clear()
                    charger_presences.clear()
                    st.rerun()
                except requests.RequestException as erreur:
                    st.error("La suppression n'a pas pu être confirmée.")
                    try:
                        detail = erreur.response.json().get(
                            "detail", "Erreur renvoyée par l'API."
                        ) if erreur.response is not None else str(erreur)
                    except ValueError:
                        detail = erreur.response.text
                    st.caption(str(detail))

    # Modifier une fiche existante
    st.divider()
    st.subheader("✏️ Modifier une fiche")

    if personnel.empty:
        st.info("Aucune personne à modifier pour le moment.")
    else:
        options_personnes = {
            f'{int(ligne["id"])} — {ligne["prenom"]} {ligne["nom"]} ({ligne["matricule"]})':
            int(ligne["id"])
            for _, ligne in personnel.iterrows()
        }

        choix = st.selectbox(
            "Choisir la personne",
            options=list(options_personnes.keys()),
            key="personne_a_modifier",
        )
        personne_id = options_personnes[choix]
        personne_selectionnee = personnel[
            personnel["id"].astype(int) == personne_id
        ].iloc[0]

        with st.form("form_modifier_personne"):
            nom_modifie = st.text_input(
                "Nom",
                value=str(personne_selectionnee["nom"]),
            )
            prenom_modifie = st.text_input(
                "Prénom",
                value=str(personne_selectionnee["prenom"]),
            )
            matricule_modifie = st.text_input(
                "Matricule",
                value=str(personne_selectionnee["matricule"]),
            )
            enregistrer_modification = st.form_submit_button(
                "💾 Enregistrer les modifications"
            )

        if enregistrer_modification:
            donnees_modifiees = {
                "nom": nom_modifie.strip(),
                "prenom": prenom_modifie.strip(),
                "matricule": matricule_modifie.strip(),
            }

            if not all(donnees_modifiees.values()):
                st.warning("Les trois champs sont obligatoires.")
            else:
                try:
                    reponse = api.put(
                        f"{API_URL}/personnes/{personne_id}",
                        json=donnees_modifiees,
                        timeout=10,
                    )
                    reponse.raise_for_status()
                    st.success("Fiche modifiée avec succès.")
                    st.cache_data.clear()
                    st.rerun()
                except requests.RequestException as erreur:
                    st.error("Impossible de modifier cette fiche.")
                    st.caption(
                        detail_erreur(erreur.response)
                        if erreur.response is not None else str(erreur)
                    )
