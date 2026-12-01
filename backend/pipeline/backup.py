"""Sauvegarde de SegmentAI : base PostgreSQL + lac Parquet.

Chaque sauvegarde vit dans son propre horodatage, avec un manifeste qui
releve les comptes avant operation : c'est ce manifeste que la restauration
devra retrouver a l'identique.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, r"C:\Users\Awa\Documents\CIAR\Segmentation clients\segmentai\backend")

from sqlalchemy import text

from app.config import DATABASE_URL
from app.database import engine
from pipeline.config import BACKUP_DIR, LAKE_DIR, WAREHOUSE_DIR

PG_BIN = Path(r"C:\Program Files\PostgreSQL\18\bin")

# Comptes releves avant sauvegarde et compares apres restauration.
# Une restauration qui ne retombe pas sur ces chiffres n'est pas une
# restauration : c'est un fichier qui s'ouvre.
TABLES = [
    "publications",
    "tenders",
    "publications_archive",
    "tenders_archive",
    "contrats",
    "client_notes",
    "client_reactivation_history",
    "client_campaigns",
    "organisation_verification",
    "sync_logs",
    "ingestion_run",
    "schema_migration",
    "tenant",
]


def snapshot() -> dict:
    """Comptes + empreintes de la base, pour comparaison ulterieure."""

    out: dict = {"tables": {}, "vues": [], "owners": {}}
    with engine.connect() as conn:
        for table in TABLES:
            try:
                out["tables"][table] = conn.execute(
                    text(f"select count(*) from {table}")
                ).scalar()
            except Exception:
                out["tables"][table] = None

        out["vues"] = sorted(
            row[0]
            for row in conn.execute(
                text(
                    "select table_name from information_schema.tables "
                    "where table_schema='public' and table_type='VIEW'"
                )
            ).fetchall()
        )

        out["owners"] = {
            row[0]: row[1]
            for row in conn.execute(
                text(
                    "select tablename, tableowner from pg_tables "
                    "where schemaname='public' order by tablename"
                )
            ).fetchall()
        }

        out["migrations"] = [
            row[0]
            for row in conn.execute(
                text("select version from schema_migration order by version")
            ).fetchall()
        ]

        out["cles_null"] = {
            "publications": conn.execute(
                text("select count(*) from publications where content_key is null")
            ).scalar(),
            "tenders": conn.execute(
                text("select count(*) from tenders where content_key is null")
            ).scalar(),
        }

    return out


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def folder_size(path: Path) -> tuple[int, int]:
    if not path.exists():
        return 0, 0
    files = [p for p in path.rglob("*") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def main() -> int:
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    target = BACKUP_DIR / stamp
    target.mkdir(parents=True, exist_ok=True)

    print(f"Sauvegarde -> {target}\n")

    # --- 1. Base PostgreSQL (format custom : compressible, restaurable ---)
    before = snapshot()
    print("=== comptes avant ===")
    for table, count in before["tables"].items():
        print(f"   {table:32} {count}")

    dump = target / "segmentai.dump"
    # PGPASSWORD via environnement : le mot de passe ne doit jamais
    # apparaitre dans la ligne de commande ni dans les journaux.
    from urllib.parse import urlparse

    parsed = urlparse(DATABASE_URL)
    env = dict(__import__("os").environ)
    env["PGPASSWORD"] = parsed.password or ""

    cmd = [
        str(PG_BIN / "pg_dump.exe"),
        "-h", parsed.hostname or "localhost",
        "-p", str(parsed.port or 5432),
        "-U", parsed.username,
        "-d", parsed.path.lstrip("/"),
        "-Fc",
        "-f", str(dump),
        "--no-owner",       # la base de test n'aura pas les memes roles
        "--no-privileges",  # idem : evite les erreurs a la restauration
    ]
    print("\n=== pg_dump ===")
    print("   " + " ".join(cmd[:-2] + ["-f", "<fichier>"]))
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        print("   ECHEC pg_dump")
        print(proc.stderr[:2000])
        return 1
    if proc.stderr.strip():
        print("   avertissements :", proc.stderr.strip()[:500])
    print(f"   OK  {dump.name}  {dump.stat().st_size/1024/1024:.1f} Mo")

    # Verification immediate : l'archive doit etre lisible et lister les tables.
    print("\n=== verification de l'archive (pg_restore --list) ===")
    lst = subprocess.run(
        [str(PG_BIN / "pg_restore.exe"), "--list", str(dump)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if lst.returncode != 0:
        print("   ECHEC : archive illisible")
        print(lst.stderr[:2000])
        return 1
    entries = [l for l in lst.stdout.splitlines() if l.strip()]
    listed_tables = [l for l in entries if "TABLE DATA" in l]
    listed_views = [l for l in entries if "VIEW" in l and "SEQUENCE" not in l]
    print(f"   lisible : {len(entries)} entrees")
    print(f"   TABLE DATA : {len(listed_tables)}  (14 attendues)")
    print(f"   VUES       : {len(listed_views)}  (9 attendues)")

    # --- 2. Le lac Parquet ----------------------------------------------
    # Bronze append-only : c'est l'historique, il n'est pas regenerable
    # sans re-scanner les sources. On le copie tel quel.
    print("\n=== lac Parquet ===")
    lake_target = target / "lake"
    n, size = folder_size(LAKE_DIR)
    print(f"   copie de {n} fichiers, {size/1024/1024:.1f} Mo ...", end=" ")
    if lake_target.exists():
        shutil.rmtree(lake_target)
    shutil.copytree(LAKE_DIR, lake_target)
    n2, size2 = folder_size(lake_target)
    print(f"OK ({n2} fichiers, {size2/1024/1024:.1f} Mo)")
    assert n == n2 and size == size2, "la copie du lac est incomplète"

    # --- 3. Entrepot DuckDB ---------------------------------------------
    # Regenerable par dbt, mais inutilement long a recomposer : on le prend.
    wh_target = target / "warehouse"
    n, size = folder_size(WAREHOUSE_DIR)
    print(f"   entrepot : {n} fichiers, {size/1024/1024:.1f} Mo ...", end=" ")
    if WAREHOUSE_DIR.exists():
        if wh_target.exists():
            shutil.rmtree(wh_target)
        shutil.copytree(WAREHOUSE_DIR, wh_target)
    print("OK")

    # --- 4. Manifeste ----------------------------------------------------
    after = snapshot()
    assert before == after, "la base a bouge pendant la sauvegarde !"

    manifest = {
        "realise_le": datetime.now().isoformat(timespec="seconds"),
        "base": parsed.path.lstrip("/"),
        "hote": f"{parsed.hostname}:{parsed.port or 5432}",
        "role": parsed.username,
        "comptes": before,
        "fichiers": {
            "segmentai.dump": {
                "octets": dump.stat().st_size,
                "sha256": sha256(dump),
            },
            "lake": {"fichiers": n2, "octets": size2},
            "warehouse": {"fichiers": folder_size(wh_target)[0],
                          "octets": folder_size(wh_target)[1]},
        },
        "pg_dump": "18.x format custom (-Fc), --no-owner --no-privileges",
    }
    (target / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\n=== manifeste ===")
    print(f"   {target / 'manifest.json'}")
    print(f"   sha256 dump : {manifest['fichiers']['segmentai.dump']['sha256'][:32]}...")

    total = sum(p.stat().st_size for p in target.rglob("*") if p.is_file())
    print(f"\nTOTAL : {total/1024/1024:.1f} Mo dans {target}")

    # Le manifeste sert a la restauration : on le copie aussi a part, pour
    # qu'un oubli du dossier n'empeche pas de verifier.
    (BACKUP_DIR / "derniere_sauvegarde.json").write_text(
        json.dumps({"chemin": str(target), **manifest}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"   pointeur : {BACKUP_DIR / 'derniere_sauvegarde.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
