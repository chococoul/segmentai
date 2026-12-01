"""Single source of truth for publication-based client segmentation.

Every screen (dashboard KPIs, customer list, exports) must use these
thresholds. Do not re-implement them in the frontend.

The volume-based segments (Fréquent/Régulier/Occasionnel) are intentionally
distinct from the RFM segments (VIP/Fidèle/À risque/À reconquérir) that come
from client_score.py : a count can be « Fréquent » by volume and « À risque »
by value. The two notions carry different meanings and must not be confounded.

⚠️  IMPORTANT : These thresholds define VOLUME only (number of publications).
They do NOT reflect churn risk. Do NOT use them to classify clients as
« at risk » or « dormant ». Use client_score.py.segment_client() and
client_score.py.churn_probability() for risk classification instead.

Changing these values without understanding the full impact on the segmentation
logic is discouraged and may produce inconsistent results across screens.
"""

from __future__ import annotations

import pandas as pd

# Se seuils de segment de VOLUME (publications)
# Ils définissent le segment d'activité, pas le risque churn.
# Voir la docstring ci-dessus pour l'avertissement crucial.
PREMIUM_MIN_PUBLICATIONS = 5
ACTIVE_MIN_PUBLICATIONS = 2

# Libellés du segment de VOLUME (basé sur le nombre de publications).
# Ils sont volontairement distincts des segments de VALEUR (RFM : VIP, Fidèle,
# À risque, À reconquérir) : un compte peut être « Fréquent » en volume et
# « À risque » en valeur. Les deux notions ne portent pas le même nom.
SEGMENT_PREMIUM = "Fréquent"
SEGMENT_ACTIVE = "Régulier"
SEGMENT_OCCASIONNELLE = "Occasionnel"

SEGMENT_ORDER = (SEGMENT_PREMIUM, SEGMENT_ACTIVE, SEGMENT_OCCASIONNELLE)


def segment_for(publications: int) -> str:
    """Returns the commercial volume segment for a given publication count."""
    if publications >= PREMIUM_MIN_PUBLICATIONS:
        return SEGMENT_PREMIUM
    if publications >= ACTIVE_MIN_PUBLICATIONS:
        return SEGMENT_ACTIVE
    return SEGMENT_OCCASIONNELLE


def with_segment(df: pd.DataFrame) -> pd.DataFrame:
    """Returns a copy of `df` with a `segment_volume` column derived from `publications`."""
    if "publications" not in df.columns:
        raise KeyError("with_segment() requires a 'publications' column")

    result = df.copy()
    result["segment_volume"] = result["publications"].map(segment_for)
    return result


def segment_counts(df: pd.DataFrame) -> dict[str, int]:
    """Counts organisations per volume segment from a `publications` dataframe."""
    counts = with_segment(df)["segment_volume"].value_counts()
    return {segment: int(counts.get(segment, 0)) for segment in SEGMENT_ORDER}
