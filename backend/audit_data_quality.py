"""Audit qualité des données — Phase 0.

Répond à une question simple : « l'incohérence de l'Embassy existe-t-elle
ailleurs ? »

Trois familles de contrôles :

1. **Intégrité** : dates NULL, dates futures, doublons de référence.
2. **Identité** : organisations écrites de plusieurs façons (le motif
   « US Embassy » / « Embassy of the United States of America »).
3. **Impact** : quels clients changeraient de statut si on fusionnait les
   doublons.

    python audit_data_quality.py
"""

from __future__ import annotations

import difflib
import re
import sys
import unicodedata

import pandas as pd
from sqlalchemy import text

from app.database import engine
from app.services.organisation_identity import is_confidential_employer

sys.stdout.reconfigure(encoding="utf-8")

# Suffixes juridiques sans valeur pour comparer deux raisons sociales.
LEGAL = {
    "sa", "sarl", "sarlu", "suarl", "sas", "sasu", "sci", "scop", "gie",
    "ltd", "inc", "llc", "gmbh", "plc", "corp", "co",
}


def normalize(name: str) -> str:
    """Minuscules, accents retirés, ponctuation retirée, suffixes juridiques retirés."""

    text_value = unicodedata.normalize("NFKD", str(name).lower())
    text_value = "".join(
        char for char in text_value if not unicodedata.combining(char)
    )
    text_value = re.sub(r"[^\w\s]", " ", text_value, flags=re.UNICODE)
    text_value = re.sub(r"\s+", " ", text_value).strip()

    tokens = [t for t in text_value.split() if t not in LEGAL]

    return " ".join(tokens)


