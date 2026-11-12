"""Veille : preuves datées qu'une organisation publie (ou non) ailleurs.

Une ligne = une vérification, à une date, sur une source. L'état courant d'une
organisation est la dernière ligne la concernant : pas de table d'état séparée,
donc pas de risque de divergence entre les deux.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy import text

from app.database import engine

# Sources vérifiables. `appel` et `email` sont des preuves déclaratives : elles
# valent 100 de confiance mais ne sont pas vérifiables par un tiers.
SOURCES = (
    "malipage",
    "emploi_mali",
    "linkedin",
    "facebook",
    "site_web",
    "appel",
    "email",
)

# Résultats possibles d'une vérification.
RESULTATS = (
    "parti_concurrent",   # annonce récente trouvée ailleurs
    "publie_ailleurs_site",  # publie, mais sur son propre site uniquement
    "actif_ailleurs",     # activité visible ailleurs, sans offre datée
    "ferme",              # fermeture confirmée
    "inconnu",            # rien trouvé : ce n'est PAS une preuve de départ
)

DDL = """
CREATE TABLE IF NOT EXISTS organisation_verification (
    id           serial PRIMARY KEY,
    organisation text NOT NULL,
    checked_on   date NOT NULL DEFAULT CURRENT_DATE,
    source       text NOT NULL,
    result       text NOT NULL,
    evidence_url text,
    confidence   smallint NOT NULL DEFAULT 0
                 CHECK (confidence BETWEEN 0 AND 100),
    notes        text,
    created_at   timestamptz NOT NULL DEFAULT now()
)
"""

INDEXES = (
    "CREATE INDEX IF NOT EXISTS ix_org_verif_day "
    "ON organisation_verification (checked_on DESC)",
    "CREATE INDEX IF NOT EXISTS ix_org_verif_org "
    "ON organisation_verification (lower(organisation))",
)


def ensure_table() -> None:
    """Idempotent : appelé au démarrage de l'API."""
    with engine.begin() as conn:
        conn.execute(text(DDL))
        for statement in INDEXES:
            conn.execute(text(statement))


def create_record(
    organisation: str,
    source: str,
    result: str,
    confidence: int,
    checked_on: date | None = None,
    evidence_url: str | None = None,
    notes: str | None = None,
) -> dict:
    query = """
    INSERT INTO organisation_verification
        (organisation, checked_on, source, result, evidence_url, confidence, notes)
    VALUES
        (:organisation, COALESCE(:checked_on, CURRENT_DATE), :source, :result,
         :evidence_url, :confidence, :notes)
    RETURNING id, organisation, checked_on, source, result, evidence_url,
              confidence, notes
    """

    with engine.begin() as conn:
        row = conn.execute(
            text(query),
            {
                "organisation": organisation.strip(),
                "checked_on": checked_on,
                "source": source,
                "result": result,
                "evidence_url": (evidence_url or "").strip() or None,
                "confidence": confidence,
                "notes": (notes or "").strip() or None,
            },
        ).mappings().one()

    record = dict(row)
    record["checked_on"] = record["checked_on"].isoformat()
    return record


def list_records(limit: int = 200, day: date | None = None) -> list[dict]:
    query = """
    SELECT id, organisation, checked_on, source, result, evidence_url,
           confidence, notes
    FROM organisation_verification
    WHERE (:day IS NULL OR checked_on = :day)
    ORDER BY checked_on DESC, created_at DESC
    LIMIT :limit
    """

    with engine.connect() as conn:
        rows = conn.execute(
            text(query), {"day": day, "limit": limit}
        ).mappings().all()

    result = []
    for row in rows:
        record = dict(row)
        record["checked_on"] = record["checked_on"].isoformat()
        result.append(record)
    return result


def daily_summary(days: int = 30) -> list[dict]:
    """Une entrée par jour où au moins une preuve a été enregistrée."""
    query = """
    SELECT
        checked_on,
        COUNT(*) AS total,
        COUNT(*) FILTER (WHERE result = 'parti_concurrent') AS partis,
        COUNT(*) FILTER (WHERE result = 'inconnu') AS inconnus,
        COUNT(*) FILTER (WHERE result = 'ferme') AS fermes,
        COUNT(*) FILTER (WHERE result = 'publie_ailleurs_site') AS sites,
        ROUND(AVG(confidence))::int AS confiance_moyenne
    FROM organisation_verification
    WHERE checked_on >= CURRENT_DATE - :days
    GROUP BY checked_on
    ORDER BY checked_on DESC
    """

    with engine.connect() as conn:
        rows = conn.execute(text(query), {"days": days}).mappings().all()

    return [
        {**dict(row), "checked_on": row["checked_on"].isoformat()} for row in rows
    ]


def totals() -> dict:
    query = """
    SELECT
        COUNT(*) AS preuves,
        COUNT(DISTINCT organisation) AS organisations,
        COUNT(DISTINCT checked_on) AS jours,
        COUNT(*) FILTER (WHERE result = 'parti_concurrent') AS partis,
        COUNT(*) FILTER (WHERE result = 'inconnu') AS a_qualifier
    FROM organisation_verification
    """

    with engine.connect() as conn:
        row = conn.execute(text(query)).mappings().one()

    return {key: int(value or 0) for key, value in dict(row).items()}


def current_status() -> pd.DataFrame:
    """Dernière vérification connue par organisation."""
    query = """
    SELECT DISTINCT ON (lower(organisation))
        organisation, checked_on, source, result, evidence_url, confidence
    FROM organisation_verification
    ORDER BY lower(organisation), checked_on DESC, created_at DESC
    """

    with engine.connect() as conn:
        return pd.read_sql(text(query), conn)
