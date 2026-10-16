import pandas as pd
from sqlalchemy import text

from app.database import engine

df = pd.read_json("jobs.json")

df = df[
    ~df["titre"].str.contains(
        "Accueil|Offres D'emploi",
        na=False
    )
]

df = df.rename(
    columns={
        "entreprise": "nom_entreprise"
    }
)

df["type_publication"] = "offre_emploi"
df["montant_fcfa"] = None
if "ville" not in df.columns:
    df["ville"] = None

df = df[
    [
        "nom_entreprise",
        "date_publication",
        "type_publication",
        "montant_fcfa",
        "secteur",
        "ville"
    ]
]

with engine.begin() as conn:
    conn.execute(
        text(
            "TRUNCATE TABLE publications RESTART IDENTITY"
        )
    )

df.to_sql(
    "publications",
    engine,
    if_exists="append",
    index=False
)

print(
    f"{len(df)} offres importées !!"
)