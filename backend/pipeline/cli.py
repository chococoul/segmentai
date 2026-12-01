"""Commande unique du pipeline de donnees SegmentAI.

Chaque etape du socle (phase 2) devient une commande, et `all` les enchaîne
dans l'ordre correct :

    migrate -> bronze -> export(operational) -> dbt -> score -> export(tout)

L'ordre n'est pas arbitraire : dbt lit les Parquet operationnels, le moteur
de scoring lit `main_gold.mart_portfolio` produit par dbt, et la publication
des martes vers PostgreSQL ne peut se faire qu'apres les deux.

Usage :
    python -m pipeline.cli <commande> [options]
    python -m pipeline.cli --help
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

from pipeline.config import (
    BACKEND_DIR,
    DBT_DIR,
    DUCKDB_FILE,
    LAKE_DIR,
    ensure_dirs,
)

DBT_EXE = BACKEND_DIR / ".venv" / "Scripts" / "dbt.exe"


# ---------------------------------------------------------------------------
# Utilitaires de rendu
# ---------------------------------------------------------------------------

def _titre(texte: str) -> None:
    print("\n" + "=" * 70)
    print(texte)
    print("=" * 70)


def _etape(numer: int, total: int, texte: str) -> None:
    print(f"\n--- [{numer}/{total}] {texte} " + "-" * max(0, 58 - len(texte)))


def _ok(texte: str) -> None:
    print(f"    OK   {texte}")


def _echec(texte: str) -> None:
    print(f"    ECHEC {texte}")


def _duree(debut: float) -> str:
    return f"{time.time() - debut:.1f}s"


# ---------------------------------------------------------------------------
# Commandes
# ---------------------------------------------------------------------------


def cmd_migrate(_args) -> int:
    """Applique les migrations PostgreSQL manquantes."""

    _titre("MIGRATIONS POSTGRESQL")
    from pipeline.ddl import check_schema, ensure_schema

    resultat = ensure_schema()
    appliquees = resultat["applied"]
    bloquees = resultat["blocked"]

    if appliquees:
        _ok(f"migrations appliquees : {appliquees}")
    else:
        _ok("aucune migration a appliquer (journal a jour)")

    if bloquees:
        _echec(f"migrations bloquees : {bloquees}")
        print("    Le role applicatif n'est pas proprietaire des tables")
        print("    historiques. Voir migrations/001_legacy_owner.sql")
        return 1

    etat = check_schema()
    for cle, valeur in etat.items():
        print(f"      {cle:24} {'present' if valeur else 'ABSENT'}")
    return 0


def cmd_bronze(_args) -> int:
    """Ingeste les archives JSONL dans le lac Parquet (append-only)."""

    _titre("ZONE BRONZE — ingestion Parquet")
    from pipeline.bronze import bronze_stats, ingest_archive

    racine = LAKE_DIR.parent
    jobs = racine / "backfill" / "jobs.jsonl"
    tenders = racine / "backfill" / "tenders.jsonl"

    for fichier in (jobs, tenders):
        if not fichier.is_file():
            _echec(f"archive absente : {fichier}")
            return 1

    debut = time.time()
    rapports = ingest_archive(jobs_path=jobs, tenders_path=tenders)
    for r in rapports:
        statut = "ignore (deja ingere)" if r.skipped else f"{r.rows_written} lignes"
        _ok(f"{r.source:10} {statut:24} run_id={r.run_id}")

    print(f"\n    duree {_duree(debut)}")

    stats = bronze_stats()
    if stats:
        total = sum(s.get("rows_written", 0) or 0 for s in stats)
        print(f"    total ecrit en bronze : {total} lignes")
    return 0


def cmd_export(args) -> int:
    """Publie les donnees : operationnel -> Parquet, marte -> Parquet/PG."""

    cible = args.cible
    _titre(f"EXPORT ({cible})")
    from pipeline import export as ex

    debut = time.time()
    resultat: dict = {}

    if cible in ("operational", "all"):
        compteurs = ex.export_operational()
        resultat["operational"] = compteurs
        _ok(f"{len(compteurs)} tables operationnelles -> Parquet")

    if cible in ("gold", "all"):
        compteurs = ex.export_gold_parquet()
        resultat["gold"] = compteurs
        if compteurs:
            _ok(f"{len(compteurs)} martes DuckDB -> Parquet")
        else:
            print("    ---  aucune marte presente (dbt pas encore tourne)")

    if cible in ("marts", "all"):
        compteurs = ex.export_marts_to_postgres()
        resultat["marts"] = compteurs
        if compteurs:
            _ok(f"{len(compteurs)} martes -> PostgreSQL")
        else:
            print("    ---  aucune marte a publier")

    print(f"\n    duree {_duree(debut)}")
    for zone, c in resultat.items():
        if isinstance(c, dict) and c:
            details = ", ".join(f"{k}={v}" for k, v in list(c.items())[:4])
            print(f"      {zone:12} {details}{' ...' if len(c) > 4 else ''}")

    # Un export sans rien publier n'est pas forcement une erreur (dbt n'a
    # pas encore tourne), mais on le signale.
    if not any(resultat.values()):
        print("\n    Rien a exporter. Avez-vous tourne `bronze` puis `dbt` ?")
    return 0


def cmd_dbt(args) -> int:
    """Tourne les modeles dbt puis leurs tests de qualite."""

    _titre("DBT — silver / gold + tests")
    if not DBT_EXE.is_file():
        _echec(f"dbt introuvable : {DBT_EXE}")
        return 1
    if not DUCKDB_FILE.is_file():
        print(f"    ---  entrepôt absent, dbt va le creer : {DUCKDB_FILE}")

    env = dict(os.environ)
    # Chemin absolu : dbt est lance depuis analytics/, un relatif y serait
    # resolu par rapport a ce dossier et pas au projet.
    env["SEGMENTAI_DUCKDB"] = DUCKDB_FILE.as_posix()
    env.setdefault("PYTHONIOENCODING", "utf-8")

    # Deux passages, dans cet ordre : `test` ne sert a rien si `run` echoue.
    passes: list[list[str]] = [["run"]]
    if args.full_refresh:
        passes[0].append("--full-refresh")
    passes.append(["test"])

    for commande in passes:
        print(f"\n    dbt {' '.join(commande)}")
        debut = time.time()
        proc = subprocess.run(
            [str(DBT_EXE), *commande, "--profiles-dir", ".", "--project-dir", "."],
            cwd=str(DBT_DIR),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        sortie = (proc.stdout or "") + (proc.stderr or "")
        # On montre la fin : c'est la que dbt resume PASS/FAIL.
        lignes = [l for l in sortie.splitlines() if l.strip()]
        for ligne in lignes[-12:]:
            print(f"      {ligne}")

        if proc.returncode != 0:
            _echec(f"dbt {commande[0]} (code {proc.returncode}) — {_duree(debut)}")
            return proc.returncode
        _ok(f"dbt {commande[0]} en {_duree(debut)}")
    return 0


def cmd_score(_args) -> int:
    """Calcule mart_retention avec le moteur YAML de la verticale."""

    _titre("MOTEUR DE SCORING (mart_retention)")
    from app.services.scoring_engine import score_all_tenants, tenant_ids

    tenants = tenant_ids()
    print(f"    tenants configures : {tenants}")

    debut = time.time()
    try:
        resultat = score_all_tenants(persist=True)
    except Exception as exc:
        _echec(str(exc).splitlines()[0][:200])
        print("\n    Verifiez que dbt a produit main_gold.mart_portfolio.")
        return 1

    if resultat.empty:
        _echec("aucune ligne scoree")
        print("    main_gold.mart_portfolio est probablement vide.")
        return 1

    _ok(f"{len(resultat)} parties scorees en {_duree(debut)}")

    for colonne, defaut in (("segment", None), ("priority", None)):
        if colonne in resultat.columns:
            top = resultat[colonne].value_counts().head(5)
            print(f"      repartition {colonne} :")
            for valeur, compte in top.items():
                print(f"        {str(valeur):16} {compte}")
    return 0


def cmd_backup(_args) -> int:
    """Sauvegarde PostgreSQL + lac Parquet + entrepot."""

    _titre("SAUVEGARDE")
    from pipeline.backup import main as backup_main

    debut = time.time()
    code = backup_main()
    if code == 0:
        _ok(f"sauvegarde terminee en {_duree(debut)}")
    else:
        _echec(f"code {code}")
    return code


def cmd_restore(args) -> int:
    """Restaure une sauvegarde dans une base JETABLE."""

    _titre("RESTAURATION")
    from pipeline.restore import main as restore_main

    # restore.main lit sys.argv : on les reecrit pour lui passer les
    # arguments de cette CLI, puis on les remet en place.
    sauvegarde_argv = sys.argv
    sys.argv = ["restore"]
    if args.base:
        sys.argv.append(args.base)
    if args.liste:
        sys.argv.append("--liste")
    if args.garder:
        sys.argv.append("--garder")
    if args.source:
        sys.argv.extend(["--source", args.source])
    try:
        return restore_main()
    finally:
        sys.argv = sauvegarde_argv


def _resume_demo() -> None:
    """Repartition des segments par tenant de demonstration."""

    from pipeline.lake import duckdb_connect

    with duckdb_connect(read_only=True) as conn:
        lignes = conn.execute(
            """
            select tenant_id, segment, count(*) as clients,
                   round(avg(churn_probability)) as churn_moyen
            from main_gold.mart_retention
            where tenant_id in ('ecommerce', 'cabinet')
            group by tenant_id, segment
            order by tenant_id, churn_moyen, segment
            """
        ).fetchall()

    if not lignes:
        print("    ---  aucun score de demonstration dans mart_retention")
        return

    print("\n    repartition des segments :")
    for tenant_id, segment, clients, churn in lignes:
        print(f"      {tenant_id:10} {str(segment):16} {clients:3} clients  churn {churn}/100")


def cmd_demo(args) -> int:
    """Genere les jeux synthetiques e-commerce et cabinet, puis les score."""

    _titre("JEUX DE DEMONSTRATION (phase 3)")
    from pipeline.demo import DEMO_TENANTS, build_all

    reference = date.fromisoformat(args.date) if args.date else date.today()
    tenants = list(DEMO_TENANTS) if args.tenant == "all" else [args.tenant]
    print(f"    reference {reference.isoformat()} · graine {args.seed} · {', '.join(tenants)}")

    try:
        resultats = build_all(
            reference_date=reference,
            seed=args.seed,
            tenants=tenants,
            reset=not args.keep,
        )
    except Exception as exc:
        _echec(f"{type(exc).__name__}: {exc}")
        return 1

    for resultat in resultats:
        _ok(
            f"{resultat['tenant_id']:10} {resultat['clients']:2} clients · "
            f"{resultat['events']:3} evenements · {resultat['rows_written']:3} lignes bronze"
        )
        print(f"      {resultat['fichier']}")

    if args.no_score:
        print("\n    --no-score : lancez `python -m pipeline.cli dbt` puis `score`.")
        return 0

    code = cmd_dbt(argparse.Namespace(full_refresh=False))
    if code:
        return code
    code = cmd_score(argparse.Namespace())
    if code:
        return code

    _resume_demo()
    return 0


def cmd_status(_args) -> int:
    """Etat de la chaine, sans rien modifier."""

    _titre("ETAT DE LA CHAINE")

    print("  1. migrations PostgreSQL")
    try:
        from sqlalchemy import text

        from app.database import engine

        with engine.connect() as conn:
            versions = [
                r[0]
                for r in conn.execute(
                    text("select version from schema_migration order by version")
                ).fetchall()
            ]
            for table in ("publications", "tenders"):
                total = conn.execute(text(f"select count(*) from {table}")).scalar()
                actif = conn.execute(
                    text(f"select count(*) from {table} where is_active")
                ).scalar()
                print(f"      {table:16} {actif}/{total} actives")
        print(f"      migrations       {versions}")
    except Exception as exc:
        _echec(str(exc).splitlines()[0][:120])

    print("\n  2. lac Parquet (bronze)")
    bronze = LAKE_DIR / "bronze"
    if bronze.exists():
        fichiers = list(bronze.rglob("*.parquet"))
        poids = sum(p.stat().st_size for p in fichiers) / 1024 / 1024
        print(f"      {len(fichiers)} fichiers, {poids:.1f} Mo")
    else:
        print("      absent — lancez `bronze`")

    print("\n  3. export operationnel")
    operational = LAKE_DIR / "operational"
    if operational.exists():
        fichiers = list(operational.glob("*.parquet"))
        print(f"      {len(fichiers)} tables")
    else:
        print("      absent — lancez `export operational`")

    print("\n  4. entrepot DuckDB (silver/gold dbt)")
    if DUCKDB_FILE.is_file():
        try:
            from pipeline.lake import duckdb_connect

            with duckdb_connect(read_only=True) as conn:
                tables = [
                    r[0]
                    for r in conn.execute(
                        "select table_name from information_schema.tables "
                        "where table_schema in ('main_silver','main_gold') "
                        "order by table_schema, table_name"
                    ).fetchall()
                ]
            print(f"      {len(tables)} modeles : {', '.join(tables)}")
        except Exception as exc:
            _echec(str(exc).splitlines()[0][:120])
    else:
        print("      absent — lancez `dbt`")

    print("\n  5. derniere sauvegarde")
    from pipeline.backup import BACKUP_DIR

    pointeur = BACKUP_DIR / "derniere_sauvegarde.json"
    if pointeur.is_file():
        import json

        data = json.loads(pointeur.read_text(encoding="utf-8"))
        dossier = Path(data.get("chemin", ""))
        poids = (
            sum(p.stat().st_size for p in dossier.rglob("*") if p.is_file()) / 1024 / 1024
            if dossier.is_dir()
            else 0
        )
        print(f"      {data.get('realise_le', '?')}  {poids:.1f} Mo")
        print(f"      {dossier}")
    else:
        print("      aucune — lancez `backup`")
    return 0


def cmd_all(args) -> int:
    """Chaine complete, dans l'ordre de dependance."""

    _titre("CHAINE COMPLETE")
    etapes = [
        ("migrate", cmd_migrate),
        ("bronze", cmd_bronze),
        ("export operational", lambda a: _export_partiel(a, "operational")),
        ("dbt", cmd_dbt),
        ("score", cmd_score),
        ("export gold + marts", lambda a: _export_partiel(a, "all")),
    ]
    total = len(etapes)
    debut_global = time.time()

    for index, (nom, fonction) in enumerate(etapes, start=1):
        _etape(index, total, nom)
        args_squelette = argparse.Namespace(
            cible="operational" if "operational" in nom else "all",
            full_refresh=getattr(args, "full_refresh", False),
        )
        code = fonction(args_squelette)
        if code:
            _echec(f"etape « {nom} » en echec (code {code})")
            print("\n    Chaine interrompue. Les etapes precedent restent valides :")
            print("    le bronze et le lac n'ont pas ete modifies par cet echec.")
            return code
        _ok(f"etape « {nom} » terminee")

    _titre(f"CHAINE TERMINEE EN {_duree(debut_global)}")
    return 0


