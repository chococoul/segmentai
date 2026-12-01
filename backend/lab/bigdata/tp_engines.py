"""Experience 3 - T(1)/T(P) : PostgreSQL, DuckDB et Spark.

Les trois moteurs executent **la meme agregation**, sur **les memes lignes** :
les 18 285 fiches repliquees x100 a l'identique (1 828 500 lignes, aucune
asymetrie ajoutee), lues depuis le meme Parquet.

    select organisation,
           count(*) as evenements,
           sum(unit_value) as valeur,
           sum(unit_value * unit_value) as carres,
           avg(unit_value) as moyenne,
           stddev_samp(unit_value) as ecart_type
    from <source>
    group by organisation
    order by evenements desc
    limit 50

Pour P = 1, 2, 4, 8 on releve le temps median de 10 executions apres
echauffement, puis S = T(1)/T(P), E = S/P et le facteur sequentiel de
Karp-Flatt.

Reglages, equivalents dans l'esprit (P = threads ou workers) :

- PostgreSQL : `max_parallel_workers_per_gather = P-1`. Les couts de mise en
  place du parallelisme sont annules (`parallel_setup_cost`,
  `parallel_tuple_cost`, `min_parallel_table_scan_size`) : sans cela le
  planificateur refuse de paralleliser une table de quelques dizaines de Mo,
  et on mesurerait un moteur mono-thread en croyant mesurer P workers. `jit`
  est desactive. Le nombre de workers **reellement lances** est releve dans
  `EXPLAIN (ANALYZE, FORMAT JSON)`.
- DuckDB : `SET threads = P`, `preserve_insertion_order = false`. Lecture
  directe du Parquet.
- Spark : `local[P]`, AQE desactive, 8 partitions de shuffle. La lecture du
  Parquet est decoupee a 128 Ko (`spark.sql.files.maxPartitionBytes`) : sans
  cela un fichier de 2 Mo ne tient que dans une seule tache, et P ne mesure
  plus rien.

Hors mesure : chargement initial dans PostgreSQL, demarrage de la JVM Spark,
construction du Parquet. On mesure le moteur, pas le transport.

Limites : un seul poste, 4 coeurs physiques / 8 logiques. P=8 mesure
l'hyperthreading, pas huit coeurs. PostgreSQL tourne avec
`shared_buffers = 128 Mo`, mais la table tient dans le cache systeme : les
trois moteurs lisent en memoire chaude, ce qui avantage les trois et non un
seul.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import tempfile
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable

from . import dataset

PROJECT_DIR = Path(__file__).resolve().parents[3]
ENV_FILE = PROJECT_DIR / "backend" / ".env"
PG_TABLE = "public.lab_bigdata_events"
PROFILES = (1, 2, 4, 8)
REPEAT = 10
LABEL = "(sans organisation)"
JAVA_HOME_CANDIDATE = Path(
    r"C:\Program Files\Eclipse Adoptium\jre-17.0.21.10002-hotspot"
)

AGG = """
select organisation,
       count(*) as evenements,
       sum(unit_value) as valeur,
       sum(unit_value * unit_value) as carres,
       avg(unit_value) as moyenne,
       stddev_samp(unit_value) as ecart_type
