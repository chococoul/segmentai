"""Smoke test prédiction : charge le bundle sauvegardé, sans réentraînement.

Usage, depuis `backend/` : .venv\\Scripts\\python.exe -m lab.churn.smoke_churn [organisation ...]
"""

import time

from . import churn_ai


COMPTES_DEFAUT = ("minusma", "welthungerhilfe", "imc")


def main():
    demarrage = time.time()
    bundle = churn_ai.load_model()
    print(f"modèle chargé en {time.time() - demarrage:.1f} s "
          f"(entraîné le {bundle['metriques']['entraine_le']})")

    cibles = sys_argv_cibles()

    for org in cibles:
        features = churn_ai.features_du_compte(org)
        if features is None:
            print(f"\n--- {org} : introuvable ---")
            continue

        debut = time.time()
        prediction = churn_ai.predire_churn(features, bundle)
        duree = time.time() - debut

        print(f"\n--- {org} ({duree:.2f} s) ---")
        print(f"churn : {prediction['probabilite']} % "
              f"(médian : {prediction['probabilite_compte_median']} %) | "
              f"confiance : {prediction['confiance']} % "
              f"({prediction['niveau_confiance']})")
        for facteur in prediction["facteurs"][:5]:
            sens = "+" if facteur["contribution"] >= 0 else "-"
            print(f"  {facteur['libelle']:<46} {facteur['valeur']:>16}  "
                  f"{sens}{abs(facteur['contribution']):.1f} pts")

        somme = sum(f["contribution"] for f in prediction["facteurs"])
        ecart = (
            prediction["probabilite"] - prediction["probabilite_compte_median"]
        )
        print(f"  additivité : {somme:+.1f} vs {ecart:+d} pts")


def sys_argv_cibles():
    import sys

    if len(sys.argv) > 1:
        return sys.argv[1:]
    return COMPTES_DEFAUT


if __name__ == "__main__":
    main()
