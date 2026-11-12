"""Sonde : quelles données réelles sont disponibles pour un modèle de churn ?"""

import pandas as pd

from sqlalchemy import text

from app.database import engine


def show(label, query, params=None):
    df = pd.read_sql(text(query), engine, params=params or {})
    print(f"\n=== {label} ===")
    print(df.to_string(index=False))


def main():
    show(
        "Volume publications archivees",
        """
        SELECT count(*) AS publications,
               count(DISTINCT lower(trim(nom_entreprise))) AS organisations,
               min(date_publication_date) AS premiere,
               max(date_publication_date) AS derniere
        FROM publications_archive
        WHERE date_publication_date IS NOT NULL
        """,
    )

    show(
        "Organisations avec >= 3 publications (base analytique)",
        """
        SELECT count(*) AS organisations
        FROM (
            SELECT lower(trim(nom_entreprise)) AS cle
            FROM publications_archive
            WHERE date_publication_date IS NOT NULL
            GROUP BY 1
            HAVING count(*) >= 3
        ) t
        """,
    )

    show(
        "Densite des lacunes (gaps) entre publications",
        """
        WITH g AS (
            SELECT
                lower(trim(nom_entreprise)) AS cle,
                date_publication_date - lag(date_publication_date) OVER (
                    PARTITION BY lower(trim(nom_entreprise))
                    ORDER BY date_publication_date
                ) AS gap_jours
            FROM publications_archive
            WHERE date_publication_date IS NOT NULL
        )
        SELECT
            count(*) FILTER (WHERE gap_jours IS NOT NULL) AS gaps_total,
            count(*) FILTER (WHERE gap_jours >= 180) AS gaps_180_plus,
            count(*) FILTER (WHERE gap_jours >= 365) AS gaps_365_plus,
            percentile_cont(0.5) WITHIN GROUP (
                ORDER BY gap_jours
            ) FILTER (WHERE gap_jours IS NOT NULL) AS gap_median
        FROM g
        """,
    )

    show(
        "Donnees CRM disponibles (labels potentiels)",
        """
        SELECT
            (SELECT count(*) FROM client_reactivation_history) AS actions,
            (SELECT count(DISTINCT result) FROM client_reactivation_history) AS resultats_distincts,
            (SELECT count(*) FROM client_notes) AS notes,
            (SELECT count(*) FROM client_campaigns) AS campagnes,
            (SELECT count(*) FROM client_loss_history) AS pertes
        """,
    )

    show(
        "Repartition des resultats d actions",
        """
        SELECT result, count(*) AS n
        FROM client_reactivation_history
        GROUP BY result
        ORDER BY n DESC
        """,
    )

    show(
        "Vue realtime : colonnes",
        "SELECT * FROM client_interactions_realtime LIMIT 1",
    )

    # Test de chargement du modele existant
    try:
        import joblib

        model = joblib.load("churn_model.pkl")
        print("\n=== Modele existant ===")
        print("type:", type(model).__name__)
        print("features:", list(getattr(model, "feature_names_in_", [])))
        print("classes:", list(getattr(model, "classes_", [])))
    except Exception as exc:  # noqa: BLE001
        print("\n modele injoignable :", exc)


if __name__ == "__main__":
    main()
