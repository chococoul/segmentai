"""Veille : preuves datées qu'une organisation publie (ou non) ailleurs.

Une ligne = une vérification, à une date, sur une source. L'état courant d'une
organisation est la dernière ligne la concernant : pas de table d'état séparée,
donc pas de risque de divergence entre les deux.

Deux origines coexistent :

* `humain` — quelqu'un a regardé et l'affirme (`review = 'confirme'`) ;
* `robot` — une page a été trouvée automatiquement (`review = 'propose'`).
  Une proposition n'entre dans aucun KPI de perte tant qu'un humain ne l'a pas
  confirmée : un homonyme (« STAFF SERVICES ») ne doit pas déclencher un appel.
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

# Résultats possibles d'une vérification humaine.
RESULTATS = (
    "parti_concurrent",   # annonce récente trouvée ailleurs
    "publie_ailleurs_site",  # publie, mais sur son propre site uniquement
    "actif_ailleurs",     # activité visible ailleurs, sans offre datée
    "ferme",              # fermeture confirmée
    "inconnu",            # rien trouvé : ce n'est PAS une preuve de départ
)

# Résultat écrit par le robot. Jamais `parti_concurrent` : conclure reste un
# acte humain.
RESULTAT_ROBOT = "annonce_trouvee"

ORIGINES = ("humain", "robot")
DECISIONS = ("confirme", "rejete")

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
    origin       text NOT NULL DEFAULT 'humain'
                 CHECK (origin IN ('humain', 'robot')),
    review       text NOT NULL DEFAULT 'confirme'
                 CHECK (review IN ('propose', 'confirme', 'rejete')),
    published_on date,
    matched_name text,
    created_at   timestamptz NOT NULL DEFAULT now()
)
"""

# Colonnes ajoutées après la première version : les bases existantes passent
# par `ALTER ... IF NOT EXISTS`, les nouvelles sont déjà complètes.
MIGRATIONS = (
    "ALTER TABLE organisation_verification "
    "ADD COLUMN IF NOT EXISTS origin text NOT NULL DEFAULT 'humain'",
    "ALTER TABLE organisation_verification "
    "ADD COLUMN IF NOT EXISTS review text NOT NULL DEFAULT 'confirme'",
    "ALTER TABLE organisation_verification "
    "ADD COLUMN IF NOT EXISTS published_on date",
    "ALTER TABLE organisation_verification "
    "ADD COLUMN IF NOT EXISTS matched_name text",
)

INDEXES = (
    "CREATE INDEX IF NOT EXISTS ix_org_verif_day "
    "ON organisation_verification (checked_on DESC)",
    "CREATE INDEX IF NOT EXISTS ix_org_verif_org "
    "ON organisation_verification (lower(organisation))",
    # Idempotence du robot : relancer l'ingestion le même jour ne doit pas
    # créer de doublon. Les lignes humaines sans URL restent libres (NULL).
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_org_verif_evidence "
    "ON organisation_verification (source, evidence_url)",
    "CREATE INDEX IF NOT EXISTS ix_org_verif_review "
    "ON organisation_verification (review)",
)


