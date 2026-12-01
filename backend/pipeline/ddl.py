"""Migrations versionnées du socle de données.

Le projet n'avait aucune migration : les vues et colonnes étaient créées à la
main. Ce module introduit un journal `schema_migration` et des migrations
idempotentes. Il ne supprime jamais une colonne ni une ligne métier.
"""

from __future__ import annotations

import logging

from sqlalchemy import inspect, text

from app.database import engine

logger = logging.getLogger(__name__)

TENANT_DEFAULT = "malibaara"

MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        "journal des ingestions",
        [
            """
            CREATE TABLE IF NOT EXISTS ingestion_run (
                run_id          text PRIMARY KEY,
                tenant_id       text NOT NULL DEFAULT 'malibaara',
                source          text NOT NULL,
                status          text NOT NULL,
                started_at      timestamp,
                finished_at     timestamp,
                rows_read       integer NOT NULL DEFAULT 0,
                rows_written    integer NOT NULL DEFAULT 0,
                rows_rejected   integer NOT NULL DEFAULT 0,
                files_written   integer NOT NULL DEFAULT 0,
                input_digest    text,
                error           text
            )
            """,
            "CREATE INDEX IF NOT EXISTS ix_ingestion_run_tenant_source "
            "ON ingestion_run (tenant_id, source, finished_at DESC)",
        ],
    ),
    (
        2,
        "référentiel des tenants",
        [
            """
            CREATE TABLE IF NOT EXISTS tenant (
                tenant_id   text PRIMARY KEY,
                label       text NOT NULL,
                vertical    text NOT NULL,
                config_file text NOT NULL,
                actif       boolean NOT NULL DEFAULT true,
                cree_le     timestamp NOT NULL DEFAULT now()
            )
            """,
            """
            INSERT INTO tenant (tenant_id, label, vertical, config_file)
            VALUES
                ('malibaara', 'Malibaara / D3K', 'malibaara', 'verticals/malibaara.yaml'),
                ('ecommerce', 'Démo e-commerce', 'ecommerce', 'verticals/ecommerce.yaml'),
                ('cabinet', 'Démo cabinet', 'cabinet', 'verticals/cabinet.yaml')
            ON CONFLICT (tenant_id) DO NOTHING
            """,
        ],
    ),
    (
        3,
        "publications : clé naturelle et rattachement tenant",
        [
            "ALTER TABLE publications ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT 'malibaara'",
            "ALTER TABLE publications ADD COLUMN IF NOT EXISTS reference_id text",
            "ALTER TABLE publications ADD COLUMN IF NOT EXISTS content_key text",
            "ALTER TABLE publications ADD COLUMN IF NOT EXISTS source_run_id text",
            "ALTER TABLE publications ADD COLUMN IF NOT EXISTS first_seen_at timestamp NOT NULL DEFAULT now()",
            "ALTER TABLE publications ADD COLUMN IF NOT EXISTS last_seen_at timestamp NOT NULL DEFAULT now()",
            "ALTER TABLE publications ADD COLUMN IF NOT EXISTS is_active boolean NOT NULL DEFAULT true",
            """
            UPDATE publications
            SET content_key = md5(
                coalesce(lower(trim(nom_entreprise)), '') || '|' ||
                coalesce(date_publication_date::text, '') || '|' ||
                coalesce(lower(trim(titre)), '')
            )
            WHERE content_key IS NULL
            """,
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_publications_content_key "
            "ON publications (content_key) WHERE content_key IS NOT NULL",
            "CREATE INDEX IF NOT EXISTS ix_publications_tenant_active "
            "ON publications (tenant_id, is_active, date_publication_date DESC)",
        ],
    ),
    (
        4,
        "tenders : clé naturelle et rattachement tenant",
        [
            "ALTER TABLE tenders ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT 'malibaara'",
            "ALTER TABLE tenders ADD COLUMN IF NOT EXISTS reference_id text",
            "ALTER TABLE tenders ADD COLUMN IF NOT EXISTS content_key text",
            "ALTER TABLE tenders ADD COLUMN IF NOT EXISTS source_run_id text",
            "ALTER TABLE tenders ADD COLUMN IF NOT EXISTS first_seen_at timestamp NOT NULL DEFAULT now()",
            "ALTER TABLE tenders ADD COLUMN IF NOT EXISTS last_seen_at timestamp NOT NULL DEFAULT now()",
            "ALTER TABLE tenders ADD COLUMN IF NOT EXISTS is_active boolean NOT NULL DEFAULT true",
            """
            UPDATE tenders
            SET content_key = md5(
                coalesce(url, '') || '|' ||
                coalesce(lower(trim(organization)), '') || '|' ||
                coalesce(publication_date, '') || '|' ||
                coalesce(lower(trim(title)), '')
            )
            WHERE content_key IS NULL
            """,
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_tenders_content_key "
            "ON tenders (content_key) WHERE content_key IS NOT NULL",
            "CREATE INDEX IF NOT EXISTS ix_tenders_tenant_active "
            "ON tenders (tenant_id, is_active, created_at DESC)",
        ],
    ),
    (
        5,
        "tenant_id sur les tables opérationnelles",
        [
            f"ALTER TABLE contrats ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '{TENANT_DEFAULT}'",
            f"ALTER TABLE client_loss_history ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '{TENANT_DEFAULT}'",
            f"ALTER TABLE client_notes ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '{TENANT_DEFAULT}'",
            f"ALTER TABLE client_campaigns ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '{TENANT_DEFAULT}'",
            f"ALTER TABLE client_reactivation_history ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '{TENANT_DEFAULT}'",
            f"ALTER TABLE organisation_verification ADD COLUMN IF NOT EXISTS tenant_id text NOT NULL DEFAULT '{TENANT_DEFAULT}'",
            "CREATE INDEX IF NOT EXISTS ix_contrats_tenant ON contrats (tenant_id, date_fin)",
            "CREATE INDEX IF NOT EXISTS ix_client_notes_tenant ON client_notes (tenant_id, organisation)",
        ],
    ),
]


