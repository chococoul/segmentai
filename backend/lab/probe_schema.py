"""Sonde 3 : schemas des archives pour construire les features du modele."""

import pandas as pd

from sqlalchemy import text

from app.database import engine


def cols(table):
    df = pd.read_sql(
        text(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_name = :t
            ORDER BY ordinal_position
            """
        ),
        engine,
        params={"t": table},
    )
    print(f"\n=== {table} ({len(df)} colonnes) ===")
    print(df.to_string(index=False))


def main():
    for table in (
        "publications_archive",
        "tenders_archive",
        "client_reactivation_history",
        "client_notes",
    ):
        cols(table)

    # Volumetrie croisee jobs / AO par organisation
    df = pd.read_sql(
        text(
            """
            SELECT 'job' AS nature, count(*) AS n,
                   count(DISTINCT lower(trim(nom_entreprise))) AS orgs
            FROM publications_archive
            WHERE date_publication_date IS NOT NULL
            UNION ALL
            SELECT 'ao', count(*),
                   count(DISTINCT lower(trim(organisation)))
            FROM tenders_archive
            WHERE date_publication_date IS NOT NULL
            """
        ),
        engine,
    )
    print("\n=== couverture jobs vs AO ===")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
