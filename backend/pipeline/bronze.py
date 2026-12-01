"""Zone bronze : conserver le brut, en ajout seul.

Chaque enregistrement source est aplati dans un schéma générique commun à
toutes les verticales (partie, événement, date, charge utile). Le JSON complet
est conservé dans `payload_json` après retrait des champs sensibles. Une
ingestion produit un dossier `run_id=...` : elle ne réécrit jamais l'existant.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from . import lake
from .config import SOURCES, bronze_dir, ensure_dirs, runs_dir

BRONZE_COLUMNS = [
    "source_ref",
    "event_type",
    "party_name",
    "party_source_id",
    "occurred_on",
    "closing_on",
    "title",
    "category",
    "location",
    "description_text",
    "is_active",
    "source_url",
    "unit_value",
    "payload_json",
    "row_hash",
    "ingested_at",
]


@dataclass
class IngestReport:
    run_id: str
    tenant_id: str
    source: str
    rows_read: int
    rows_written: int
    rows_rejected: int
    files_written: list[str]
    skipped: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "tenant_id": self.tenant_id,
            "source": self.source,
            "rows_read": self.rows_read,
            "rows_written": self.rows_written,
            "rows_rejected": self.rows_rejected,
            "files_written": len(self.files_written),
            "skipped": self.skipped,
        }


def _first(record: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = record.get(key)
        if value not in (None, ""):
            return value
    return None


def _party_fields(record: dict[str, Any]) -> tuple[str | None, str | None]:
    employer = record.get("employer") or {}
    if not isinstance(employer, dict):
        employer = {}
    name = _first(
        record,
        "party_name",
        "organisation",
        "organization",
        "company",
        "employer_name",
    ) or _first(employer, "companyName", "name", "company_name")
    source_id = _first(record, "party_source_id") or _first(
        employer, "id", "employerId", "company_id"
    )
    return (
        str(name).strip() if name not in (None, "") else None,
        str(source_id).strip() if source_id not in (None, "") else None,
    )


def normalize_record(
    record: dict[str, Any],
    *,
    tenant_id: str,
    source: str,
    ingested_at: datetime,
) -> dict[str, Any] | None:
    """Transforme un enregistrement source en ligne bronze générique.

    Un événement sans employeur identifiable est conservé : l'archive contient
    5 924 fiches de ce type, et les compter est nécessaire pour retrouver les
    18 285 fiches uniques. Il reste sans partie (`party_name = NULL`) et ne
    participe donc à aucun agrégat par client.
    """

    party_name, party_source_id = _party_fields(record)
    source_ref = _first(record, "source_ref", "number", "id", "reference_id", "reference")
    if not party_name and not source_ref:
        return None
    if source_ref in (None, ""):
        source_ref = lake.sha1_json(record)[:16]

    occurred_raw = _first(
        record,
        "occurred_on",
        "posted_date",
        "date_publication",
        "publication_date",
        "date",
    )
    closing_raw = _first(
        record,
        "closing_on",
        "closing_date",
        "deadline",
        "date_limite",
        "date_fin",
    )

    payload = lake.scrub(record)
    return {
        "source_ref": str(source_ref),
        "event_type": str(
            _first(record, "event_type") or SOURCES[source]["event_type"]
        ),
        "party_name": party_name,
        "party_source_id": party_source_id,
        "occurred_on": lake.parse_date(occurred_raw),
        "closing_on": lake.parse_date(closing_raw),
        "title": (_first(record, "title", "titre") or None),
        "category": (_first(record, "category", "categorie", "secteur") or None),
        "location": (_first(record, "location", "ville", "city") or None),
        "description_text": _first(record, "description_text", "description") or None,
        "is_active": bool(record.get("is_active", True)),
        "source_url": _first(record, "source_url", "url") or None,
        "unit_value": _first(record, "unit_value", "montant", "montant_fcfa"),
        "payload_json": lake.stable_json(payload),
        "row_hash": lake.sha1_json(payload),
        "ingested_at": ingested_at,
    }


def _anno(value: Any) -> str:
    if value in (None, ""):
        return "inconnu"
    text = str(value)
    return text[:4] if text[:4].isdigit() else "inconnu"


def ingest_records(
    records: Iterable[dict[str, Any]],
    *,
    tenant_id: str,
    source: str,
    input_digest: str | None = None,
    run_label: str | None = None,
) -> IngestReport:
    """Écrit un lot d'enregistrements dans le bronze, sans jamais écraser."""

    ensure_dirs()
    if source not in SOURCES:
        raise ValueError(f"Source inconnue: {source}. Valeurs: {', '.join(SOURCES)}")

    started_at = lake.utc_now()
    rows = list(records)
    normalized = [
        row
        for row in (
            normalize_record(record, tenant_id=tenant_id, source=source, ingested_at=started_at)
            for record in rows
        )
        if row is not None
    ]
    rejected = len(rows) - len(normalized)

    digest = input_digest or lake.sha1_text(
        "\n".join(sorted(row["row_hash"] for row in normalized))
    )
    run_id = lake.run_id_for(tenant_id, source, digest)

    frame = pd.DataFrame(normalized, columns=BRONZE_COLUMNS)
    if not frame.empty:
        frame["annee"] = frame["occurred_on"].map(_anno)
        # La partition est un chemin, pas une colonne : on évite le doublon
        # de nom avec la colonne dérivée par la lecture hive.
        frame["run_id"] = run_id

    files: list[Path] = []
    if not frame.empty:
        files = lake.write_partitioned_parquet(
            frame,
            bronze_dir(tenant_id, source),
            partition_cols=["annee", "run_id"],
        )

    finished_at = lake.utc_now()
    status = "success" if files or frame.empty else "skipped"
    if frame.empty and rows:
        status = "empty"
    ledger_record = {
        "run_id": run_id,
        "tenant_id": tenant_id,
        "source": source,
        "status": status,
        "started_at": started_at,
        "finished_at": finished_at,
        "rows_read": len(rows),
        "rows_written": len(frame),
        "rows_rejected": rejected,
        "input_digest": digest,
        "files_written": len(files),
        "error": None,
        "run_label": run_label,
    }
    lake.append_run_ledger(ledger_record)
    try:
        lake.upsert_pg_ingestion_run(ledger_record)
    except Exception:  # pragma: no cover - le lac reste utilisable sans Postgres
        pass

    return IngestReport(
        run_id=run_id,
        tenant_id=tenant_id,
        source=source,
        rows_read=len(rows),
        rows_written=len(frame),
        rows_rejected=rejected,
        files_written=[str(path) for path in files],
        skipped=not files and bool(frame.empty),
    )