def _existing_tables() -> set[str]:
    return set(inspect(engine).get_table_names())


def _column_names(table: str) -> set[str]:
    return {column["name"] for column in inspect(engine).get_columns(table)}


def _apply_migration(version: int, label: str, statements: list[str]) -> bool | None:
    """Applique une migration.

    Retourne `True` si elle vient d'être appliquée, `False` si elle l'était
    déjà, `None` si elle est bloquée par les droits (table appartenant à un
    autre rôle). Une migration bloquée n'est pas enregistrée : un
    administrateur peut la rejouer après avoir transféré la propriété.
    """

    tables = _existing_tables()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS schema_migration (
                    version     integer PRIMARY KEY,
                    label       text NOT NULL,
                    applied_at  timestamp NOT NULL DEFAULT now()
                )
                """
            )
        )
        already = conn.execute(
            text("SELECT 1 FROM schema_migration WHERE version = :version"),
            {"version": version},
        ).scalar()
        if already:
            return False

        for statement in statements:
            # Les migrations opérationnelles ne s'appliquent qu'aux tables
            # présentes sur cette installation.
            table = None
            match = statement.strip().split()
            if len(match) > 2 and match[0].upper() == "ALTER" and match[1].upper() == "TABLE":
                table = match[2]
            if table and table not in tables:
                logger.info("Migration %s : table %s absente, étape ignorée", version, table)
                continue
            try:
                conn.execute(text(statement))
            except Exception as exc:  # pragma: no cover - dépend de l'état local
                message = str(exc).lower()
                if "propriétaire" in message or "owner" in message or "insufficientprivilege" in message:
                    logger.warning(
                        "Migration %s (%s) en attente : le rôle applicatif ne possède "
                        "pas les tables historiques. Voir migrations/001_legacy_owner.sql.",
                        version,
                        label,
                    )
                    conn.rollback()
                    return None
                logger.warning("Migration %s : %s", version, exc)
                raise

        conn.execute(
            text(
                "INSERT INTO schema_migration (version, label) VALUES (:version, :label)"
            ),
            {"version": version, "label": label},
        )
    logger.info("Migration %s appliquée : %s", version, label)
    return True


def ensure_schema() -> dict[str, list[int]]:
    """Applique les migrations manquantes.

    Retourne les versions appliquées et celles qui attendent un propriétaire.
    """

    applied: list[int] = []
    blocked: list[int] = []
    for version, label, statements in MIGRATIONS:
        result = _apply_migration(version, label, statements)
        if result is True:
            applied.append(version)
        elif result is None:
            blocked.append(version)
    return {"applied": applied, "blocked": blocked}


def check_schema() -> dict[str, bool]:
    tables = _existing_tables()
    return {
        "ingestion_run": "ingestion_run" in tables,
        "tenant": "tenant" in tables,
        "publications_clean_key": "content_key" in _column_names("publications")
        if "publications" in tables
        else False,
    }


if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.INFO)
    print(ensure_schema())
