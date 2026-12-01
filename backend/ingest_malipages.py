"""Ingestion ponctuelle : lit les annonces Malipages et crée des propositions.

Usage :
    python ingest_malipages.py --dry-run
    python ingest_malipages.py --limit-companies 60 --delay 1
    python ingest_malipages.py --days 365          # seulement les silencieux

Le script est volontairement séparé de l'API : le premier passage peut durer
plusieurs minutes (respect d'un délai entre requêtes), alors qu'un endpoint doit
rester court. En production, n8n appelle `POST /api/verification-ingest` par
petits lots ; ce script sert au lancement initial et au diagnostic.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.services import malipages, verification  # noqa: E402


def main() -> None:
    # La console Windows est en cp1252 : sans cela, un nom accentué ou une
    # flèche suffit à faire tomber le script en pleine ingestion.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit-companies", type=int, default=None)
    parser.add_argument("--max-jobs", type=int, default=400)
    parser.add_argument(
        "--days",
        type=int,
        default=0,
        help="ne considérer que les organisations silencieuses depuis N jours",
    )
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    verification.ensure_table()

    portfolio = verification.portfolio_organisations()
    if args.days:
        portfolio = portfolio[portfolio["jours_inactivite"] >= args.days]

    organisations = portfolio["organisation"].astype(str).tolist()
    print(f"portefeuille : {len(organisations)} organisations")

    known = verification.known_evidence_urls(malipages.SOURCE)
    print(f"annonces déjà connues : {len(known)}")

    proposals = malipages.collect(
        organisations,
        limit_companies=args.limit_companies,
        max_jobs=args.max_jobs,
        delay=args.delay,
        skip_urls=known,
    )

    print(f"\npropositions : {len(proposals)}")

    if args.dry_run:
        for proposal in proposals:
            published = str(proposal["published_on"] or "?")
            print(
                f"  {proposal['organisation']:<40} "
                f"{published:<12} "
                f"confiance {proposal['confidence']:>3}  "
                f"{proposal['evidence_url']}"
            )
        print("\n--dry-run : rien n'a été écrit.")
        return

    created = 0
    for proposal in proposals:
        record = verification.create_proposal(**proposal)
        if record:
            created += 1

    print(f"créées : {created}")
    print(f"ignorées (URL déjà connue) : {len(proposals) - created}")
    print("\nÀ valider dans l'écran /veille.")


if __name__ == "__main__":
    main()
