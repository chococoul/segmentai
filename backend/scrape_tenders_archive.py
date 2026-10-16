import requests
import pandas as pd

from sqlalchemy import text

from app.database import engine


URL = "https://malibaara-services.com/Tenders/archive/list"


response = requests.get(URL)

response.raise_for_status()

data = response.json()

records = []

for tender in data["archiveTendersList"]:

    records.append(
        {
            "reference_id":
                str(
                    tender.get(
                        "tenderNumber"
                    )
                ),

            "titre":
                tender.get(
                    "title"
                ),

            "date_publication":
                tender.get(
                    "postedDate"
                ),

            "organisation":
                tender.get(
                    "employer"
                ),
        }
    )

df = pd.DataFrame(records)

print(
    f"{len(df)} archives AO récupérées"
)

with engine.begin() as conn:

    conn.execute(
        text("""
            TRUNCATE TABLE
            tenders_archive
            RESTART IDENTITY
        """)
    )

df.to_sql(
    "tenders_archive",
    engine,
    if_exists="append",
    index=False
)

print(
    "Import terminé !!!"
)