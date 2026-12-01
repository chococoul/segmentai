"""Enquête sur les paires restantes : mêmes clients ou homonymes ?"""
import sys

from sqlalchemy import text
from app.database import engine

sys.stdout.reconfigure(encoding="utf-8")

PAIRS = [
    ("Talents", "TALENTS PLUS CONSEILS MALI"),
    ("Avocats sans frontières", "Avocats sans frontières CANADA"),
    ("Camris International", "RTI International"),
    ("BMK RH Consulting", "BR Consulting"),
    ("ADRA Mali", "Agra Mali"),
    ("Capital", "Capital Drilling"),
    ("PACT", "Social Impact"),
]

with engine.connect() as conn:
    for a, b in PAIRS:
        print("\n" + "=" * 78)
        print(f"{a}   VS   {b}")
        print("=" * 78)

        for name in (a, b):
            print(f"\n--- {name} ---")

            rows = conn.execute(text(
                """
                SELECT titre, date_publication_date, secteur
                FROM publications_archive
                WHERE nom_entreprise = :n
                ORDER BY date_publication_date DESC NULLS LAST
                LIMIT 6
                """
            ), {"n": name}).mappings().all()

            if rows:
                print("  Offres d'emploi :")
                for r in rows:
                    print(f"    {r['date_publication_date']} | {r['secteur']} | {r['titre']}")

            rows = conn.execute(text(
                """
                SELECT titre, date_publication_date
                FROM tenders_archive
                WHERE organisation = :n
                ORDER BY date_publication_date DESC NULLS LAST
                LIMIT 4
                """
            ), {"n": name}).mappings().all()

            if rows:
                print("  Appels d'offres :")
                for r in rows:
                    print(f"    {r['date_publication_date']} | {r['titre']}")