def section(title: str) -> None:
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def main() -> int:

    with engine.connect() as conn:

        # ------------------------------------------------------------------
        section("1. INTÉGRITÉ DES DATES")

        row = conn.execute(text(
            """
            SELECT
              (SELECT count(*) FROM publications) AS publications,
              (SELECT count(*) FROM publications
                 WHERE date_publication_date IS NULL) AS publications_sans_date,
              (SELECT count(*) FROM publications_archive) AS archive,
              (SELECT count(*) FROM publications_archive
                 WHERE date_publication_date IS NULL) AS archive_sans_date,
              (SELECT count(*) FROM client_activities
                 WHERE date_activite IS NULL) AS activites_sans_date,
              (SELECT count(*) FROM publications_archive
                 WHERE date_publication_date > CURRENT_DATE) AS dates_futures
            """
        )).mappings().one()
        print(dict(row))

        # ------------------------------------------------------------------
        section("2. DOUBLONS DE RÉFÉRENCE (gonflent les volumes)")

        row = conn.execute(text(
            """
            SELECT count(*) AS lignes,
                   count(DISTINCT reference_id) AS references_distinctes,
                   count(*) - count(DISTINCT reference_id) AS lignes_en_trop
            FROM publications_archive
            """
        )).mappings().one()
        print(dict(row))

        print("\nOrganisations les plus gonflées par les doublons :")
        for r in conn.execute(text(
            """
            SELECT nom_entreprise, count(*) AS lignes,
                   count(DISTINCT reference_id) AS distinctes,
                   count(*) - count(DISTINCT reference_id) AS en_trop
            FROM publications_archive
            GROUP BY nom_entreprise
            HAVING count(*) <> count(DISTINCT reference_id)
            ORDER BY en_trop DESC
            LIMIT 10
            """
        )).mappings().all():
            print(dict(r))

        # ------------------------------------------------------------------
        section("3. ORGANISATIONS SANS DERNIÈRE ACTIVITÉ")

        for r in conn.execute(text(
            """
            SELECT organisation, total_interactions
            FROM client_interactions_realtime
            WHERE derniere_activite IS NULL
            ORDER BY total_interactions DESC
            """
        )).mappings().all():
            print(dict(r))

        # ------------------------------------------------------------------
        orgs = conn.execute(text(
            """
            SELECT organisation, total_interactions, derniere_activite
            FROM client_interactions_realtime
            WHERE total_interactions >= 3
            ORDER BY total_interactions DESC
            """
        )).mappings().all()

        placeholders = [
            o for o in orgs if is_confidential_employer(o["organisation"])
        ]
        real = [
            o for o in orgs if not is_confidential_employer(o["organisation"])
        ]

        if placeholders:
            section("4. CLIENTS CONFIDENTIELS (employeur masqué)")

            total_ph = sum(o["total_interactions"] for o in placeholders)
            print(
                f"{len(placeholders)} libellé(s) confidentiel(s), "
                f"{total_ph} interactions. Ce sont de vrais clients qui ne "
                f"veulent pas être identifiés : ils restent dans le "
                f"portefeuille. On ne fusionne jamais leurs libellés entre "
                f"eux automatiquement.\n"
            )
            for o in sorted(
                placeholders,
                key=lambda item: -item["total_interactions"],
            )[:15]:
                print(
                    f"  {o['organisation']} "
                    f"({o['total_interactions']} interactions)"
                )

        # ------------------------------------------------------------------
        section("5. IDENTITÉS PROCHES (candidats à fusion)")

        # Paires déjà tranchées par un humain : entités distinctes (homonymes)
        # à ne JAMAIS fusionner. La clé est l'ensemble des deux clés
        # normalisées. Tout nouveau rapprochement doit être ajouté ici après
        # vérification des données, pas fusionné automatiquement.
        DISTINCT_PAIRS: dict[frozenset[str], str] = {
            frozenset({"camris international", "rti international"}):
                "deux entreprises américaines différentes",
            frozenset({"avocats sans frontieres", "avocats sans frontieres canada"}):
                "deux ONG du réseau ASF, entités juridiques distinctes",
            frozenset({"bmk rh consulting", "br consulting"}):
                "cabinets différents (BMK RH ≠ BR Consulting)",
            frozenset({"adra mali", "agra mali"}):
                "ADRA (humanitaire) ≠ Agra (agriculture)",
            frozenset({"pact", "social impact"}):
                "PACT ≠ Social Impact, organisations distinctes",
        }

        by_key: dict[str, list] = {}

        for org in real:
            by_key.setdefault(normalize(org["organisation"]), []).append(org)

        candidates = []

        keys = sorted(by_key)

        for i, key_a in enumerate(keys):

            for key_b in keys[i + 1:]:

                if not key_a or not key_b:
                    continue

                ratio = difflib.SequenceMatcher(None, key_a, key_b).ratio()

                # Contenance par TOKENS (pas par sous-chaîne) : « MAG » est
                # contenu dans « Mines Advisory Group (MAG) », mais « urc »
                # dans « resso*urc*es » ou « pact » dans « im*pact* » ne sont
                # pas des indices d'identité.
                tokens_a = set(key_a.split())
                tokens_b = set(key_b.split())
                subset = tokens_a <= tokens_b or tokens_b <= tokens_a

                if ratio < 0.86 and not subset:
                    continue

                for a in by_key[key_a]:
                    for b in by_key[key_b]:

                        last_a = a["derniere_activite"]
                        last_b = b["derniere_activite"]

                        gap = (
                            abs((last_a - last_b).days)
                            if last_a and last_b
                            else None
                        )

                        candidates.append(
                            {
                                "a": a["organisation"],
                                "na": a["total_interactions"],
                                "la": last_a,
                                "b": b["organisation"],
                                "nb": b["total_interactions"],
                                "lb": last_b,
                                "ratio": round(ratio, 2),
                                "ecart_jours": gap,
                                "pair_key": frozenset({key_a, key_b}),
                            }
                        )

        to_review = []
        reviewed = []

        for candidate in candidates:
            if candidate["pair_key"] in DISTINCT_PAIRS:
                candidate["raison"] = DISTINCT_PAIRS[candidate["pair_key"]]
                reviewed.append(candidate)
            else:
                to_review.append(candidate)

        if not to_review:
            print("Aucun rapprochement à traiter. Tout est soit fusionné, "
                  "soit déjà tranché ci-dessous.")
        else:
            print(f"{len(to_review)} paire(s) à examiner :\n")
            for c in to_review[:30]:
                flag = (
                    "⚠ FORT"
                    if c["ecart_jours"] is not None and c["ecart_jours"] >= 180
                    else "  faible"
                )
                print(
                    f"{flag} | {c['a']} ({c['na']}) {c['la']}  <->  "
                    f"{c['b']} ({c['nb']}) {c['lb']}  "
                    f"| similarité {c['ratio']} | écart {c['ecart_jours']} j"
                )

        if reviewed:
            print(f"\n{len(reviewed)} paire(s) revue(s), non fusionnée(s) "
                  "(entités distinctes) :\n")
            seen = set()
            for c in reviewed:
                key = c["pair_key"]
                if key in seen:
                    continue
                seen.add(key)
                print(f"  {c['a']}  ≠  {c['b']}")
                print(f"      → {c['raison']}")

        # ------------------------------------------------------------------
        section("6. CLIENTS DORMANTS DONT UN DOUBLON EST RÉCENT")

        # Reprend les paires NON tranchées et vérifie si la fusion changerait
        # le statut.
        if not to_review:
            print("Aucun : toutes les paires sont tranchées.")
        for c in to_review:

            if c["ecart_jours"] is None or c["ecart_jours"] < 180:
                continue

            recent = max(
                (c["la"], c["a"]),
                (c["lb"], c["b"]),
                key=lambda item: item[0],
            )
            old = min(
                (c["la"], c["a"]),
                (c["lb"], c["b"]),
                key=lambda item: item[0],
            )

            print(
                f"{old[1]} : dernière activité {old[0]} "
                f"→ si fusion avec {recent[1]} ({recent[0]}), "
                f"la récence passe à {recent[0]}."
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
