"""Sonde 5 : table publications active vs publications_archive."""

import pandas as pd

from sqlalchemy import text

from app.database import engine


def show(label, query, params=None):
    df = pd.read_sql(text(query), engine, params=params or {})
    print(f"\n=== {label} ===")
    print(df.to_string(index=False))


def main():
    show(
        "colonnes publications",
        """
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_name = 'publications'
        ORDER BY ordinal_position
        """,
    )

    show(
        "volumetrie et perimetre",
        """
        SELECT 'publications' AS source, count(*) AS n,
               min(date_publication_date) AS dmin,
               max(date_publication_date) AS dmax
        FROM publications
        WHERE date_publication_date IS NOT NULL
        UNION ALL
        SELECT 'publications_archive', count(*),
               min(date_publication_date), max(date_publication_date)
        FROM publications_archive
        WHERE date_publication_date IS NOT NULL
        """,
    )

    show(
        "chevauchement par reference_id",
        """
        SELECT count(*) AS communes
        FROM publications p
        JOIN publications_archive a USING (reference_id)
        """,
    )

    show(
        "organisations distinctes",
        """
        SELECT (SELECT count(DISTINCT lower(trim(nom_entreprise)))
                FROM publications
                WHERE date_publication_date IS NOT NULL) AS orgs_actives,
               (SELECT count(DISTINCT lower(trim(nom_entreprise)))
                FROM publications_archive
                WHERE date_publication_date IS NOT NULL) AS orgs_archivees
        """,
    )

    show(
        "tenders actifs ?",
        """
        SELECT (SELECT count(*) FROM information_schema.tables
                WHERE table_name = 'tenders') AS table_tenders,
               (SELECT count(*) FROM information_schema.tables
                WHERE table_name = 'tenders_archive') AS table_tenders_archive
        """,
    )


if __name__ == "__main__":
    main()
