"""Exports déterministes utilisés par dbt.

Les alias confirmés restent dans le code Python (`organisation_identity.py`),
seule source de vérité. dbt les reçoit sous forme de seed pour appliquer la
même règle que l'API.
"""

from __future__ import annotations

import csv
from pathlib import Path

from app.services.organisation_identity import CONFIRMED_ALIASES

from .config import DBT_DIR, ensure_dirs


def write_alias_seed() -> Path:
    ensure_dirs()
    seeds = DBT_DIR / "seeds"
    seeds.mkdir(parents=True, exist_ok=True)
    path = seeds / "organisation_aliases.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["name_key", "canonical_name"])
        for key, canonical in sorted(CONFIRMED_ALIASES.items()):
            writer.writerow([key, canonical])
    return path


if __name__ == "__main__":  # pragma: no cover
    print(write_alias_seed())