def ensure_table() -> None:
    """Idempotent : appelé au démarrage de l'API."""
    with engine.begin() as conn:
        conn.execute(text(DDL))
        for statement in MIGRATIONS:
            conn.execute(text(statement))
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
    """Preuve saisie par un humain : elle est confirmée d'emblée."""
    query = """
    INSERT INTO organisation_verification
        (organisation, checked_on, source, result, evidence_url, confidence,
         notes, origin, review)
    VALUES
        (:organisation, COALESCE(:checked_on, CURRENT_DATE), :source, :result,
         :evidence_url, :confidence, :notes, 'humain', 'confirme')
    RETURNING id, organisation, checked_on, source, result, evidence_url,
              confidence, notes, origin, review, published_on, matched_name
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

    return _serialise(row)


def create_proposal(
    organisation: str,
    source: str,
    evidence_url: str,
    confidence: int,
    published_on: date | None = None,
    matched_name: str | None = None,
    notes: str | None = None,
) -> dict | None:
    """Proposition du robot. `None` si cette URL est déjà connue."""
    query = """
    INSERT INTO organisation_verification
        (organisation, source, result, evidence_url, confidence, notes,
         origin, review, published_on, matched_name)
    VALUES
        (:organisation, :source, :result, :evidence_url, :confidence, :notes,
         'robot', 'propose', :published_on, :matched_name)
    ON CONFLICT (source, evidence_url) DO NOTHING
    RETURNING id, organisation, checked_on, source, result, evidence_url,
              confidence, notes, origin, review, published_on, matched_name
    """

    with engine.begin() as conn:
        row = conn.execute(
            text(query),
            {
                "organisation": organisation.strip(),
                "source": source,
                "result": RESULTAT_ROBOT,
                "evidence_url": evidence_url,
                "confidence": confidence,
                "notes": (notes or "").strip() or None,
                "published_on": published_on,
                "matched_name": (matched_name or "").strip() or None,
            },
        ).mappings().first()

    return _serialise(row) if row else None


def review_record(record_id: int, decision: str, result: str | None = None) -> dict:
    """Valide ou rejette une proposition. Seules les propositions bougent.

    Confirmer une détection robotique, c'est affirmer « cette organisation
    publie bien ailleurs » : le résultat devient donc `parti_concurrent`, sauf
    si l'humain précise autre chose (`actif_ailleurs`, `ferme`…).
    """
    if decision not in DECISIONS:
        raise ValueError(f"Décision inconnue : {decision}")

    if result is not None and result not in RESULTATS:
        raise ValueError(f"Résultat inconnu : {result}")

    new_result = result
    if decision == "confirme" and new_result is None:
        new_result = "parti_concurrent"

    query = """
    UPDATE organisation_verification
    SET review = :decision,
        result = COALESCE(:result, result)
    WHERE id = :id AND review = 'propose'
    RETURNING id, organisation, checked_on, source, result, evidence_url,
              confidence, notes, origin, review, published_on, matched_name
    """

    with engine.begin() as conn:
        row = conn.execute(
            text(query),
            {"id": record_id, "decision": decision, "result": new_result},
        ).mappings().first()

    if row is None:
        raise LookupError(
            "Preuve introuvable, ou déjà traitée (seules les propositions "
            "peuvent être validées)."
        )

    return _serialise(row)


def _serialise(row) -> dict:
    record = dict(row)
    record["checked_on"] = record["checked_on"].isoformat()
    if record.get("published_on") is not None:
        record["published_on"] = record["published_on"].isoformat()
    return record


def list_records(
    limit: int = 200,
    day: date | None = None,
    review: str | None = None,
) -> list[dict]:
    """Les rejets sont exclus par défaut : ils ne polluent pas l'écran."""
    query = """
    SELECT id, organisation, checked_on, source, result, evidence_url,
           confidence, notes, origin, review, published_on, matched_name
    FROM organisation_verification
    WHERE (:day IS NULL OR checked_on = :day)
      AND (:review IS NULL OR review = :review)
      AND (:review IS NOT NULL OR review <> 'rejete')
    ORDER BY checked_on DESC, created_at DESC
    LIMIT :limit
    """

    with engine.connect() as conn:
        rows = conn.execute(
            text(query), {"day": day, "limit": limit, "review": review}
        ).mappings().all()

    return [_serialise(row) for row in rows]


def daily_summary(days: int = 30) -> list[dict]:
    """Une entrée par jour où au moins une preuve confirmée a été enregistrée."""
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
    WHERE review = 'confirme'
      AND checked_on >= CURRENT_DATE - :days
    GROUP BY checked_on
    ORDER BY checked_on DESC
    """

    with engine.connect() as conn:
        rows = conn.execute(text(query), {"days": days}).mappings().all()

    return [
        {**dict(row), "checked_on": row["checked_on"].isoformat()} for row in rows
    ]


def totals() -> dict:
    """KPI de pilotage : seules les preuves confirmées comptent comme pertes."""
    query = """
    SELECT
        COUNT(*) FILTER (WHERE review = 'confirme') AS preuves,
        COUNT(DISTINCT organisation)
            FILTER (WHERE review = 'confirme') AS organisations,
        COUNT(DISTINCT checked_on)
            FILTER (WHERE review = 'confirme') AS jours,
        COUNT(*) FILTER (WHERE review = 'confirme'
                           AND result = 'parti_concurrent') AS partis,
        COUNT(*) FILTER (WHERE review = 'confirme'
                           AND result = 'inconnu') AS a_qualifier,
        COUNT(*) FILTER (WHERE review = 'propose') AS a_valider,
        COUNT(*) FILTER (WHERE review = 'rejete') AS rejetes
    FROM organisation_verification
    """

    with engine.connect() as conn:
        row = conn.execute(text(query)).mappings().one()

    return {key: int(value or 0) for key, value in dict(row).items()}


def current_status() -> pd.DataFrame:
    """Dernière preuve confirmée connue par organisation."""
    query = """
    SELECT DISTINCT ON (lower(organisation))
        organisation, checked_on, source, result, evidence_url, confidence
    FROM organisation_verification
    WHERE review = 'confirme'
    ORDER BY lower(organisation), checked_on DESC, created_at DESC
    """

    with engine.connect() as conn:
        return pd.read_sql(text(query), conn)


def known_evidence_urls(source: str) -> set[str]:
    """URL déjà enregistrées pour cette source, tous statuts confondus.

    Évite de re-télécharger une annonce connue : le robot ne paie le réseau
    que pour ce qu'il n'a jamais vu.
    """
    query = """
    SELECT evidence_url
    FROM organisation_verification
    WHERE source = :source AND evidence_url IS NOT NULL
    """

    with engine.connect() as conn:
        return {
            row[0] for row in conn.execute(text(query), {"source": source})
        }


def portfolio_organisations() -> pd.DataFrame:
    """Organisations du portefeuille, avec leur silence observé.

    Requête volontairement légère : `build_client_scores()` charge tout
    l'historique d'interactions et n'a pas sa place dans une boucle réseau.
    """
    query = """
    SELECT organisation, derniere_activite, jours_inactivite
    FROM client_reactivation_realtime
    WHERE organisation IS NOT NULL AND organisation <> ''
    ORDER BY jours_inactivite DESC
    """

    with engine.connect() as conn:
        return pd.read_sql(text(query), conn)
