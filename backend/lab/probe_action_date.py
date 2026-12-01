"""Sonde 4 : type reel de action_date + couverture CRM precise."""

import pandas as pd

from sqlalchemy import text

from app.database import engine


def main():
    df = pd.read_sql(
        text(
            """
            SELECT column_name, data_type, datetime_precision
            FROM information_schema.columns
            WHERE table_name = 'client_reactivation_history'
            ORDER BY ordinal_position
            """
        ),
        engine,
    )
    print("=== client_reactivation_history ===")
    print(df.to_string(index=False))

    rows = pd.read_sql(
        text("SELECT organisation, action_date, channel, result FROM client_reactivation_history"),
        engine,
    )
    print("\n=== contenu ===")
    print(rows.to_string(index=False))

    # Existe-t-il des tables de publications NON archivees (actives) ?
    tables = pd.read_sql(
        text(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name LIKE '%publication%'
            ORDER BY table_name
            """
        ),
        engine,
    )
    print("\n=== tables publication ===")
    print(tables.to_string(index=False))


if __name__ == "__main__":
    main()
