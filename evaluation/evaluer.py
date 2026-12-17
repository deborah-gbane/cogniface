"""
Mesure la reconnaissance en conditions de pointage et calibre le seuil.

Question posée : avec 5 photos par employé inscrit, quel seuil laisse passer
au plus 1 inconnu sur 1000, et combien d'employés sont alors reconnus ?

Usage : python -m evaluation.evaluer [dossier]
Le dossier contient un sous-dossier d'images par personne (format LFW).
"""
import json
import sys
from pathlib import Path

import cv2
import matplotlib
import numpy as np

from app.face_embedding import app as face_app
from app.face_search import SEUIL_RECONNAISSANCE, FaceSearch

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


RACINE = Path(__file__).resolve().parents[1]
RAPPORTS = RACINE / "rapports"

PHOTOS_INSCRIPTION = 5  # comme dashboard/captures_faciales.py
TESTS_MAX = 10          # évite qu'une personne très photographiée domine
CIBLE_INCONNUS = 0.001
SEUILS = np.round(np.arange(0.10, 0.71, 0.01), 2)


def extraire(dossier):
    """Calcule un embedding par image, avec un cache à côté du dossier."""
    cache = dossier.parent / f"{dossier.name}_embeddings.npz"
    if cache.exists():
        d = np.load(cache)
        return d["noms"], d["vecteurs"], int(d["sans_visage"])

    noms, vecteurs, sans_visage = [], [], 0
    for chemin in sorted(dossier.glob("*/*.jpg")):
        image = cv2.imread(str(chemin))
        visages = face_app.get(image) if image is not None else []
        if not visages:
            sans_visage += 1
            continue
        # Dans LFW, le nom désigne la personne au centre de l'image.
        centre = np.array(image.shape[1::-1]) / 2
        visage = min(
            visages,
            key=lambda v: np.linalg.norm((v.bbox[:2] + v.bbox[2:]) / 2 - centre),
        )
        noms.append(chemin.parent.name)
        vecteurs.append(visage.embedding)
        if len(noms) % 1000 == 0:
            print(f"{len(noms)} images traitées", flush=True)

    noms, vecteurs = np.array(noms), np.array(vecteurs)
    np.savez(cache, noms=noms, vecteurs=vecteurs, sans_visage=sans_visage)
    return noms, vecteurs, sans_visage


def separer(noms, graine=0):
    """
    Coupe les personnes en deux moitiés sans recouvrement : une pour choisir
    le seuil, l'autre pour mesurer. Renvoie [(inscrits, inconnus), ...].
    """
    hasard = np.random.default_rng(graine)
    inscrits, inconnus = {}, []
    for nom in np.unique(noms):
        indices = hasard.permutation(np.flatnonzero(noms == nom))
        if len(indices) > PHOTOS_INSCRIPTION:
            inscrits[nom] = indices[:PHOTOS_INSCRIPTION + TESTS_MAX]
        else:
            inconnus.append(indices[0])

    cles = hasard.permutation(list(inscrits))
    inconnus = hasard.permutation(inconnus)
    return [
        ({c: inscrits[c] for c in cles[i::2]}, inconnus[i::2]) for i in (0, 1)
    ]


def simuler(noms, vecteurs, inscrits, inconnus):
    """Passe chaque visage dans le moteur de l'application."""
    moteur = FaceSearch()
    for nom, indices in inscrits.items():
        for i in indices[:PHOTOS_INSCRIPTION]:
            moteur.ajouter_visage(vecteurs[i], nom)

    tests = [i for ind in inscrits.values() for i in ind[PHOTOS_INSCRIPTION:]]
    trouves = [moteur.rechercher(vecteurs[i], seuil=-1) for i in tests]
    return {
        "bon": np.array([nom == noms[i] for (nom, _), i in zip(trouves, tests)]),
        "score": np.array([score for _, score in trouves]),
        "inconnu": np.array(
            [moteur.rechercher(vecteurs[i], seuil=-1)[1] for i in inconnus]
        ),
        "inscrits": len(inscrits),
    }


def wilson(succes, total):
    """Intervalle de confiance à 95 % d'une proportion."""
    z, p = 1.96, succes / total
    centre = p + z**2 / (2 * total)
    marge = z * np.sqrt(p * (1 - p) / total + z**2 / (4 * total**2))
    d = 1 + z**2 / total
    return [max(0.0, (centre - marge) / d), min(1.0, (centre + marge) / d)]


