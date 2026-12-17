"""
Parcours complet sur une base PostgreSQL jetable et un dossier temporaire :
la vraie base et les vraies empreintes ne sont jamais touchées.
"""
import glob
import os
import shutil
import socket
import subprocess
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import pytest
from skimage import data as images_libres


RACINE = Path(__file__).resolve().parents[1]
CLE = "cle-de-test-suffisamment-longue"


@pytest.fixture(scope="session")
def api(tmp_path_factory):
    initdb = shutil.which("initdb") or next(
        iter(glob.glob("/Library/PostgreSQL/*/bin/initdb")), None
    )
    if initdb is None:
        pytest.skip("PostgreSQL (initdb) est nécessaire pour ces tests.")
    bin_pg = Path(initdb).parent
    base = tmp_path_factory.mktemp("pg")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = str(s.getsockname()[1])

    def lancer(*commande):
        subprocess.run(commande, check=True, stdout=subprocess.DEVNULL)

    lancer(initdb, "-D", base / "db", "-U", "test", "-A", "trust", "-E", "UTF8")
    lancer(bin_pg / "pg_ctl", "-D", base / "db", "-w", "-l", base / "log",
           "-o", f"-p {port} -c listen_addresses=127.0.0.1 -c unix_socket_directories=",
           "start")
    try:
        lancer(bin_pg / "psql", "-h", "127.0.0.1", "-p", port, "-U", "test",
               "-d", "postgres", "-v", "ON_ERROR_STOP=1",
               "-f", RACINE / "sql/schema.sql")
        # Défini avant l'import : load_dotenv ne remplace pas ces valeurs.
        os.environ.update(
            DB_HOST="127.0.0.1", DB_PORT=port, DB_NAME="postgres",
            DB_USER="test", DB_PASSWORD="test", COGNIFACE_API_KEY=CLE,
        )
        from fastapi.testclient import TestClient

        from app.database import engine
        from app.main import app
        from app.routes import personnes

        assert str(engine.url.port) == port
        personnes.RACINE = tmp_path_factory.mktemp("donnees")
        client = TestClient(app, headers={"X-API-Key": CLE})
        client.racine = personnes.RACINE
        yield client
        engine.dispose()
    finally:
        lancer(bin_pg / "pg_ctl", "-D", base / "db", "-m", "immediate", "stop")


def jpeg(image):
    return {"image": ("v.jpg", cv2.imencode(".jpg", image)[1].tobytes(), "image/jpeg")}


@pytest.fixture(scope="session")
def visage():
    """Portrait NASA du domaine public fourni par scikit-image."""
    return images_libres.astronaut()[:, :, ::-1].copy()


@pytest.fixture(scope="session")
def groupe():
    """Photo de groupe fournie avec InsightFace."""
    import insightface
    chemin = Path(insightface.__file__).parent / "data/images/t1.jpg"
    return cv2.imread(str(chemin))


def creer(api, matricule):
    r = api.post("/api/v1/personnes/",
                 json={"nom": "Test", "prenom": "Ada", "matricule": matricule})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def scanner(api, image):
    r = api.post("/api/v1/recognition/", files=jpeg(image))
    assert r.status_code == 200, r.text
    return r.json()


def test_cle_obligatoire(api):
    for cle in ("", "mauvaise", "é"):
        r = api.get("/api/v1/personnes/", headers={"X-API-Key": cle.encode()})
        assert r.status_code in (401, 403)
    assert api.get("/health").json()["status"] == "ok"


def test_validation(api):
    creer(api, "DOUBLE")
    corps = {"nom": "B", "prenom": "B", "matricule": "DOUBLE"}
    r = api.post("/api/v1/personnes/", json=corps)
    assert r.status_code == 409 and "INSERT" not in r.text
    assert api.post("/api/v1/personnes/", json={**corps, "nom": "  "}).status_code == 422
    faux = {"image": ("x.jpg", b"pas une image", "image/jpeg")}
    assert api.post("/api/v1/recognition/", files=faux).status_code == 400


def test_ponctualite(api):
    from app.attendance import enregistrer_arrivee

    pid = creer(api, "HEURE")
    cas = [(1, 8, 55, "a_l_heure", 0), (2, 9, 5, "a_l_heure", 5), (3, 9, 6, "en_retard", 6)]
    for jour, h, m, statut, retard in cas:
        r = enregistrer_arrivee(pid, datetime(2026, 12, jour, h, m))
        assert (r["statut_arrivee"], r["retard_minutes"]) == (statut, retard)
    # Deuxième passage : la première heure est gardée.
    r = enregistrer_arrivee(pid, datetime(2026, 12, 3, 12, 0))
    assert not r["nouvelle_presence"] and r["heure_arrivee"] == "09:06:00"
    with pytest.raises(ValueError):
        enregistrer_arrivee(999999)


def test_parcours_complet(api, visage, groupe):
    pid = creer(api, "PARCOURS")
    url = f"/api/v1/personnes/{pid}"

    assert scanner(api, visage)["message"] == "Visage non reconnu."
    assert api.post(f"{url}/visage", files=jpeg(groupe)).status_code == 400
    assert api.post(f"{url}/visage", files=jpeg(visage)).status_code == 200

    # Autre prise : miroir, plus sombre, plus petite.
    autre = cv2.resize((visage[:, ::-1] * 0.6).astype(np.uint8), None, fx=0.6, fy=0.6)
    r = scanner(api, autre)
    assert r["reconnu"] and r["personne_id"] == pid and r["presence_enregistree"]
    assert not scanner(api, autre)["presence_enregistree"]
    assert scanner(api, groupe)["message"] == "Plusieurs visages détectés."
    noir = np.zeros((300, 300, 3), np.uint8)
    assert scanner(api, noir)["message"] == "Aucun visage détecté."

    # Les autres visages restent inconnus.
    from app.recognition_service import reconnaitre_visage
    assert all(v["personne_id"] is None for v in reconnaitre_visage(groupe))

    # Le même visage ne peut pas servir à une deuxième fiche.
    double = creer(api, "INTRUS")
    r = api.post(f"/api/v1/personnes/{double}/visage", files=jpeg(visage))
    assert r.status_code == 409

    # Désactiver retire la personne de la reconnaissance, réactiver la remet.
    assert api.patch(f"{url}/statut").json()["actif"] is False
    assert not scanner(api, visage)["reconnu"]
    assert api.patch(f"{url}/statut").json()["actif"] is True
    assert scanner(api, visage)["reconnu"]

    # Supprimer efface identité, empreintes et photo, pas l'historique.
    assert list(api.racine.rglob("*.npy")) and list(api.racine.rglob("*.jpg"))
    assert api.delete(url).status_code == 200
    assert not list(api.racine.rglob("*.npy")) and not list(api.racine.rglob("*.jpg"))
    assert not scanner(api, visage)["reconnu"]
    assert pid not in [p["id"] for p in api.get("/api/v1/personnes/").json()]
    historique = api.get(f"/api/v1/presences/personne/{pid}").json()
    assert historique["total"] == 1 and historique["personne"]["nom"] == "Personne"

    # Sans historique, la fiche disparaît vraiment.
    assert api.delete(f"/api/v1/personnes/{double}").status_code == 200
    assert api.get(f"/api/v1/personnes/{double}").status_code == 404