from {source}
group by organisation
order by evenements desc
limit 50
"""


# ---------------------------------------------------------------------------
# Outils communs
# ---------------------------------------------------------------------------
def ascii_text(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value))
    return text.encode("ascii", "ignore").decode("ascii")


def banner(text: str) -> None:
    print("\n" + "=" * 74)
    print(f"  {text}")
    print("=" * 74)


def timed(action: Callable[[], Any], repeat: int) -> dict[str, Any]:
    action()  # echauffement, non mesure
    runs: list[float] = []
    for _ in range(repeat):
        started = time.perf_counter()
        action()
        runs.append(time.perf_counter() - started)
    return {
        "runs": [round(run, 4) for run in runs],
        "min": min(runs),
        "median": statistics.median(runs),
    }


def read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    if ENV_FILE.is_file():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def karp_flatt(speedup: float, workers: int) -> float | None:
    if workers <= 1:
        return None
    return ((1.0 / speedup) - (1.0 / workers)) / (1.0 - (1.0 / workers))


def fit_amdahl(points: list[tuple[int, float]]) -> dict[str, Any]:
    """Ajuste 1/S = f + (1-f)/P par moindres carres sur P > 1."""

    numerator = denominator = 0.0
    for workers, speedup in points:
        if workers == 1:
            continue
        x = 1.0 / workers
        y = 1.0 / speedup
        numerator += (1.0 - x) * (y - x)
        denominator += (1.0 - x) ** 2
    if denominator == 0.0:
        return {"f": None, "max_speedup": None}
    f = numerator / denominator
    return {
        "f": round(f, 4),
        "max_speedup": round(1.0 / f, 2) if f > 0 else None,
    }


# ---------------------------------------------------------------------------
# PostgreSQL
# ---------------------------------------------------------------------------
def postgres_dsn() -> str:
    dsn = os.environ.get("DATABASE_URL") or read_env().get("DATABASE_URL", "")
    if not dsn:
        raise RuntimeError("DATABASE_URL absent de backend/.env")
    return dsn


def load_postgres(dsn: str, parquet: Path, rows: int) -> bool:
    """Charge le Parquet dans une table locale, une seule fois.

    Retourne True si la table vient d'etre (re)chargee : un chargement massif
    declenche un checkpoint, et mesurer juste apres revient a mesurer le
    disque. L'appelant laisse alors le serveur se stabiliser.
    """

    import psycopg2
    import pyarrow.csv as pacsv
    import pyarrow.parquet as pq

    conn = psycopg2.connect(dsn)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                create table if not exists {PG_TABLE} (
                    organisation text,
                    occurred_on date,
                    event_type text,
                    unit_value double precision,
                    source text,
                    source_ref text
                )
                """
            )
            cur.execute(f"select count(*) from {PG_TABLE}")
            present = cur.fetchone()[0]
            if present == rows:
                print(f"  chargement     : table {PG_TABLE} deja a {rows} lignes")
                return False

            print(
                f"  chargement     : {rows} lignes vers {PG_TABLE} "
                f"(table actuelle : {present})..."
            )
            cur.execute(f"truncate {PG_TABLE}")
            csv_path = Path(tempfile.gettempdir()) / "segmentai_lab_events.csv"
            pacsv.write_csv(
                pq.read_table(parquet),
                csv_path,
                pacsv.WriteOptions(include_header=False),
            )
            started = time.perf_counter()
            with open(csv_path, "rb") as handle:
                cur.copy_expert(
                    f"copy {PG_TABLE} from stdin with (format csv, null '')",
                    handle,
                )
            cur.execute(f"analyze {PG_TABLE}")
            print(f"                 charge en {time.perf_counter() - started:.1f} s")
            csv_path.unlink(missing_ok=True)
            return True
    finally:
        conn.close()


def plan_workers(node: dict[str, Any]) -> int:
    best = int(node.get("Workers Launched", 0) or 0)
    for child in node.get("Plans", []):
        best = max(best, plan_workers(child))
    return best


