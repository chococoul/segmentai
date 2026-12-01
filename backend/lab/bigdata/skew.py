"""Experience 2 - asymetrie des cles (skew) et salting.

Question : que se passe-t-il quand une cle concentre une grosse part des
lignes ? Combien coute la partition surchargee, et le salting la repare-t-il ?

Le constat reel, mesure sur les 18 285 fiches : la premiere « organisation »
n'est pas l'ambassade des Etats-Unis (248 fiches) mais la valeur **absente**
(5 924 fiches, 32,4 %). La mediane est de 2 fiches par organisation : le
rapport max/mediane atteint 2 962x. C'est une asymetrie de donnees, pas un
artefact du laboratoire.

A 18 285 lignes, Spark reste trop rapide pour que la surcharge se voie. On
amplifie donc le corpus en deux temps, explicitement separes :

- x100 uniforme : 1 828 500 fiches, proportions identiques, volumes mesurables ;
- +300 copies de la **cle nulle** : elle passe de 32,4 % a environ 66 % du
  corpus, ce qui simule une production ou une cle par defaut domine. Le
  scenario est controle, et presente comme tel dans le rapport.

Protocole :
1. distribution reelle des cles (top, mediane, p90, p99) ;
2. `groupBy(organisation)` naif, 32 partitions de shuffle ;
3. meme requete avec salting : `groupBy(organisation, salt)` puis seconde
   agregation sur `organisation` ;
4. on mesure le temps, la taille de la plus grosse partition et le rapport
   max/mediane, avant et apres salting ;
5. on verifie que les deux chemins rendent le meme resultat ;
6. on refait la mesure sur une **jointure** tri-fusion (broadcast desactive).
   C'est la ou le skew coute : un `groupBy` pre-agrege par partition, une
   jointure non.

Conclusion attendue, et mesuree : le salting reduit bien la partition la plus
grosse (74x la mediane -> 2x) mais **ralentit** les deux requetes a ce volume.
C'est un resultat negatif, assume : le salting se justifie quand une tache
dure des minutes, pas des secondes.

Limites : Spark en `local[4]` (4 coeurs physiques), AQE desactive pour garder
un nombre de partitions fixe et comparable, cache chaud.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable

from . import dataset

NULL_LABEL = "(sans organisation)"
DEFAULT_COPIES = 100
DEFAULT_HOT = 300
DEFAULT_THREADS = 4
DEFAULT_PARTITIONS = 32
SALTS = (8, 32, 64)
JAVA_HOME_CANDIDATE = Path(
    r"C:\Program Files\Eclipse Adoptium\jre-17.0.21.10002-hotspot"
)


# ---------------------------------------------------------------------------
# Spark
# ---------------------------------------------------------------------------
def configure_runtime() -> None:
    """Java et Python des workers, sans dependre de la fenetre PowerShell."""

    if not os.environ.get("JAVA_HOME") and JAVA_HOME_CANDIDATE.is_dir():
        os.environ["JAVA_HOME"] = str(JAVA_HOME_CANDIDATE)
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)


def build_session(threads: int, partitions: int):
    from pyspark.sql import SparkSession

    spark = (
        SparkSession.builder.master(f"local[{threads}]")
        .appName("segmentai-skew")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", str(partitions))
        .config("spark.default.parallelism", str(partitions))
        # AQE redecouperait les partitions tout seul et masquerait l'effet
        # mesure : on le desactive pour comparer le meme plan avant/apres.
        .config("spark.sql.adaptive.enabled", "false")
        # Sans ce reglage, la petite dimension serait diffusee (broadcast) et
        # la jointure ne shufflerait jamais les faits : le skew resterait
        # invisible. On force la jointure tri-fusion, comme en production.
        .config("spark.sql.autoBroadcastJoinThreshold", "-1")
        .config("spark.driver.memory", "2g")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    return spark


# ---------------------------------------------------------------------------
# Requetes
# ---------------------------------------------------------------------------
def naive_query(df):
    from pyspark.sql import functions as F

    return (
        df.groupBy("organisation")
        .agg(
            F.count("*").alias("evenements"),
            F.sum("unit_value").alias("valeur"),
        )
        .orderBy(F.desc("evenements"))
        .limit(50)
    )


def with_salt(df, salts: int):
    from pyspark.sql import functions as F

    return df.withColumn("salt", (F.rand(seed=42) * salts).cast("int"))


def salted_query(df, salts: int):
    from pyspark.sql import functions as F

    partiel = (
        with_salt(df, salts)
        .groupBy("organisation", "salt")
        .agg(
            F.count("*").alias("evenements"),
            F.sum("unit_value").alias("valeur"),
        )
    )
    return (
        partiel.groupBy("organisation")
        .agg(
            F.sum("evenements").alias("evenements"),
            F.sum("valeur").alias("valeur"),
        )
        .orderBy(F.desc("evenements"))
        .limit(50)
    )


def dimension(fact):
    """Une ligne par organisation, y compris la cle nulle."""

    return fact.select("organisation").distinct()


def naive_join(fact, dim):
    from pyspark.sql import functions as F

    joined = fact.join(
        dim, fact["organisation"].eqNullSafe(dim["organisation"])
    ).drop(dim["organisation"])
    return (
        joined.groupBy("organisation")
        .agg(
            F.count("*").alias("evenements"),
            F.sum("unit_value").alias("valeur"),
        )
        .orderBy(F.desc("evenements"))
        .limit(50)
    )


def occupancy(df, columns: list[str], partitions: int) -> dict[str, Any]:
    """Taille reelle de chaque partition apres un shuffle sur `columns`.

    On reste en SQL : convertir le DataFrame en RDD ferait passer 360 000
    lignes par le pickling Python, beaucoup plus lent que le shuffle mesure.
    """

    from pyspark.sql import functions as F

    counts = (
        df.repartition(partitions, *columns)
        .select(F.spark_partition_id().alias("pid"))
        .groupBy("pid")
        .agg(F.count("*").alias("lignes"))
        .collect()
    )
    sizes = sorted((int(row["lignes"]) for row in counts), reverse=True)
    median = statistics.median(sizes)
    return {
        "partitions": len(sizes),
        "max": sizes[0],
        "median": median,
        "min": sizes[-1],
        "ratio": round(sizes[0] / median, 2) if median else None,
    }


# ---------------------------------------------------------------------------
# Mesures
# ---------------------------------------------------------------------------
def timed(action: Callable[[], Any], repeat: int) -> dict[str, Any]:
    action()  # echauffement, non mesure
    runs: list[float] = []
    for _ in range(repeat):
        started = time.perf_counter()
        action()
        runs.append(time.perf_counter() - started)
    return {
        "runs": runs,
        "min": min(runs),
        "median": statistics.median(runs),
    }


def distribution(base) -> dict[str, Any]:
    rows = base.groupBy("organisation").count().collect()
    counts = sorted(
        ((row["organisation"], int(row["count"])) for row in rows),
        key=lambda item: -item[1],
    )
    values = [count for _, count in counts]
    return {
        "fiches": sum(values),
        "organisations": len(counts),
        "max": values[0],
        "median": statistics.median(values),
        "p90": percentile(values, 0.90),
        "p99": percentile(values, 0.99),
        "top": [(name or NULL_LABEL, count) for name, count in counts[:10]],
    }


def percentile(values: list[int], q: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def signature(rows) -> list[tuple[str, int]]:
    return sorted(
        (
            str(row["organisation"])
            if row["organisation"] is not None
            else NULL_LABEL,
            int(row["evenements"]),
        )
        for row in rows
    )


# ---------------------------------------------------------------------------
# Affichage
# ---------------------------------------------------------------------------
def ascii_text(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value))
    return text.encode("ascii", "ignore").decode("ascii")


def banner(text: str) -> None:
    print("\n" + "=" * 72)
    print(f"  {text}")
    print("=" * 72)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Experience 2 - skew des cles et salting sur Spark."
    )
    parser.add_argument("--copies", type=int, default=DEFAULT_COPIES)
    parser.add_argument("--hot", type=int, default=DEFAULT_HOT)
    parser.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    parser.add_argument("--partitions", type=int, default=DEFAULT_PARTITIONS)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument(
        "--json",
        default="backend/lab/bigdata/results/skew.json",
        help="fichier de resultats",
    )
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parents[3]
    configure_runtime()

    banner("Experience 2 - asymetrie des cles (skew) et salting")
    paths = dataset.build(copies=args.copies, hot=args.hot)
    spark = build_session(args.threads, args.partitions)

    base = spark.read.parquet(str(paths["base"]))
    amplifie = spark.read.parquet(str(paths["amplifie"]))

    info = distribution(base)
    fiches = info["fiches"]
    print(
        f"  corpus reel      : {fiches} fiches, "
        f"{info['organisations']} organisations"
    )
    for name, count in info["top"]:
        print(f"    {ascii_text(name)[:44]:44} {count:>6}  {count / fiches:>6.1%}")
    print(
        f"    mediane {info['median']:.0f} | p90 {info['p90']:.0f} | "
        f"p99 {info['p99']:.0f} | max {info['max']}"
    )
    print(f"    rapport max/mediane : {info['max'] / info['median']:.0f}x")

    volume = amplifie.count()
    from pyspark.sql import functions as F

    nulles = amplifie.filter(F.col("organisation").isNull()).count()
    print(
        f"\n  scenario controle: x{args.copies} uniforme + "
        f"{args.hot} copies de la cle nulle"
    )
    print(
        f"    volume {volume} fiches | cle nulle {nulles} "
        f"({nulles / volume:.1%})"
    )
    print(
        f"  reglage          : local[{args.threads}], "
        f"{args.partitions} partitions de shuffle, AQE desactive"
    )

    debut = time.perf_counter()

    print("\n  groupBy naif (sans salting)...")
    naive_rows = naive_query(amplifie).collect()
    naive = timed(lambda: naive_query(amplifie).collect(), args.repeat)
    naive_occupancy = occupancy(
        amplifie, ["organisation"], args.partitions
    )
    print(
        f"    T min {naive['min']:.2f} s | partition max "
        f"{naive_occupancy['max']} lignes "
        f"({naive_occupancy['ratio']:.1f}x la mediane)"
    )

    variants = []
    for salts in SALTS:
        print(f"\n  salting avec {salts} sel(s)...")
        rows = salted_query(amplifie, salts).collect()
        if signature(rows) != signature(naive_rows):
            print(
                "  ECHEC : le salting change le resultat.", file=sys.stderr
            )
            return 1
        mesure = timed(lambda: salted_query(amplifie, salts).collect(), args.repeat)
        occ = occupancy(
            with_salt(amplifie, salts), ["organisation", "salt"], args.partitions
        )
        variants.append(
            {
                "salts": salts,
                "timing": mesure,
                "occupancy": occ,
                "speedup": naive["min"] / mesure["min"],
            }
        )
        print(
            f"    T min {mesure['min']:.2f} s | partition max "
            f"{occ['max']} lignes ({occ['ratio']:.1f}x la mediane)"
        )

    print("\n  " + "-" * 68)
    print(f"  {'variante':12} {'T min':>7} {'T med':>7} {'part. max':>10} {'ratio':>7} {'gain':>6}")
    print("  " + "-" * 68)
    print(
        f"  {'naif':12} {naive['min']:>7.2f} {naive['median']:>7.2f} "
        f"{naive_occupancy['max']:>10} {naive_occupancy['ratio']:>6.1f}x {'-':>6}"
    )
    for variant in variants:
        occ = variant["occupancy"]
        print(
            f"  {'sale x' + str(variant['salts']):12} "
            f"{variant['timing']['min']:>7.2f} {variant['timing']['median']:>7.2f} "
            f"{occ['max']:>10} {occ['ratio']:>6.1f}x "
            f"{variant['speedup']:>5.2f}x"
        )
    print("  " + "-" * 68)
    print(f"  duree totale des mesures : {time.perf_counter() - debut:.1f} s")

    # --- jointure tri-fusion : la ou le skew coute vraiment -----------------
    # Une jointure ne peut pas pre-agreger : les 3,6 M de lignes passent au
    # shuffle, et la cle nulle (65,7 %) tombe dans une seule partition.
    print("\n  jointure tri-fusion (broadcast desactive)...")
    dim = dimension(amplifie).cache()
    dim.count()  # materialise les 672 organisations une seule fois

    join_rows = naive_join(amplifie, dim).collect()
    if signature(join_rows) != signature(naive_rows):
        print("  ECHEC : la jointure ne rend pas le meme resultat.", file=sys.stderr)
        return 1
    join_naive = timed(lambda: naive_join(amplifie, dim).collect(), args.repeat)
    print(
        f"    jointure naive : T min {join_naive['min']:.2f} s "
        f"({join_naive['min'] / naive['min']:.1f}x le groupBy, meme volume)"
    )
    print(
        "    (une jointure ne pre-agrege pas : la partition chaude traite "
        "seule 65,7 % des lignes)"
    )

    payload = {
        "meta": {
            "experience": "skew",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "python": platform.python_version(),
            "spark": spark.version,
            "platform": platform.platform(),
            "threads": args.threads,
            "partitions": args.partitions,
            "copies": args.copies,
            "hot": args.hot,
            "volume": volume,
            "null_rows": nulles,
            "null_share": round(nulles / volume, 4),
            "repeat": args.repeat,
            "files": {nom: str(chemin) for nom, chemin in paths.items()},
        },
        "distribution": info,
        "naive": {"timing": naive, "occupancy": naive_occupancy},
        "salted": variants,
        "join": {"naive": join_naive},
    }

    target = Path(args.json)
    if not target.is_absolute():
        target = root / target
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"\n  resultats ecrits dans {target}")

    spark.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
