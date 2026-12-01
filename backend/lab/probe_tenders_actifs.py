"""Sonde 7 : table tenders active (volume, perimetre, colonnes)."""

import pandas as pd

from sqlalchemy import text

from app.database import engine


def main():
    cols = pd.read_sql(
        text(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_name = 'tenders'
            ORDER BY ordinal_position
            """
        ),
        engine,
    )
    print("=== colonnes tenders ===")
    print(cols.to_string(index=False))

    stats = pd.read_sql(
        text(
            """
            SELECT count(*) AS lignes,
                   count(DISTINCT lower(trim(organization))) AS orgs,
                   min(created_at)::date AS dmin,
                   max(created_at)::date AS dmax
            FROM tenders
            """
        ),
        engine,
    )
    print("\n=== volume ===")
    print(stats.to_string(index=False))

    jours = pd.read_sql(
        text(
            """
            SELECT date_trunc('month', created_at)::date AS mois, count(*) AS n
            FROM tenders
            GROUP BY 1 ORDER BY 1 DESC LIMIT 6
            """
        ),
        engine,
    )
    print("\n=== 6 derniers mois ===")
    print(jours.to_string(index=False))


if __name__ == "__main__":
    main()
