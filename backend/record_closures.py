"""Enregistre les fermetures confirmées dans les preuves de veille.

    python record_closures.py            # simulation
    python record_closures.py --apply    # écrit en base

Une fermeture confirmée n'est pas une déduction du scoring : c'est une
information humaine, datée, qui sort le compte des relances. Elle vit donc
dans `organisation_verification` (`result = 'ferme'`, `review = 'confirme'`),
au même endroit que les autres preuves.

Le script est idempotent : relancer ne duplique pas la ligne.
"""

from __future__ import annotations

import sys
from datetime import date

from sqlalchemy import text

from app.database import engine

# Déclarations reçues du client. Toute nouvelle fermeture confirmée s'ajoute
# ici avec sa date et son motif — jamais déduite d'un simple silence.
DECLARED = (
    {
        "organisation": "Minusma",
        "source": "appel",
        "checked_on": date(2026, 11, 12),
        "confidence": 100,
        "notes": (
            "Mission MINUSMA clôturée en 2023 (fin du mandat ONU). "
            "Fermeture confirmée par le client le 12/11/2026."
        ),
    },
)


def existing(organisation: str) -> bool:
    with engine.connect() as conn:
        return bool(
            conn.execute(
                text(
                    """
                    SELECT 1 FROM organisation_verification
                    WHERE lower(trim(organisation)) = lower(trim(:organisation))
                      AND review = 'confirme'
                      AND result = 'ferme'
                    LIMIT 1
                    """
                ),
                {"organisation": organisation},
            ).first()
        )


def main() -> int:
    apply = "--apply" in sys.argv[1:]

    for entry in DECLARED:
        if existing(entry["organisation"]):
            print(f"déjà enregistrée : {entry['organisation']}")
            continue

        print(
            f"à enregistrer : {entry['organisation']} "
            f"({entry['checked_on']}, confiance {entry['confidence']})"
        )
        print(f"    {entry['notes']}")

        if not apply:
            continue

        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO organisation_verification
                        (organisation, checked_on, source, result, confidence,
                         notes, origin, review)
                    VALUES
                        (:organisation, :checked_on, :source, 'ferme',
                         :confidence, :notes, 'humain', 'confirme')
                    """
                ),
                entry,
            )

    if not apply:
        print()
        print("Simulation : rien n'a été écrit. Relancer avec --apply.")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
