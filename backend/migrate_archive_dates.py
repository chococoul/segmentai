# migrate_archive_dates.py

import pandas as pd
from sqlalchemy import text

from app.database import engine

MOIS = {
    "Janvier": "01",
    "Février": "02",
    "Fevrier": "02",
    "Mars": "03",
    "Avril": "04",
    "Mai": "05",
    "Juin": "06",
    "Juillet": "07",
    "Août": "08",
    "Aout": "08",
    "Septembre": "09",
    "Octobre": "10",
    "Novembre": "11",
    "Décembre": "12",
    "Decembre": "12",
}


def parse_date_fr(date_str):

    if pd.isna(date_str):
        return None

    try:

        parts = str(date_str).strip().split()

        if len(parts) != 3:
            return None

        jour, mois, annee = parts

        mois_num = MOIS.get(mois)

        if not mois_num:
            return None

        return f"{annee}-{mois_num}-{jour.zfill(2)}"

    except Exception:
        return None


df = pd.read_sql(
    """
    SELECT
        id,
        date_publication
    FROM tenders_archive
    """,
    engine,
)

df["date_publication_date"] = (
    df["date_publication"]
    .apply(parse_date_fr)
)

invalid_dates = df[
    df["date_publication_date"].isna()
]

print(
    f"Dates invalides : {len(invalid_dates)}"
)

if len(invalid_dates) > 0:

    print(
        invalid_dates[
            ["id", "date_publication"]
        ]
        .head(20)
    )

with engine.begin() as conn:

    for _, row in df.iterrows():

        date_value = row["date_publication_date"]

        if pd.isna(date_value):
            date_value = None

        conn.execute(
            text(
                """
                UPDATE tenders_archive
                SET date_publication_date =
                    :date_publication_date
                WHERE id = :id
                """
            ),
            {
                "id": int(row["id"]),
                "date_publication_date": date_value,
            },
        )

print("Migration terminée ✅")