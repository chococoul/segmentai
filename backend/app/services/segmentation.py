"""Single source of truth for publication-based client segmentation.

Every screen (dashboard KPIs, customer list, exports) must use these
thresholds. Do not re-implement them in the frontend.
"""

from __future__ import annotations

import pandas as pd

PREMIUM_MIN_PUBLICATIONS = 5
ACTIVE_MIN_PUBLICATIONS = 2

SEGMENT_PREMIUM = "Premium"
SEGMENT_ACTIVE = "Active"
SEGMENT_OCCASIONNELLE = "Occasionnelle"

SEGMENT_ORDER = (SEGMENT_PREMIUM, SEGMENT_ACTIVE, SEGMENT_OCCASIONNELLE)


def segment_for(publications: int) -> str:
    """Returns the commercial segment for a given publication count."""
    if publications >= PREMIUM_MIN_PUBLICATIONS:
        return SEGMENT_PREMIUM
    if publications >= ACTIVE_MIN_PUBLICATIONS:
        return SEGMENT_ACTIVE
    return SEGMENT_OCCASIONNELLE


def with_segment(df: pd.DataFrame) -> pd.DataFrame:
    """Returns a copy of `df` with a `segment` column derived from `publications`."""
    if "publications" not in df.columns:
        raise KeyError("with_segment() requires a 'publications' column")

    result = df.copy()
    result["segment"] = result["publications"].map(segment_for)
    return result


def segment_counts(df: pd.DataFrame) -> dict[str, int]:
    """Counts organisations per segment from a `publications` dataframe."""
    counts = with_segment(df)["segment"].value_counts()
    return {segment: int(counts.get(segment, 0)) for segment in SEGMENT_ORDER}
