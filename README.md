# Cogniface : présences par reconnaissance faciale

Une caméra filme l'arrivée, Cogniface identifie la personne et enregistre son
heure d'arrivée, à l'heure ou en retard. Tout fonctionne en local.

**Python · InsightFace · FAISS · FastAPI · PostgreSQL · Streamlit**

## Résultats mesurés

Question posée : avec 5 photos par employé, combien sont reconnus, et combien
d'inconnus passent à tort ? Mesure sur LFW (13 233 photos publiques,
5 749 personnes), sur 155 inscrits et 2 718 inconnus qui n'ont pas servi à
choisir le seuil.

| Au seuil 0,45 | Résultat | Intervalle à 95 % |
|---|---|---|
| Employés reconnus | **99,65 %** (863 / 866) | 98,99 – 99,88 % |
| Employés confondus avec un autre | **0** / 866 | 0 – 0,44 % |
| Inconnus acceptés à tort | **0,07 %** (2 / 2 718) | 0,02 – 0,27 % |

![Erreurs selon le seuil](rapports/seuil.png)

**Pourquoi 0,45 ?** La calibration donne 0,36 comme plus petit seuil laissant
passer au plus 1 inconnu sur 1 000. Sur la moitié test, 0,36 en laisse passer
4 et 0,45 seulement 2, pour le même nombre d'employés reconnus. Le seuil plus
strict ne coûte donc rien ici.

Les deux inconnus acceptés semblent être des erreurs d'étiquette de LFW
(« Jon Gruden » et « John Gruden » y sont deux personnes). Ils restent comptés.

## Comment ça marche

```
image → détection (InsightFace) → vecteur de 512 nombres
      → plus proche voisin (FAISS, similarité cosinus)
      → score ≥ 0,45 ? → présence dans PostgreSQL
```

- `IndexFlatIP` fait une recherche exacte, sans approximation.
- Une seule présence par personne et par jour, garantie par la base.
- Seuls 2 des 5 modèles de `buffalo_l` sont chargés : 33 ms par image au lieu
  de 156 ms (Intel i7-10700K, sans carte graphique).

| Dossier | Rôle |
|---|---|
| `app/` | API, recherche de visages, règles de présence |
| `dashboard/` | Tableau de bord, inscription, scanner |
| `evaluation/` | Mesure de la reconnaissance et calibration du seuil |
| `sql/schema.sql` | Structure de la base |
| `tests/` | Parcours complet sur une base jetable |

## Installation

Python 3.11 et PostgreSQL sont nécessaires.

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # puis remplir le mot de passe et la clé d'API
psql -d cogniface -f sql/schema.sql   # base neuve uniquement
```

`DB_USER` doit avoir les droits de lecture et d'écriture sur les tables.

## Utilisation

Depuis la racine du projet, dans deux terminaux :

```bash
.venv/bin/python -m uvicorn app.main:app
.venv/bin/python -m streamlit run dashboard/cogniface_dashboard.py
```

Tableau de bord : http://localhost:8501. Documentation de l'API :
http://localhost:8000/docs (bouton « Authorize », avec la clé du `.env`).

```bash
.venv/bin/python -m pytest tests                  # tests
.venv/bin/python -m evaluation.evaluer            # LFW, dans data/evaluation/lfw
.venv/bin/python -m evaluation.evaluer mon/dossier   # un sous-dossier de .jpg par personne
```

LFW se télécharge à https://ndownloader.figshare.com/files/5976018.

## Données personnelles

- Le consentement est demandé avant chaque inscription, mais pas encore
  conservé en base.
- Toutes les routes de données exigent une clé d'API, et le tableau de bord
  n'est ouvert que sur l'ordinateur local. Il n'a pas de mot de passe.
- Supprimer une personne efface ses empreintes et sa photo. Si elle a un
  historique, son nom et son matricule sont remplacés par une fiche anonyme.

## Limites

- **Pas de détection de fraude** : une photo ou un écran montré à la caméra
  peut être accepté. À traiter avant un usage sans surveillance.
- **LFW n'est pas votre entreprise** : ce sont surtout des célébrités
  occidentales. Les systèmes de reconnaissance peuvent se tromper plus souvent
  sur d'autres populations : refaire la mesure sur des volontaires du site.
- Le risque de confondre un inconnu augmente avec le nombre d'inscrits ; il est
  mesuré ici pour 155.
- Les départs et les absences ont leur place en base mais ne sont pas saisis.
- **Licence** : les modèles `buffalo_l` sont réservés à la recherche non
  commerciale. Une vente demande une licence InsightFace ou un autre modèle.