def run_postgres(
    dsn: str, workers: int, repeat: int
) -> dict[str, Any]:
    import psycopg2

    conn = psycopg2.connect(dsn)
    conn.autocommit = True
    try:
        cur = conn.cursor()
        cur.execute("set jit = off")
        cur.execute(f"set max_parallel_workers = {max(workers, 1)}")
        cur.execute(
            f"set max_parallel_workers_per_gather = {max(workers - 1, 0)}"
        )
        cur.execute("set parallel_setup_cost = 0")
        cur.execute("set parallel_tuple_cost = 0")
        cur.execute("set min_parallel_table_scan_size = 0")

        query = AGG.format(source=PG_TABLE)

        def action():
            cur.execute(query)
            return cur.fetchall()

        timing = timed(action, repeat)

        cur.execute(f"explain (analyze, format json) {query}")
        plan = cur.fetchone()[0][0]["Plan"]
        launched = plan_workers(plan)

        cur.execute(
            f"select organisation, count(*) as n from {PG_TABLE} group by 1"
        )
        full = {
            (organisation or LABEL): int(count)
            for organisation, count in cur.fetchall()
        }
        return {
            "timing": timing,
            "full": full,
            "extra": {
                "workers_planned": workers - 1,
                "workers_launched": launched,
            },
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# DuckDB
# ---------------------------------------------------------------------------
def run_duckdb(parquet: Path, threads: int, repeat: int) -> dict[str, Any]:
    import duckdb

    conn = duckdb.connect()
    try:
        conn.execute(f"set threads = {threads}")
        conn.execute("set preserve_insertion_order = false")
        source = f"read_parquet('{parquet.as_posix()}')"
        query = AGG.format(source=source)

        def action():
            return conn.execute(query).fetchall()

        timing = timed(action, repeat)
        full = {
            (organisation or LABEL): int(count)
            for organisation, count in conn.execute(
                f"select organisation, count(*) as n from {source} group by 1"
            ).fetchall()
        }
        return {
            "timing": timing,
            "full": full,
            "extra": {"threads": threads},
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Spark
# ---------------------------------------------------------------------------
def configure_runtime() -> None:
    if not os.environ.get("JAVA_HOME") and JAVA_HOME_CANDIDATE.is_dir():
        os.environ["JAVA_HOME"] = str(JAVA_HOME_CANDIDATE)
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)


def run_spark(parquet: Path, threads: int, repeat: int) -> dict[str, Any]:
    from pyspark.sql import SparkSession

    configure_runtime()
    spark = (
        SparkSession.builder.master(f"local[{threads}]")
        .appName("segmentai-tp")
        .config("spark.ui.enabled", "false")
        .config("spark.ui.showConsoleProgress", "false")
        .config("spark.sql.adaptive.enabled", "false")
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.sql.files.maxPartitionBytes", str(128 * 1024))
        .config("spark.sql.files.openCostInBytes", "0")
        .config("spark.driver.memory", "2g")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    try:
        frame = spark.read.parquet(str(parquet))
        frame.createOrReplaceTempView("events")
        query = AGG.format(source="events")

        def action():
            return spark.sql(query).collect()

        timing = timed(action, repeat)
        full = {
            (row["organisation"] or LABEL): int(row["n"])
            for row in spark.sql(
                "select organisation, count(*) as n from events group by 1"
            ).collect()
        }
        extra = {
            "threads": threads,
            "shuffle_partitions": 8,
            "max_partition_bytes": 128 * 1024,
            "partitions_lues": frame.rdd.getNumPartitions(),
        }
        return {"timing": timing, "full": full, "extra": extra}
    finally:
        spark.stop()


# ---------------------------------------------------------------------------
# Rapport
# ---------------------------------------------------------------------------
def summarise(engine: str, entries: dict[int, dict[str, Any]]) -> dict[str, Any]:
    base = entries[1]["timing"]["median"]
    rows = []
    for workers in sorted(entries):
        median = entries[workers]["timing"]["median"]
        speedup = base / median
        rows.append(
            {
                "workers": workers,
                "median": round(median, 4),
                "min": round(entries[workers]["timing"]["min"], 4),
                "speedup": round(speedup, 3),
                "efficiency": round(speedup / workers, 3),
                "karp_flatt": (
                    round(karp_flatt(speedup, workers), 4)
                    if karp_flatt(speedup, workers) is not None
                    else None
                ),
                "extra": entries[workers]["extra"],
            }
        )
    return {
        "engine": engine,
        "t1": round(base, 4),
        "profiles": rows,
        "amdahl": fit_amdahl(
            [(row["workers"], row["speedup"]) for row in rows]
        ),
    }


def print_engine(summary: dict[str, Any]) -> None:
    print(f"\n  {summary['engine']}  (T(1) = {summary['t1']:.3f} s)")
    print(
        f"  {'P':>2} {'T median':>9} {'T min':>8} {'S':>6} "
        f"{'E':>6} {'f':>7}  detail"
    )
    for row in summary["profiles"]:
        f_value = row["karp_flatt"]
        f_text = f"{f_value:.3f}" if f_value is not None else "-"
        detail = " ".join(
            f"{key}={value}" for key, value in row["extra"].items()
        )
        print(
            f"  {row['workers']:>2} {row['median']:>9.3f} {row['min']:>8.3f} "
            f"{row['speedup']:>6.2f} {row['efficiency']:>6.2f} "
            f"{f_text:>7}  {detail}"
        )
    f_fit = summary["amdahl"]["f"]
    if f_fit is not None:
        print(
            f"  ajustement Amdahl : f = {f_fit:.3f} "
            f"-> acceleration max {summary['amdahl']['max_speedup']}x"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Experience 3 - T(1)/T(P) : PostgreSQL, DuckDB, Spark."
    )
    parser.add_argument("--copies", type=int, default=100)
    parser.add_argument("--repeat", type=int, default=REPEAT)
    parser.add_argument(
        "--engines",
        default="postgres,duckdb,spark",
        help="liste separee par des virgules",
    )
    parser.add_argument(
        "--json",
        default="backend/lab/bigdata/results/tp_engines.json",
        help="fichier de resultats",
    )
    args = parser.parse_args(argv)

    engines = [item.strip() for item in args.engines.split(",") if item.strip()]
    unknown = set(engines) - {"postgres", "duckdb", "spark"}
    if unknown:
        print(f"moteur inconnu : {sorted(unknown)}", file=sys.stderr)
        return 2

    banner("Experience 3 - T(1)/T(P) : PostgreSQL vs DuckDB vs Spark")
    parquet = dataset.build_uniform(args.copies)
    import pyarrow.parquet as pq

    rows = pq.ParquetFile(parquet).metadata.num_rows
    print(f"  corpus         : {rows} lignes ({parquet.name})")
    print(f"  protocole      : echauffement + mediane de {args.repeat} executions")
    print(f"  profils        : {', '.join(f'P={p}' for p in PROFILES)}")

    dsn = postgres_dsn()
    loaded = load_postgres(dsn, parquet, rows)
    if loaded:
        # Un COPY de 1,8 M de lignes declenche un checkpoint : tant qu'il
        # ecrit, chaque requete attend le disque. On laisse le serveur finir.
        print("  stabilisation  : pause de 4 s (vidage du checkpoint)")
        time.sleep(4.0)

    results: dict[str, dict[int, dict[str, Any]]] = {}
    for engine in engines:
        results[engine] = {}
        for workers in PROFILES:
            print(f"  mesure {engine:8} P={workers}...", end="", flush=True)
            if engine == "postgres":
                entry = run_postgres(dsn, workers, args.repeat)
            elif engine == "duckdb":
                entry = run_duckdb(parquet, workers, args.repeat)
            else:
                entry = run_spark(parquet, workers, args.repeat)
            results[engine][workers] = entry
            print(f" {entry['timing']['median']:.3f} s")

    reference = results[engines[0]][1]["full"]
    for engine in engines[1:]:
        if results[engine][1]["full"] != reference:
            print(
                f"\n  ECHEC : {engine} ne rend pas le meme resultat que "
                f"{engines[0]}.",
                file=sys.stderr,
            )
            return 1
    print("\n  coherence      : les moteurs rendent les memes 672 groupes")

    summaries = {engine: summarise(engine, results[engine]) for engine in engines}

    print("\n" + "-" * 74)
    for engine in engines:
        print_engine(summaries[engine])

    print("\n" + "-" * 74)
    print("  comparaison directe (T median, s)")
    print(f"  {'P':>2} " + " ".join(f"{engine:>10}" for engine in engines))
    for workers in PROFILES:
        cells = []
        for engine in engines:
            for row in summaries[engine]["profiles"]:
                if row["workers"] == workers:
                    cells.append(f"{row['median']:>10.3f}")
                    break
        print(f"  {workers:>2} " + " ".join(cells))
    print("-" * 74)

    payload = {
        "meta": {
            "experience": "tp_engines",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "corpus": str(parquet),
            "rows": rows,
            "copies": args.copies,
            "repeat": args.repeat,
            "profiles": list(PROFILES),
            "query": AGG.format(source="<source>").strip(),
        },
        "engines": summaries,
    }

    target = Path(args.json)
    if not target.is_absolute():
        target = PROJECT_DIR / target
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"\n  resultats ecrits dans {target}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

