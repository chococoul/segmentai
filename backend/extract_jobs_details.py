import re
import json
import pandas as pd

# Villes connues observées dans les offres
VILLES = [
    "Bamako",
    "Kati",
    "Ségou",
    "Syama",
    "Goulamina",
    "Abidjan",
]


def extract_ville(text):
    """
    Recherche une ville dans le texte complet de l'annonce
    """
    text = text.lower()

    for ville in VILLES:
        if ville.lower() in text:
            return ville

    return None


with open(
    "jobs.txt",
    "r",
    encoding="utf-8"
) as f:
    text = f.read()

jobs = []

pattern = re.compile(
    r"(?P<titre>.*?)\n"
    r"Date de Publication:\s*(?P<date_pub>.*?)\n"
    r"Date Limite:\s*(?P<date_limite>.*?)\n"
    r"(?P<secteur>.*?)\n"
    r".*?\n"
    r"Par\s+(?P<entreprise>.*?)\n",
    re.DOTALL
)

for match in pattern.finditer(text):

    titre = match.group("titre").strip()

    # Ignorer les titres parasites
    if (
        len(titre) < 3 or
        "Accueil" in titre or
        "Offres d'emploi" in titre
    ):
        continue

    bloc = match.group(0)

    jobs.append(
        {
            "titre": titre,
            "date_publication": match.group("date_pub").strip(),
            "date_limite": match.group("date_limite").strip(),
            "secteur": match.group("secteur").strip(),
            "entreprise": match.group("entreprise").strip(),
            "ville": extract_ville(bloc)
        }
    )

df = pd.DataFrame(jobs)

print(f"\nNombre d'offres trouvées : {len(df)}")

if not df.empty:
    print("\nAperçu :")
    print(df.head())

    print("\nRépartition des villes :")
    print(df["ville"].value_counts(dropna=False))

df.to_json(
    "jobs.json",
    orient="records",
    force_ascii=False,
    indent=4
)

print("\njobs.json créé avec succès ✅")

with open(
    "jobs.json",
    "w",
    encoding="utf-8"
) as f:
    json.dump(
        jobs,
        f,
        ensure_ascii=False,
        indent=4
    )