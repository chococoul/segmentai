"""Répare `publications.date_publication_date` (texte français → date).

Le sync actif a longtemps écrit « 19 Novembre 2026 » sans remplir la colonne
`date`. Résultat : ces publications comptaient dans les volumes mais étaient
invisibles pour la récence. Le sync est corrigé ; ce script répare les lignes
déjà en base.

    python backfill_publication_dates.py            # simulation
    python backfill_publication_dates.py --apply    # écrit en base
"""

from __future__ import annotations

import sys

from sqlalchemy import text

from app.database import engine
from app.services.dates_fr import parse_date_fr


def main() -> int:

    apply = "--apply" in sys.argv[1:]

    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT id, date_publication
                FROM publications
                WHERE date_publication_date IS NULL
                ORDER BY id
                """
            )
        ).mappings().all()

    reparables = []
    illisibles = []

    for row in rows:
        parsed = parse_date_fr(row["date_publication"])
        if parsed is None:
            illisibles.append(row)
        else:
            reparables.append((row["id"], parsed))

    print(f"{len(reparables)}/{len(rows)} date(s) réparable(s)")

    for row in illisibles:
        print(f"  illisible : id={row['id']} · {row['date_publication']!r}")

    if not apply:
        print("\nSimulation : rien n'a été écrit. Relancer avec --apply.")
        return 0

    with engine.begin() as conn:
        for publication_id, parsed in reparables:
            conn.execute(
                text(
                    """
                    UPDATE publications
                    SET date_publication_date = :date
                    WHERE id = :id
                    """
                ),
                {"date": parsed, "id": publication_id},
            )

    print(f"\n{len(reparables)} ligne(s) mise(s) à jour.")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
