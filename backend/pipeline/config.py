"""Chemins et paramètres du pipeline de données.

Un seul endroit porte l'emplacement du lac de données. Les scripts, dbt et
les tests lisent ces valeurs : déplacer le lac ne demande pas de modifier
cinq fichiers.
"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_DIR / "backend"

# Le lac peut être déplacé (disque externe, machine de démonstration) sans
# toucher au code.
LAKE_DIR = Path(os.getenv("SEGMENTAI_LAKE_DIR", PROJECT_DIR / "data" / "lake"))
WAREHOUSE_DIR = Path(
    os.getenv("SEGMENTAI_WAREHOUSE_DIR", PROJECT_DIR / "data" / "warehouse")
)
BACKUP_DIR = Path(os.getenv("SEGMENTAI_BACKUP_DIR", PROJECT_DIR / "data" / "backups"))

DBT_DIR = BACKEND_DIR / "analytics"
CONFIG_DIR = BACKEND_DIR / "config"
TENANTS_FILE = CONFIG_DIR / "tenants.yaml"
VERTICALS_DIR = CONFIG_DIR / "verticals"

DUCKDB_FILE = WAREHOUSE_DIR / "segmentai.duckdb"

# Sources brutes reconnues. Une source = un dossier de bronze = un type
# d'événement par défaut.
SOURCES = {
    "jobs": {"event_type": "offre_publiee", "label": "Offres d'emploi"},
    "tenders": {"event_type": "ao_publiee", "label": "Appels d'offres"},
    "jobs_snapshot": {"event_type": "offre_publiee", "label": "Offres (synchro)"},
    "tenders_snapshot": {"event_type": "ao_publiee", "label": "AO (synchro)"},
    "events": {"event_type": "evenement", "label": "Événements génériques"},
}

DEFAULT_TENANT = "malibaara"


def ensure_dirs() -> None:
    """Crée les dossiers du lac et de l'entrepôt s'ils manquent."""

    for path in (LAKE_DIR, WAREHOUSE_DIR, BACKUP_DIR, VERTICALS_DIR):
        path.mkdir(parents=True, exist_ok=True)


def bronze_dir(tenant_id: str = DEFAULT_TENANT, source: str | None = None) -> Path:
    base = LAKE_DIR / "bronze" / f"tenant_id={tenant_id}"
    return base / f"source={source}" if source else base


def silver_dir() -> Path:
    return LAKE_DIR / "silver"


def gold_dir() -> Path:
    return LAKE_DIR / "gold"


def operational_dir() -> Path:
    return LAKE_DIR / "operational"


def runs_dir() -> Path:
    return LAKE_DIR / "_ingestion_run"


def quality_dir() -> Path:
    return LAKE_DIR / "_quality"
