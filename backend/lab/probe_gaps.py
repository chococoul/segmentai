"""Sonde 2 : distribution des lacunes et volumétrie d'un modèle supervisé réel."""

import pandas as pd

from sqlalchemy import text

from app.database import engine


def main():
    gaps = pd.read_sql(
        text(
            """
            WITH seq AS (
                SELECT
                    lower(trim(nom_entreprise)) AS cle,
                    date_publication_date AS jour,
                    lag(date_publication_date) OVER (
                        PARTITION BY lower(trim(nom_entreprise))
                        ORDER BY date_publication_date
                    ) AS precedent
                FROM publications_archive
                WHERE date_publication_date IS NOT NULL
            )
            SELECT cle, jour, precedent,
                   (jour - precedent) AS gap
            FROM seq
            WHERE precedent IS NOT NULL
            """
        ),
        engine,
    )

    print("gaps total :", len(gaps))
    print("\nrepartition des gaps :")
    bins = [1, 7, 30, 90, 180, 365, 730, 100000]
    labels = ["1-7j", "8-30j", "31-90j", "91-180j", "181-365j", "366-730j", ">730j"]
    cut = pd.cut(gaps["gap"], bins=bins, labels=labels, right=True)
    print(cut.value_counts().sort_index().to_string())

    # Volumétrie du modèle "landmarking" : un snapshot tous les 30 jours
    # de silence, étiqueté 1 si la lacune atteint 180 jours.
    rows = []
    for cle, groupe in gaps.groupby("cle"):
        for _, g in groupe.iterrows():
            fin = int(g["gap"])
            cible = 1 if fin >= 180 else 0
            for jour in range(30, min(fin, 180) + 1, 30):
                rows.append((cle, jour, cible))
            if fin < 30:
                rows.append((cle, max(fin, 1), cible))

    snap = pd.DataFrame(rows, columns=["cle", "jours_silence", "churn"])
    print("\nsnapshots generes :", len(snap))
    print("repartition du label :")
    print(snap["churn"].value_counts().to_string())
    print("\nsnapshots par tranche de silence :")
    print(
        pd.cut(
            snap["jours_silence"],
            bins=[0, 30, 60, 90, 120, 150, 180],
        )
        .value_counts()
        .sort_index()
        .to_string()
    )

    # Disponibilite sklearn / joblib
    try:
        import sklearn
        import joblib

        print("\nsklearn :", sklearn.__version__, "| joblib :", joblib.__version__)
    except Exception as exc:  # noqa: BLE001
        print("\nML indisponible :", exc)


if __name__ == "__main__":
    main()
