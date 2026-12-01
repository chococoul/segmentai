"""Passerelles entre PostgreSQL, le lac Parquet et DuckDB.

* `export_operational` : copie les tables métier dans `operational/` pour que
  dbt les lise sans dépendre d'une extension PostgreSQL.
* `export_gold_parquet` : matérialise les martes DuckDB en Parquet.
* `export_marts_to_postgres` : publie les martes dans les tables `mart_*`
  lues par FastAPI.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

import duckdb
import pandas as pd
from sqlalchemy import text

from app.database import engine

from . import lake
from .config import DEFAULT_TENANT, LAKE_DIR, ensure_dirs, gold_dir, operational_dir

logger = logging.getLogger(__name__)

# Table PostgreSQL -> (fichier Parquet, tenant par défaut)
OPERATIONAL_TABLES: dict[str, str] = {
    "contrats": "contrats.parquet",
    "client_notes": "client_notes.parquet",
    "client_campaigns": "client_campaigns.parquet",
    "client_reactivation_history": "client_reactivation_history.parquet",
    "client_loss_history": "client_loss_history.parquet",
    "organisation_verification": "organisation_verification.parquet",
    "sync_logs": "sync_logs.parquet",
    "publications": "publications.parquet",
    "tenders": "tenders.parquet",
    "publications_archive": "publications_archive.parquet",
    "tenders_archive": "tenders_archive.parquet",
}

GOLD_TABLES = [
    "mart_portfolio",
    "mart_contracts",
    "mart_contract_usage",
    "mart_events_monthly",
    "mart_retention",
]


def export_operational() -> dict[str, int]:
    """Copie les tables opérationnelles en Parquet (lecture seule côté dbt)."""

    ensure_dirs()
    target = operational_dir()
    target.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for table, filename in OPERATIONAL_TABLES.items():
        try:
            frame = pd.read_sql(text(f"SELECT * FROM {table}"), engine)
        except Exception as exc:  # table absente sur une installation
            logger.warning("Export %s ignoré : %s", table, str(exc).splitlines()[0])
            continue
        if "tenant_id" not in frame.columns:
            frame["tenant_id"] = DEFAULT_TENANT
        lake.write_parquet(frame, target / filename)
        counts[table] = len(frame)
        logger.info("Export %s : %s lignes", table, len(frame))
    return counts


def _duckdb_export(sql: str, destination) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with lake.duckdb_connect() as conn:
        conn.execute(
            f"COPY ({sql}) TO '{destination.as_posix()}' "
            "(FORMAT PARQUET, COMPRESSION ZSTD)"
        )


def export_gold_parquet() -> dict[str, int]:
    """Écrit les martes DuckDB en Parquet dans `data/lake/gold/`."""

    ensure_dirs()
    with lake.duckdb_connect() as conn:
        existing = {
            row[0]
            for row in conn.execute(
                "select table_name from information_schema.tables where table_schema='main_gold'"
            ).fetchall()
        }
    counts: dict[str, int] = {}
    for table in GOLD_TABLES:
        if table not in existing:
            logger.warning("Marte %s absent de DuckDB", table)
            continue
        with lake.duckdb_connect() as conn:
            rows = conn.execute(f"select count(*) from main_gold.{table}").fetchone()[0]
        _duckdb_export(f"select * from main_gold.{table}", gold_dir() / f"{table}.parquet")
        counts[table] = rows
    return counts


# Les colonnes des martes publiées dans PostgreSQL. Les types sont volontairement
# simples : ce sont des tables de lecture, recalculées à chaque exécution.
MART_DDL: dict[str, str] = {
    "mart_portfolio": """
        CREATE TABLE IF NOT EXISTS mart_portfolio (
            tenant_id               text NOT NULL,
            party_id                text NOT NULL,
            organisation            text,
            first_event_on          date,
            last_event_on           date,
            total_events            bigint,
            jobs                    bigint,
            tenders                 bigint,
            active_events           bigint,
            events_90d              bigint,
            events_365d             bigint,
            days_since_last_event   integer,
            median_gap_days         double precision,
            has_contract            boolean,
            updated_at              timestamp NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, party_id)
        )
    """,
    "mart_contracts": """
        CREATE TABLE IF NOT EXISTS mart_contracts (
            tenant_id               text NOT NULL,
            contract_id             text NOT NULL,
            party_id                text,
            organisation            text,
            type                    text,
            objet                   text,
            date_debut              date,
            date_fin                date,
            jours_preavis           integer,
            statut                  text,
            valeur_totale           numeric(14,2),
            source_valeur           text,
            renouvellement          text,
            proprietaire            text,
            days_to_end             integer,
            echeance_palier         text,
            updated_at              timestamp NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, contract_id)
        )
    """,
    "mart_contract_usage": """
        CREATE TABLE IF NOT EXISTS mart_contract_usage (
            tenant_id               text NOT NULL,
            contract_id             text NOT NULL,
            party_id                text,
            organisation            text,
            events_12m              bigint,
            volume_contractuel      integer,
            usage_ratio             double precision,
            alerte_sous_usage       boolean,
            updated_at              timestamp NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, contract_id)
        )
    """,
    "mart_events_monthly": """
        CREATE TABLE IF NOT EXISTS mart_events_monthly (
            tenant_id               text NOT NULL,
            mois                    date NOT NULL,
            source                  text NOT NULL,
            events                  bigint,
            updated_at              timestamp NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, mois, source)
        )
    """,
    "mart_retention": """
        CREATE TABLE IF NOT EXISTS mart_retention (
            tenant_id               text NOT NULL,
            party_id                text NOT NULL,
            organisation            text,
            segment                 text,
            priority                text,
            action                  text,
            churn_probability       double precision,
            score                   double precision,
            score_max               double precision,
            recency_days            integer,
            frequency               bigint,
            monetary                numeric(14,2),
            ca_estime               numeric(14,2),
            rhythm_days             double precision,
            silence_ratio          double precision,
            dormant                 boolean,
            explanation             text,
            updated_at              timestamp NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id, party_id)
        )
    """,
}


def create_mart_tables() -> None:
    with engine.begin() as conn:
        for ddl in MART_DDL.values():
            conn.execute(text(ddl))


# Types grossiers assumes : ce sont des tables de lecture, on prefere un
# bigint a un integer plutot que de rater une colonne a l'import.
_TYPE_PAR_DTYPE = {
    "bool": "boolean",
    "boolean": "boolean",
    "int8": "bigint",
    "int16": "bigint",
    "int32": "bigint",
    "int64": "bigint",
    "float32": "double precision",
    "float64": "double precision",
    "datetime64[ns]": "timestamp",
    "object": "text",
    "string": "text",
}


def _reconcile_mart_schema(conn, table: str, frame: pd.DataFrame) -> list[str]:
    """Ajoute a la table les colonnes que le frame possede et elle non.

    `MART_DDL` est fige au moment de l'ecriture, dbt evolue : sans ce
    rattrapage, la moindre metrique ajoutee au modele casse l'export avec
    « la colonne X n'existe pas ». Seules des colonnes sont AJOUTEES — un
    `DROP` de marte reste interdit.
    """

    if table not in GOLD_TABLES:
        raise ValueError(f"Table hors des martes autorisees : {table}")

    existantes = {
        ligne[0]
        for ligne in conn.execute(
            text(
                "select column_name from information_schema.columns "
                "where table_schema = 'public' and table_name = :table"
            ),
            {"table": table},
        ).fetchall()
    }
    if not existantes:
        return []  # table absente : le DDL de creation s'en charge

    manquantes = [c for c in frame.columns if c not in existantes]
    for colonne in manquantes:
        type_sql = _TYPE_PAR_DTYPE.get(str(frame[colonne].dtype), "text")
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {colonne} {type_sql}"))
        logger.info("Marte %s : colonne ajoutee %s (%s)", table, colonne, type_sql)
    return manquantes


def export_marts_to_postgres() -> dict[str, int]:
    """Charge les martes dans PostgreSQL, par remplacement du tenant.

    On ne fait jamais `DROP` : la table existe, ses index aussi. Les lignes du
    tenant sont remplacées dans une transaction unique. L'historique, lui,
    reste dans le bronze.
    """

    create_mart_tables()
    counts: dict[str, int] = {}
    for table in GOLD_TABLES:
        try:
            with lake.duckdb_connect() as conn:
                frame = conn.execute(f"SELECT * FROM main_gold.{table}").fetch_df()
        except Exception as exc:  # marte absent (ex. premier passage)
            logger.warning("Marte %s absent de DuckDB : %s", table, exc)
            continue
        if frame.empty:
            counts[table] = 0
            continue
        frame = frame.drop(columns=[c for c in ("updated_at",) if c in frame.columns])
        frame["updated_at"] = datetime.now()
        with engine.begin() as conn:
            ajoutees = _reconcile_mart_schema(conn, table, frame)
            if ajoutees:
                print(
                    f"    ---  {table} : {len(ajoutees)} colonne(s) inconnue(s) "
                    f"ajoutee(s) : {', '.join(ajoutees)}"
                )
            tenants = frame["tenant_id"].dropna().unique().tolist()
            if tenants:
                conn.execute(
                    text(f"DELETE FROM {table} WHERE tenant_id = ANY(:tenants)"),
                    {"tenants": tenants},
                )
            frame.to_sql(table, conn, if_exists="append", index=False)
        counts[table] = len(frame)
        logger.info("Marte %s publié : %s lignes", table, len(frame))
    return counts


def export_all() -> dict[str, Any]:
    operational = export_operational()
    gold = export_gold_parquet()
    marts = export_marts_to_postgres()
    return {"operational": operational, "gold": gold, "marts": marts}


def read_operational(name: str) -> pd.DataFrame:
    path = operational_dir() / name
    if not path.exists():
        raise FileNotFoundError(
            f"{path} absent. Lancer `python -m pipeline.cli export` d'abord."
        )
    return pd.read_parquet(path)


def lake_presence() -> dict[str, int]:
    """Compte les fichiers par zone, pour le diagnostic."""

    result = {}
    for zone in ("bronze", "silver", "gold", "operational"):
        folder = LAKE_DIR / zone
        result[zone] = len(list(folder.rglob("*.parquet"))) if folder.exists() else 0
    return result