def _export_partiel(args, cible: str) -> int:
    args.cible = cible
    return cmd_export(args)


# ---------------------------------------------------------------------------
# Point d'entree
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m pipeline.cli",
        description="Pipeline de donnees SegmentAI (bronze / silver / gold).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "exemples :\n"
            "  python -m pipeline.cli all\n"
            "  python -m pipeline.cli dbt --full-refresh\n"
            "  python -m pipeline.cli demo --tenant ecommerce\n"
            "  python -m pipeline.cli restore --liste\n"
            "  python -m pipeline.cli restore segmentai_restore_test\n"
        ),
    )
    sous = parser.add_subparsers(dest="commande", required=True)

    p = sous.add_parser("migrate", help="applique les migrations PostgreSQL")
    p.set_defaults(fonction=cmd_migrate)

    p = sous.add_parser("bronze", help="ingeste les archives JSONL en Parquet")
    p.set_defaults(fonction=cmd_bronze)

    p = sous.add_parser(
        "demo",
        help="genere les jeux de demonstration e-commerce et cabinet",
    )
    p.add_argument(
        "--tenant",
        choices=["all", "ecommerce", "cabinet"],
        default="all",
        help="jeu a generer (defaut : les deux)",
    )
    p.add_argument(
        "--date",
        help="date de reference AAAA-MM-JJ (defaut : aujourd'hui)",
    )
    p.add_argument("--seed", type=int, default=42, help="graine du generateur")
    p.add_argument(
        "--keep",
        action="store_true",
        help="conserver le bronze existant au lieu de le reinitialiser",
    )
    p.add_argument(
        "--no-score",
        action="store_true",
        help="generer seulement, sans enchainer dbt et le scoring",
    )
    p.set_defaults(fonction=cmd_demo)

    p = sous.add_parser("export", help="publie operationnel / martes")
    p.add_argument(
        "cible",
        nargs="?",
        default="all",
        choices=["operational", "gold", "marts", "all"],
        help="quoi exporter (defaut : tout)",
    )
    p.set_defaults(fonction=cmd_export)

    p = sous.add_parser("dbt", help="tourne les modeles dbt puis les tests")
    p.add_argument(
        "--full-refresh",
        action="store_true",
        help="reconstruit les modeles incrementaux depuis zero",
    )
    p.set_defaults(fonction=cmd_dbt)

    p = sous.add_parser("score", help="calcule mart_retention (moteur YAML)")
    p.set_defaults(fonction=cmd_score)

    p = sous.add_parser("backup", help="sauvegarde PostgreSQL + lac + entrepot")
    p.set_defaults(fonction=cmd_backup)

    p = sous.add_parser("restore", help="restaure dans une base jetable")
    p.add_argument("base", nargs="?", help="base cible (JETABLE)")
    p.add_argument("--liste", action="store_true", help="liste les sauvegardes")
    p.add_argument("--garder", action="store_true", help="ne pas supprimer la base")
    p.add_argument("--source", help="dossier de sauvegarde (defaut : la derniere)")
    p.set_defaults(fonction=cmd_restore)

    p = sous.add_parser("status", help="etat de la chaine, sans rien modifier")
    p.set_defaults(fonction=cmd_status)

    p = sous.add_parser("all", help="chaine complete dans l'ordre")
    p.add_argument("--full-refresh", action="store_true")
    p.set_defaults(fonction=cmd_all)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    ensure_dirs()
    try:
        return args.fonction(args)
    except KeyboardInterrupt:
        print("\nInterrompu par l'utilisateur.")
        return 130
    except Exception as exc:
        import traceback

        _echec(f"{type(exc).__name__}: {exc}")
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
