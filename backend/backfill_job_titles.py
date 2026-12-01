"""Complète les intitulés manquants de la table `publications`.

    python backfill_job_titles.py            # simulation
    python backfill_job_titles.py --apply    # écrit en base

Le rapprochement est strict : entreprise + date de publication, jamais une
ressemblance de titre. Une annonce ambiguë reste vide et le script l'affiche
avec ses candidates — une case vide se voit, un intitulé faux ne se voit pas.
"""

import sys

from app.services import job_titles


def main() -> int:
    apply = "--apply" in sys.argv[1:]

    report = job_titles.backfill(apply=apply)

    print(f"offres d'emploi en base : {report['publications']}")
    print(f"intitulés à compléter   : {report['filled'] if apply else report['pending']}")

    if report["ambiguous"]:
        print()
        print(f"ambiguës, laissées vides : {len(report['ambiguous'])}")
        for entry in report["ambiguous"]:
            print(f"  id {entry['id']:>2} | {entry['nom_entreprise']} | {entry['date_publication']}")
            for title in entry["candidates"]:
                print(f"        candidate : {title}")

    if report["unknown_ids"]:
        print()
        print(f"sans annonce correspondante : {len(report['unknown_ids'])} (ids {report['unknown_ids']})")

    if not apply:
        print()
        print("Simulation : rien n'a été écrit. Relancer avec --apply.")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
