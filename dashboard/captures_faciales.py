import requests
import streamlit as st

from client import API_URL, api, detail_erreur

NB_PHOTOS = 5


def enregistrer_empreintes(personne_id, etat):
    """Envoie les photos en attente ; celles refusées restent à remplacer."""
    etat["erreurs"] = {}
    for numero, contenu in list(etat["photos"].items()):
        try:
            reponse = api.post(
                f"{API_URL}/personnes/{personne_id}/visage",
                files={"image": (f"visage_{numero}.jpg", contenu, "image/jpeg")},
                timeout=60,
            )
        except requests.RequestException:
            etat["erreurs"][numero] = "L'API ne répond pas."
            continue
        if reponse.ok:
            del etat["photos"][numero]
            etat["envoyees"].add(numero)
        else:
            etat["erreurs"][numero] = detail_erreur(reponse)


def afficher_captures(personne_id):
    etat = st.session_state.setdefault(
        f"captures_{personne_id}",
        {"photos": {}, "envoyees": set(), "erreurs": {}, "version": 0},
    )
    photos, envoyees = etat["photos"], etat["envoyees"]

    if len(envoyees) == NB_PHOTOS:
        st.success("Inscription faciale terminée : les cinq photos sont enregistrées.")
        return

    st.subheader("📸 Photos du visage")
    pretes = len(photos) + len(envoyees)
    st.progress(pretes / NB_PHOTOS, text=f"{pretes}/{NB_PHOTOS} photos prêtes")

    for numero, colonne in enumerate(st.columns(NB_PHOTOS), start=1):
        with colonne:
            st.markdown(f"**Photo {numero}**")
            if numero in envoyees:
                st.success("Enregistrée")
            elif numero in photos:
                st.image(photos[numero], width="stretch")
                if numero in etat["erreurs"]:
                    st.error(etat["erreurs"][numero])
                if st.button("Supprimer", key=f"supprimer_{personne_id}_{numero}"):
                    del photos[numero]
                    etat["erreurs"].pop(numero, None)
                    st.rerun()
            else:
                st.info("Emplacement vide")

    libres = [
        n for n in range(1, NB_PHOTOS + 1) if n not in photos and n not in envoyees
    ]
    if libres:
        st.markdown(f"### Capturer la photo {libres[0]}")
        image = st.camera_input(
            "Prendre une photo",
            key=f"camera_{personne_id}_{etat['version']}",
        )
        if st.button("Valider cette photo", key=f"valider_{personne_id}"):
            if image is None:
                st.warning("Prends d'abord une photo.")
            else:
                photos[libres[0]] = image.getvalue()
                etat["version"] += 1
                st.rerun()

    if st.button(
        "Enregistrer les empreintes",
        key=f"enregistrer_{personne_id}",
        type="primary",
        disabled=bool(libres),
    ):
        with st.spinner("Analyse des photos…"):
            enregistrer_empreintes(personne_id, etat)
        st.rerun()
