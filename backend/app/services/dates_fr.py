"""Parsing des dates françaises du site source.

Le site écrit « 2 Octobre 2026 », « 21 Aout 2026 » (sans accent) ou
« 3 Avril 2026 ». Une seule fonction pour tout l'import : si un jour le format
change, on le corrige ici, pas dans cinq scripts.

Sans cette conversion, une publication récente reste invisible pour la
récence : c'est exactement ce qui produisait « 237 jours de silence » sur
l'Embassy alors qu'elle publiait en novembre.
"""

from __future__ import annotations

import math
from datetime import date

MOIS: dict[str, int] = {
    "janvier": 1,
    "fevrier": 2,
    "février": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "aout": 8,
    "août": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "decembre": 12,
    "décembre": 12,
}


def parse_date_fr(value) -> date | None:
    """Convertit « 2 Octobre 2026 » en `date(2026, 10, 2)`.

    Retourne `None` pour toute valeur absente ou non reconnue : mieux vaut une
    date manquante qu'une date inventée.
    """

    if value is None:
        return None

    # NaN / NaT (pandas) arrivent parfois sous forme de float.
    if isinstance(value, float) and math.isnan(value):
        return None

    text = " ".join(str(value).replace("\u00a0", " ").split())

    if not text:
        return None

    parts = text.split()

    if len(parts) != 3:
        return None

    jour, mois, annee = parts

    mois_num = MOIS.get(mois.strip().lower().rstrip("."))

    if not mois_num:
        return None

    try:
        return date(int(annee), mois_num, int(jour))
    except (TypeError, ValueError):
        return None
