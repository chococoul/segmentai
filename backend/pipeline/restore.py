"""Restauration testee de la sauvegarde SegmentAI.

Restaure dans une base JETABLE dediee, compare les comptes au manifeste
de la sauvegarde, puis supprime la base. La base live n'est jamais
touchee : ce script ne connait que la base cible qu'on lui donne.

Usage :
    python -m pipeline.restore <base_cible> [--garder]
    python -m pipeline.restore --liste
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.config import BACKUP_DIR

PG_BIN = Path(r"C:\Program Files\PostgreSQL\18\bin")

# Comptes que la restauration doit retrouver. Ce sont les tables dont le
# contenu porte : une perte silencieuse sur l'une d'elles est un echec.
CRITICAL = [
    "publications",
    "tenders",
    "publications_archive",
    "tenders_archive",
    "contrats",
    "client_notes",
    "client_reactivation_history",
    "organisation_verification",
    "sync_logs",
    "ingestion_run",
    "schema_migration",
    "tenant",
]


def latest_backup() -> Path | None:
    pointer = BACKUP_DIR / "derniere_sauvegarde.json"
    if pointer.is_file():
        data = json.loads(pointer.read_text(encoding="utf-8"))
        path = Path(data.get("chemin", ""))
        if path.is_dir():
            return path
    if not BACKUP_DIR.is_dir():
        return None
    candidates = sorted(
        (p for p in BACKUP_DIR.iterdir() if p.is_dir() and (p / "segmentai.dump").is_file()),
        key=lambda p: p.name,
    )
    return candidates[-1] if candidates else None


def pg_env() -> dict[str, str]:
    """Variables d'environnement pour les outils PostgreSQL.

    Le mot de passe passe par PGPASSWORD, jamais dans la ligne de commande.
    """
    from app.config import DATABASE_URL

    parsed = urlparse(DATABASE_URL)
    env = dict(os.environ)
    env["PGPASSWORD"] = parsed.password or ""
    env["_PG_HOST"] = parsed.hostname or "localhost"
    env["_PG_PORT"] = str(parsed.port or 5432)
    env["_PG_USER"] = parsed.username
    env["_PG_SOURCE_DB"] = parsed.path.lstrip("/")
    return env


def run_pg(tool: str, args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess:
    cmd = [
        str(PG_BIN / tool),
        "-h", env["_PG_HOST"],
        "-p", env["_PG_PORT"],
        "-U", env["_PG_USER"],
        *args,
    ]
    return subprocess.run(
        cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )


def list_backups() -> int:
    if not BACKUP_DIR.is_dir():
        print("Aucun dossier de sauvegarde.")
        return 1
    dirs = sorted(
        (p for p in BACKUP_DIR.iterdir() if p.is_dir()),
        key=lambda p: p.name,
    )
    if not dirs:
        print("Aucune sauvegarde.")
        return 1
    for d in dirs:
        dump = d / "segmentai.dump"
        size = dump.stat().st_size / 1024 / 1024 if dump.is_file() else 0
        manifest = d / "manifest.json"
        stamp = ""
        if manifest.is_file():
            m = json.loads(manifest.read_text(encoding="utf-8"))
            stamp = m.get("realise_le", "")
        print(f"  {d.name:24} {size:7.1f} Mo  {stamp}  {d}")
    latest = latest_backup()
    if latest:
        print(f"\n  derniere : {latest}")
    return 0


def counts_on(database: str, env: dict[str, str]) -> dict:
    """Comptes de la base cible, lus via psql (meme role)."""
    sql = (
        "select 'TABLE:'||tablename||':'||(xpath('/row/c/text()', "
        "query_to_xml('select count(*) as c from public.'||tablename, "
        "false,true,'')))[1]::text::bigint "
        "from pg_tables where schemaname='public' order by tablename;"
    )
    proc = run_pg(
        "psql.exe",
        ["-d", database, "-A", "-t", "-c", sql],
        env,
    )
    out: dict[str, int] = {}
    if proc.returncode != 0:
        raise RuntimeError(f"lecture de {database} impossible : {proc.stderr.strip()[:400]}")
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("TABLE:"):
            _, name, value = line.split(":", 2)
            try:
                out[name] = int(value)
            except ValueError:
                out[name] = -1
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Restaure une sauvegarde dans une base jetable.")
    parser.add_argument("base", nargs="?", help="base cible (jetable !)")
    parser.add_argument("--liste", action="store_true", help="liste les sauvegardes")
    parser.add_argument("--garder", action="store_true", help="ne pas supprimer la base cible")
    parser.add_argument("--source", help="dossier de sauvegarde (defaut : la derniere)")
    args = parser.parse_args()

    if args.liste:
        return list_backups()

    if not args.base:
        parser.error("indiquez la base cible, ou --liste")

    target = args.base
    # Garde-fou : ce script ne doit jamais viser la base live.
    env = pg_env()
    live = env["_PG_SOURCE_DB"]
    if target == live:
        print(f"REFUS : {target} est la base de production.")
        print("Restaurez dans une base jetable, pas par-dessus les donnees reelles.")
        return 2

    backup = Path(args.source) if args.source else latest_backup()
    if not backup or not (backup / "segmentai.dump").is_file():
        print("Aucune sauvegarde exploitable. Lancez d'abord : python -m pipeline.backup")
        return 1
    dump = backup / "segmentai.dump"
    print(f"sauvegarde : {backup}")
    print(f"archive    : {dump.name} ({dump.stat().st_size/1024/1024:.1f} Mo)")

    manifest_path = backup / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    attendus = manifest.get("comptes", {}).get("tables", {})
    print(f"realise le : {manifest.get('realise_le', '?')}")

    # --- 1. Creation de la base jetable ---------------------------------
    # L'admin a pu creer la base a l'avance : dans ce cas on saute la
    # creation (createdb echouerait sur les droits avant meme de voir
    # que la base existe deja).
    from sqlalchemy import text as sa_text
    from app.database import engine as app_engine

    with app_engine.connect() as conn:
        existe = conn.execute(
            sa_text("select 1 from pg_database where datname = :n"),
            {"n": target},
        ).fetchone() is not None

    print(f"\n=== 1. base cible {target} ===")
    if existe:
        print("   deja presente (creee par l'admin) — on l'utilise telle quelle")
        # On refuse d'y restaurer si elle contient deja des objets : une
        # restauration par-dessus melangerait deux etats.
        #
        # Il faut interroger la base CIBLE. `information_schema` est
        # propre a chaque base : sans ce passage par psql -d cible, on
        # compterait les objets de la production et on croirait la cible
        # pleine alors qu'elle est vide.
        probe = run_pg(
            "psql.exe",
            [
                "-d", target, "-A", "-t", "-c",
                "select count(*) from information_schema.tables "
                "where table_schema = 'public'",
            ],
            env,
        )
        if probe.returncode != 0:
            print("   impossible d'interroger la base cible :")
            print("  ", (probe.stderr or "").strip()[:400])
            return 1
        n_objets = int((probe.stdout or "0").strip() or 0)
        if n_objets:
            print(f"   ATTENTION : elle contient deja {n_objets} objet(s) public.")
            print("   Restauration par-dessus risque de melanger deux etats.")
            print("   Preferer un nom vierge, ou vider la base d'abord :")
            print(f"      DROP DATABASE {target};")
            print("   puis demander un CREATE nouveau a l'admin.")
            return 1
        print("   schema public vide — restauration propre possible")
    else:
        proc = run_pg("createdb.exe", [target], env)
        if proc.returncode != 0:
            err = (proc.stderr or "").strip()
            print("   ECHEC createdb")
            print("  ", err[:500])
            if "exists" in err or "existe" in err:
                print(f"\n   La base {target} existe deja. Choisissez un autre nom,")
                print("   ou supprimez-la : DROP DATABASE " + target + ";")
            elif "permission" in err or "droit" in err or "denied" in err:
                print("\n   Le role applicatif n'a pas le droit de creer une base.")
                print("   Faites creer la base par un admin (pgAdmin, en postgres) :")
                print(f"      CREATE DATABASE {target};")
                print("   puis relancez cette commande.")
            return 1
        print("   OK")

    try:
        # --- 2. Restauration --------------------------------------------
        print(f"\n=== 2. restauration dans {target} ===")
        proc = run_pg(
            "pg_restore.exe",
            ["-d", target, "--no-owner", "--no-privileges", "--verbose", str(dump)],
            env,
        )
        # pg_restore sort code 1 s'il y a des avertissements non fatals
        # (objets manquants, droits) : on juge sur les erreurs reelles.
        stderr = (proc.stderr or "").strip()
        erreurs = [
            l for l in stderr.splitlines()
            if "ERROR" in l.upper() and "does not exist" not in l.lower()
        ]
        if proc.returncode not in (0, 1) or erreurs:
            print("   ECHEC pg_restore (code", proc.returncode, ")")
            for l in erreurs[:20]:
                print("   ", l[:300])
            if not erreurs:
                print(stderr[:1500])
            return 1
        avertissements = len([l for l in stderr.splitlines() if "WARNING" in l.upper()])
        print(f"   OK (code {proc.returncode}, {avertissements} avertissement(s))")
        if avertissements:
            for l in [l for l in stderr.splitlines() if "WARNING" in l.upper()][:5]:
                print("     ", l[:250])

        # --- 3. Verification des comptes ---------------------------------
        print(f"\n=== 3. verification des comptes ===")
        trouves = counts_on(target, env)
        ok = True
        for table in CRITICAL:
            attendu = attendus.get(table)
            obtenu = trouves.get(table)
            if attendu is None:
                statut = "  ? pas au manifeste"
            elif attendu == obtenu:
                statut = "  OK"
            else:
                statut = f"  ECHEC (attendu {attendu})"
                ok = False
            print(f"   {table:32} {str(obtenu):>7}{statut}")

        # Vues : elles doivent etre la aussi.
        print("\n   vues restaurees :")
        proc = run_pg(
            "psql.exe",
            [
                "-d", target, "-A", "-t", "-c",
                "select table_name from information_schema.tables "
                "where table_schema='public' and table_type='VIEW' order by 1",
            ],
            env,
        )
        vues = [l.strip() for l in proc.stdout.splitlines() if l.strip()]
        vues_attendues = manifest.get("comptes", {}).get("vues", [])
        for v in vues_attendues:
            mark = "  OK" if v in vues else "  ECHEC"
            if v not in vues:
                ok = False
            print(f"   {v:32}{mark}")
        print(f"   ({len(vues)} vues trouvees, {len(vues_attendues)} attendues)")

        if not ok:
            print("\nRESULTAT : ECHEC — les comptes ne correspondent pas.")
            return 1

        print("\nRESULTAT : RESTAURATION VALIDEE — tous les comptes identiques.")

        # --- 4. Nettoyage -------------------------------------------------
        if args.garder:
            print(f"\n=== 4. base {target} conservee (option --garder) ===")
        else:
            print(f"\n=== 4. suppression de {target} ===")
            proc = run_pg("dropdb.exe", [target], env)
            if proc.returncode != 0:
                print("   ECHEC dropdb :", (proc.stderr or "").strip()[:300])
                print(f"   Supprimez-la a la main : DROP DATABASE {target};")
                return 1
            print("   OK — aucune trace laissee")
        return 0

    except Exception as exc:
        print("\nERREUR pendant la restauration :", str(exc)[:500])
        print(f"La base {target} subsiste peut-etre. Nettoyage tentative...")
        run_pg("dropdb.exe", ["--if-exists", target], env)
        return 1


if __name__ == "__main__":
    sys.exit(main())
