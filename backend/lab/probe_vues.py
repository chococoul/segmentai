"""Sonde 6 : definition des vues realtime + origine des dates recentes."""

import pandas as pd

from sqlalchemy import text

from app.database import engine


def main():
    rows = pd.read_sql(
        text(
            """
            SELECT viewname, definition
            FROM pg_views
            WHERE viewname LIKE 'client_%'
            ORDER BY viewname
            """
        ),
        engine,
    )
    for _, r in rows.iterrows():
        print(f"\n===== {r['viewname']} =====")
        print(r["definition"][:2000])

    # Derniere date par source
    df = pd.read_sql(
        text(
            """
            SELECT 'archive_jobs' AS source,
                   max(date_publication_date) AS dmax
            FROM publications_archive
            UNION ALL
            SELECT 'archive_tenders', max(date_publication_date)
            FROM tenders_archive
            UNION ALL
            SELECT 'archive_jobs_scraped', max(scraped_at)::date
            FROM publications_archive
            """
        ),
        engine,
    )
    print("\n=== dernieres dates ===")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
