import pandas as pd

from app.database import engine

df = pd.read_json("tenders_details.json")

# Colonnes de la table tenders
df = df[
    [
        "url",
        "organization",
        "category",
        "city",
        "publication_date",
        "deadline"
    ]
]

df.to_sql(
    "tenders",
    engine,
    if_exists="append",
    index=False
)

print(
    f"{len(df)} appels d'offres importés ✅"
)