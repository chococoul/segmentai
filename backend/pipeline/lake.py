"""Primitives du lac de données : hachage, nettoyage, Parquet, journal d'exécution.

Le lac est *append-only*. Un fichier écrit n'est jamais réécrit : une nouvelle
ingestion crée un nouveau `run_id`. La seule exception est le journal
`ingestion_run`, qui est un index de métadonnées dédupliqué par `run_id`.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import duckdb
import pandas as pd
from sqlalchemy import text

from app.database import engine
from app.services.dates_fr import parse_date_fr

from .config import DEFAULT_TENANT, LAKE_DIR, ensure_dirs, runs_dir

# Champs qui ne doivent jamais entrer dans le lac, même dans le JSON brut.
# L'API publique expose parfois le mot de passe chiffré de l'employeur dans
# les détails d'archive (constat du plan directeur, §17).
SENSITIVE_KEYS = re.compile(
    r"(?i)(password|passwd|mot_de_passe|motdepasse|hash|token|secret|api[_-]?key|"
    r"private[_-]?key|session|cookie|authorization)"
)

SCRUBBED = "[supprimé]"


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def sha1_text(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()


def stable_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha1_json(value: Any) -> str:
    return sha1_text(stable_json(value))


def file_sha1(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def run_id_for(tenant_id: str, source: str, input_digest: str) -> str:
    """Identifiant stable : rejouer le même fichier ne crée pas de doublon."""

    return sha1_text(f"{tenant_id}|{source}|{input_digest}")[:20]


def scrub(value: Any) -> Any:
    """Retire récursivement les champs sensibles d'une charge JSON."""

    if isinstance(value, dict):
        return {
            key: SCRUBBED if SENSITIVE_KEYS.search(str(key)) else scrub(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [scrub(item) for item in value]
    return value


def parse_date(value: Any) -> str | None:
    """Convertit une date ISO ou française en `YYYY-MM-DD`."""

    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text_value = str(value).strip()
    if not text_value:
        return None
    # ISO d'abord (2026-10-27, 2026-10-27T00:00:00Z).
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", text_value)
    if match:
        return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"
    parsed = parse_date_fr(text_value)
    return parsed.isoformat() if parsed else None


def read_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with path.open("r", encoding="utf-8-sig") as handle:
        for line_no, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as exc:  # pragma: no cover - fichier corrompu
                raise ValueError(f"{path}:{line_no}: JSON invalide ({exc})") from exc


def write_parquet(df: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False, engine="pyarrow", compression="zstd")
    return path


def write_partitioned_parquet(
    df: pd.DataFrame,
    base: Path,
    partition_cols: list[str],
) -> list[Path]:
    """Écrit un Parquet par combinaison de partitions (sans réécrire l'existant).

    `base` est le dossier `.../source=jobs` ; les partitions sont ajoutées au
    chemin (`annee=2026/run_id=.../data.parquet`).
    """

    written: list[Path] = []
    if df.empty:
        return written

    grouped = df.groupby(partition_cols, dropna=False)
    for keys, chunk in grouped:
        if not isinstance(keys, tuple):
            keys = (keys,)
        path = base
        for column, value in zip(partition_cols, keys, strict=True):
            path = path / f"{column}={value}"
        path = path / "data.parquet"
        if path.exists():
            # Append-only : ne jamais écraser une partition existante.
            continue
        write_parquet(chunk.drop(columns=partition_cols), path)
        written.append(path)
    return written


def append_run_ledger(record: dict[str, Any]) -> Path:
    """Ajoute une exécution au journal Parquet (dédupliqué par `run_id`)."""

    ensure_dirs()
    ledger = runs_dir() / "ingestion_run.parquet"
    new = pd.DataFrame([record])
    if ledger.exists():
        existing = pd.read_parquet(ledger)
        if record["run_id"] in set(existing["run_id"].astype(str)):
            return ledger
        new = pd.concat([existing, new], ignore_index=True)
    write_parquet(new, ledger)
    return ledger


def upsert_pg_ingestion_run(record: dict[str, Any]) -> None:
    """Miroir PostgreSQL du journal, pour l'API et les requêtes de contrôle."""

    columns = [
        "run_id",
        "tenant_id",
        "source",
        "status",
        "started_at",
        "finished_at",
        "rows_read",
        "rows_written",
        "rows_rejected",
        "files_written",
        "input_digest",
        "error",
    ]
    payload = {key: record.get(key) for key in columns}
    placeholders = ", ".join(f":{key}" for key in columns)
    with engine.begin() as conn:
        conn.execute(text(f"DELETE FROM ingestion_run WHERE run_id = :run_id"), {"run_id": record["run_id"]})
        conn.execute(
            text(
                f"INSERT INTO ingestion_run ({', '.join(columns)}) "
                f"VALUES ({placeholders})"
            ),
            payload,
        )


def duckdb_connect(read_only: bool = False) -> duckdb.DuckDBPyConnection:
    from .config import DUCKDB_FILE

    DUCKDB_FILE.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(DUCKDB_FILE), read_only=read_only)


def run_sql(sql: str) -> pd.DataFrame:
    """Exécute une requête DuckDB et renvoie un DataFrame."""

    with duckdb_connect() as conn:
        return conn.execute(sql).fetch_df()


def lake_summary() -> dict[str, Any]:
    """Volumétrie du lac, utilisée par la CLI et les rapports."""

    bronze = LAKE_DIR / "bronze"
    files = list(bronze.rglob("*.parquet")) if bronze.exists() else []
    size = sum(path.stat().st_size for path in files)
    return {
        "bronze_files": len(files),
        "bronze_bytes": size,
        "bronze_mb": round(size / 1024 / 1024, 2),
        "tenants": sorted({p.parts[-4].split("=", 1)[-1] for p in files if "tenant_id=" in str(p)}),
    }


def default_tenant() -> str:
    return DEFAULT_TENANT
