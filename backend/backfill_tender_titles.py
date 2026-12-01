"""Complète les intitulés manquants de la table `tenders`.

    python backfill_tender_titles.py            # simulation
    python backfill_tender_titles.py --apply    # écrit en base

L'API source est la seule autorité : un appel absent des listes en cours et
archivée reste sans titre, et le script le dit au lieu de deviner.
"""

import sys

from app.services import tender_titles


def main() -> int:
    apply = "--apply" in sys.argv[1:]

    report = tender_titles.backfill(apply=apply)

    print(f"appels d'offres en base      : {report['tenders']}")
    print(f"intitulés disponibles source : {report['titles_from_source']}")
    print(f"intitulés à compléter        : {report['filled'] if apply else report['pending']}")

    if report["unknown_ids"]:
        print(f"sans intitulé à la source    : {len(report['unknown_ids'])} (ids {report['unknown_ids']})")

    if not apply:
        print()
        print("Simulation : rien n'a été écrit. Relancer avec --apply.")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
