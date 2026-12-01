"""Construit la liste de veille des organisations silencieuses.

Pour chaque organisation sans activité depuis plus d'un an, produit une ligne
prête à être vérifiée à la main : liens de recherche ciblés par source, puis
colonnes à remplir (statut, source, preuve, confiance).

Usage:
    python verify_destinations.py [--limit 60] [--days 365]
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from urllib.parse import quote_plus

sys.path.insert(0, str(Path(__file__).resolve().parent))

from client_score import build_client_scores  # noqa: E402

OUTPUT = Path(__file__).resolve().parent / "exports" / "veille-destinations.csv"

# Requêtes de recherche. `-site:malibaara.com` évite de retrouver la source
# d'origine, qui n'apporte aucune information sur un départ.
# `malipage.com` est un domaine expiré qui redirige vers `malipages.com` :
# interroger l'ancien nom ne renvoie que des pages de parking.
#
# `emploimali.com` est protégé par un challenge Cloudflare qui refuse tout
# client automatisé (`cf-mitigated: challenge`). On ne contourne pas : on passe
# par l'index d'un moteur de recherche, qui reste couvert par le `robots.txt`
# du site (`search=yes, use=reference`).
QUERIES = {
    "malipages": '"{org}" site:malipages.com',
    "emploimali": '"{org}" site:emploimali.com',
    "linkedin": '"{org}" site:linkedin.com',
    "web": '"{org}" (recrute OR recrutement OR "offre d\'emploi") -site:malibaara.com',
    "facebook": '"{org}" site:facebook.com',
}


def google(query: str) -> str:
    return "https://www.google.com/search?q=" + quote_plus(query)


def build_worklist(days: int, limit: int | None) -> list[dict[str, object]]:
    df = build_client_scores()
    df = df[~df["est_perdu"]]
    df = df[df["jours_depuis_pub"] >= days]
    df = df.sort_values("ca_estime_split", ascending=False)

    if limit is not None:
        df = df.head(limit)

    rows: list[dict[str, object]] = []

    for _, row in df.iterrows():
        org = str(row["organisation"]).strip()
        rows.append(
            {
                "organisation": org,
                "jours_silence": int(row["jours_depuis_pub"]),
                "ca_expose_fcfa": int(row["ca_estime_split"]),
                "interactions": int(row["total_interactions"]),
                "segment": row["segment"],
                # À remplir pendant la vérification.
                "statut": "",
                "source": "",
                "preuve_url": "",
                "date_verification": "",
                "confiance": "",
                "notes": "",
                # Liens de recherche.
                **{f"chercher_{name}": google(q.format(org=org)) for name, q in QUERIES.items()},
            }
        )

    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    rows = build_worklist(args.days, args.limit)

    if not rows:
        print("Aucune organisation dans ce périmètre.")
        return

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    total_ca = sum(int(r["ca_expose_fcfa"]) for r in rows)

    print(f"{len(rows)} organisations -> {OUTPUT}")
    print(f"CA exposé cumulé : {total_ca:,} FCFA".replace(",", " "))
    print()
    for row in rows[:5]:
        print(f"- {row['organisation']} ({row['jours_silence']} j, {row['ca_expose_fcfa']:,} FCFA)".replace(",", " "))


if __name__ == "__main__":
    main()