def ingest_jsonl(
    path: Path,
    *,
    tenant_id: str,
    source: str,
) -> IngestReport:
    """Ingère un fichier JSONL complet (archive 301 Mo)."""

    if not path.is_file():
        raise FileNotFoundError(path)
    digest = lake.file_sha1(path)
    return ingest_records(
        lake.read_jsonl(path),
        tenant_id=tenant_id,
        source=source,
        input_digest=digest,
        run_label=path.name,
    )


def ingest_archive(
    *,
    jobs_path: Path,
    tenders_path: Path,
    tenant_id: str = "malibaara",
) -> list[IngestReport]:
    return [
        ingest_jsonl(jobs_path, tenant_id=tenant_id, source="jobs"),
        ingest_jsonl(tenders_path, tenant_id=tenant_id, source="tenders"),
    ]


def ingest_snapshot(
    records: list[dict[str, Any]],
    *,
    tenant_id: str,
    source: str,
    digest: str | None = None,
) -> IngestReport:
    """Ingère un snapshot de synchronisation (offres actives, AO actives)."""

    return ingest_records(
        records,
        tenant_id=tenant_id,
        source=source,
        input_digest=digest,
        run_label="sync",
    )


def bronze_stats(tenant_id: str | None = None) -> list[dict[str, Any]]:
    """Volumétrie des exécutions, lue dans le journal (pas dans les faits)."""

    ledger = runs_dir() / "ingestion_run.parquet"
    if not ledger.exists():
        return []
    df = pd.read_parquet(ledger)
    if tenant_id:
        df = df[df["tenant_id"].astype(str) == tenant_id]
    if df.empty:
        return []
    grouped = (
        df.groupby(["tenant_id", "source", "status"], dropna=False)
        .agg(
            runs=("run_id", "count"),
            rows_read=("rows_read", "sum"),
            rows_written=("rows_written", "sum"),
            rows_rejected=("rows_rejected", "sum"),
            last_run=("finished_at", "max"),
        )
        .reset_index()
    )
    return grouped.to_dict(orient="records")


def ingest_lines(path: Path, *, tenant_id: str, source: str) -> IngestReport:
    """Alias explicite pour les scripts d'import manuel."""

    return ingest_jsonl(path, tenant_id=tenant_id, source=source)


if __name__ == "__main__":  # pragma: no cover
    root = Path(__file__).resolve().parents[2]
    reports = ingest_archive(
        jobs_path=root / "data" / "backfill" / "jobs.jsonl",
        tenders_path=root / "data" / "backfill" / "tenders.jsonl",
    )
    for report in reports:
        print(json.dumps(report.as_dict(), ensure_ascii=False))