def mesurer(r, seuil):
    accepte = r["score"] >= seuil

    def taux(masque):
        n, total = int(masque.sum()), len(masque)
        return {
            "n": n,
            "total": total,
            "taux": round(n / total, 5),
            "ic95": [round(float(v), 5) for v in wilson(n, total)],
        }

    return {
        "seuil": float(seuil),
        "employes_reconnus": taux(accepte & r["bon"]),
        "employes_refuses": taux(~accepte),
        "employes_confondus": taux(accepte & ~r["bon"]),
        "inconnus_acceptes": taux(r["inconnu"] >= seuil),
    }


def calibrer(r):
    """Plus petit seuil qui respecte la cible d'inconnus acceptés."""
    for seuil in SEUILS:
        if (r["inconnu"] >= seuil).mean() <= CIBLE_INCONNUS:
            return float(seuil)
    raise SystemExit("Aucun seuil ne respecte la cible : données à vérifier.")


def tracer(r, seuil_calibre, chemin):
    encre, discret = "#191919", "#666666"
    series = [
        ("Employés refusés", "#257de0",
         [100 * (r["score"] < s).mean() for s in SEUILS]),
        ("Inconnus acceptés", "#f47230",
         [100 * (r["inconnu"] >= s).mean() for s in SEUILS]),
    ]
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=160)
    for nom, couleur, valeurs in series:
        ax.plot(SEUILS, valeurs, color=couleur, lw=2, label=nom)
    ax.axvline(SEUIL_RECONNAISSANCE, color=discret, lw=1)
    ax.text(
        SEUIL_RECONNAISSANCE + 0.006, 19,
        f"Seuil de l'application : {SEUIL_RECONNAISSANCE:.2f}".replace(".", ","),
        color=encre, va="top",
    )
    if round(seuil_calibre, 2) != round(SEUIL_RECONNAISSANCE, 2):
        ax.axvline(seuil_calibre, color=discret, lw=1, ls=":")
        ax.text(
            seuil_calibre - 0.006, 19,
            f"Cible atteinte : {seuil_calibre:.2f}".replace(".", ","),
            color=encre, va="top", ha="right",
        )
    ax.set(ylim=(0, 20), xlim=(SEUILS[0], SEUILS[-1]),
           xlabel="Seuil de similarité cosinus", ylabel="Taux d'erreur (%)")
    ax.set_title("Les deux erreurs possibles selon le seuil (moitié test)",
                 loc="left", color=encre, fontsize=12)
    ax.tick_params(colors=discret)
    ax.xaxis.label.set_color(discret)
    ax.yaxis.label.set_color(discret)
    ax.grid(axis="y", color="#e7e7e7", lw=0.8)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#c2c2c2")
    ax.legend(frameon=False, loc="center", bbox_to_anchor=(0.72, 0.45), labelcolor=encre)
    fig.tight_layout()
    fig.savefig(chemin)


def main():
    dossier = Path(
        sys.argv[1] if len(sys.argv) > 1 else RACINE / "data/evaluation/lfw"
    ).resolve()
    noms, vecteurs, sans_visage = extraire(dossier)
    calibration, test = (
        simuler(noms, vecteurs, *moitie) for moitie in separer(noms)
    )
    seuil = calibrer(calibration)

    rapport = {
        "jeu": dossier.name,
        "images": len(noms) + sans_visage,
        "images_sans_visage_detecte": sans_visage,
        "personnes": len(np.unique(noms)),
        "inscrits_test": test["inscrits"],
        "cible_inconnus_acceptes": CIBLE_INCONNUS,
        "seuil_calibre": seuil,
        "seuil_application": SEUIL_RECONNAISSANCE,
        "test_au_seuil_calibre": mesurer(test, seuil),
        "test_au_seuil_application": mesurer(test, SEUIL_RECONNAISSANCE),
        "plus_haut_score_inconnus": sorted(
            (round(float(s), 3) for s in test["inconnu"]), reverse=True
        )[:5],
    }
    RAPPORTS.mkdir(exist_ok=True)
    texte = json.dumps(rapport, ensure_ascii=False, indent=2)
    (RAPPORTS / "evaluation.json").write_text(texte + "\n")
    tracer(test, seuil, RAPPORTS / "seuil.png")
    print(texte)


if __name__ == "__main__":
    main()
