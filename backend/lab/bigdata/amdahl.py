"""Experience 1 - loi d'Amdahl : sequentiel vs multiprocessing.

Question : sur 18 285 fiches (offres + appels d'offres, 301,7 Mo), quel gain
apporte reellement le parallelisme, et quelle part du travail reste
inevitablement sequentielle ?

Protocole
---------
1. Le fichier est decoupe en morceaux alignes sur les fins de ligne : chaque
   processus lit son morceau sans recouvrement (aucun verrou, aucun partage).
   On cree environ 4 morceaux par processus pour que le pool se reequilibre.
2. Chaque fiche subit le travail reel de l'ingestion bronze : `json.loads`,
   normalisation du nom d'employeur (comme `name_key`), lecture des dates,
   calcul de duree, agregation par categorie. C'est du CPU, pas de l'attente.
3. T(1) : un seul processus, mais sur le meme decoupage que T(P), et dans un
   processus neuf a chaque tir. Mesure faite : enchainer plusieurs passages
   dans le meme processus Python ralentit de 1,7 s a 5,5 s (fragmentation du
   tas), ce qui ferait croire a une acceleration impossible.
4. Le resultat agrege doit etre identique quel que soit P : c'est la preuve
   que le decoupage ne perd ni ne duplique aucune fiche.
5. On en deduit l'acceleration S(P) = T(1)/T(P), l'efficacite E = S/P et la
   fraction sequentielle f (metrique de Karp-Flatt, puis ajustement), donc
   l'acceleration maximale theorique 1/f.

Limite assumee : apres le premier passage, les fichiers sont dans le cache
memoire de Windows (15 Go de RAM). On mesure donc la parallisation CPU, pas
la bande passante disque. Le premier passage a froid est mesure a part.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import platform
import re
import sys
import time
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any, Iterable

# Meme regle que `name_key` dans le projet : NFKD, ASCII, minuscules, tirets.
_NON_ALNUM = re.compile(r"[^a-z0-9]+")

DEFAULT_FILES = (
    "data/backfill/jobs.jsonl",
    "data/backfill/tenders.jsonl",
)

# Un morceau plus petit que cela coute plus en communication qu'il ne rapporte.
MIN_PART_BYTES = 1_000_000

# Plusieurs morceaux par processus : le pool se reequilibre seul si un
# morceau tombe sur un fichier plus lent. Un morceau par processus suffirait
# en theorie, mais des morceaux de tailles inegales fausseraient la mesure.
PARTITIONS_PER_WORKER = 4


# ---------------------------------------------------------------------------
# Travail par fiche
# ---------------------------------------------------------------------------
def name_key(value: Any) -> str:
    """Cle canonique d'un nom, identique a celle du projet (accent-insensible)."""

    if value in (None, ""):
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    ascii_text = text.encode("ascii", "ignore").decode("ascii")
    return _NON_ALNUM.sub("-", ascii_text.lower()).strip("-")


def parse_day(value: Any) -> date | None:
    """Date ISO tolerante : `None` plutot qu'une exception sur une fiche sale."""

    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def empty_stats() -> dict[str, Any]:
    return {
        "records": 0,
        "bytes": 0,
        "active": 0,
        "words": 0,
        "with_budget": 0,
        "budget_fcfa": 0.0,
        "anomalies": 0,
        "durations": 0,
        "duration_sum": 0,
        "duration_max": 0,
        "duration_outliers": 0,
        "categories": {},
        "employers": set(),
        "locations": set(),
        "hashes": set(),
    }


def process_chunk(task: tuple[str, int, int]) -> dict[str, Any]:
    """Traite les lignes d'un intervalle d'octets `[start, end)`.

    `start` et `end` tombent toujours sur un debut de ligne : construits par
    `line_starts`, ils ne peuvent ni couper une fiche ni la compter deux fois.
    """

    path, start, end = task
    stats = empty_stats()

    with open(path, "rb") as handle:
        handle.seek(start)
        while handle.tell() < end:
            raw = handle.readline()
            if not raw:
                break
            stats["bytes"] += len(raw)

            record = json.loads(raw)
            stats["records"] += 1

            if record.get("is_active"):
                stats["active"] += 1
            if record.get("closing_date_anomaly"):
                stats["anomalies"] += 1

            stats["words"] += int(record.get("description_words") or 0)

            budget = record.get("budget_fcfa")
            if isinstance(budget, (int, float)):
                stats["with_budget"] += 1
                stats["budget_fcfa"] += float(budget)

            employer = record.get("employer")
            if isinstance(employer, dict):
                employer = employer.get("companyName")
            key = name_key(employer)
            if key:
                stats["employers"].add(key)

            key = name_key(record.get("location"))
            if key:
                stats["locations"].add(key)

            category = record.get("category") or "inconnu"
            stats["categories"][category] = stats["categories"].get(category, 0) + 1

            digest = record.get("content_sha1")
            if digest:
                stats["hashes"].add(digest)

            posted = parse_day(record.get("posted_date"))
            closing = parse_day(record.get("closing_date"))
            if posted and closing:
                days = (closing - posted).days
                # 154 fiches portent une date de cloture anterieure a la
                # publication (dont une coquille a l'annee 2006). On les
                # compte a part plutot que de fausser la moyenne.
                if 0 <= days <= 365:
                    stats["durations"] += 1
                    stats["duration_sum"] += days
                    if days > stats["duration_max"]:
                        stats["duration_max"] = days
                else:
                    stats["duration_outliers"] += 1

    return stats


COUNTED_FIELDS = (
    "records",
    "bytes",
    "active",
    "words",
    "with_budget",
    "budget_fcfa",
    "anomalies",
    "durations",
    "duration_sum",
    "duration_outliers",
)


def merge_into(total: dict[str, Any], part: dict[str, Any]) -> dict[str, Any]:
    """Ajoute un agregat partiel au total, sur place.

    La fusion se fait en place : recopier les ensembles a chaque morceau
    ferait payer au total un cout qui dependrait du decoupage, et non du
    travail. Le resultat doit etre identique quel que soit P.
    """

    for field in COUNTED_FIELDS:
        total[field] += part[field]
    if part["duration_max"] > total["duration_max"]:
        total["duration_max"] = part["duration_max"]

    categories = total["categories"]
    for category, count in part["categories"].items():
        categories[category] = categories.get(category, 0) + count

    total["employers"].update(part["employers"])
    total["locations"].update(part["locations"])
    total["hashes"].update(part["hashes"])
    return total


def merge_all(parts: Iterable[dict[str, Any]]) -> dict[str, Any]:
    total = empty_stats()
    for part in parts:
        merge_into(total, part)
    return total


def digest(stats: dict[str, Any]) -> dict[str, Any]:
    """Resume comparable : deux executions doivent produire le meme digest."""

    return {
        "records": stats["records"],
        "active": stats["active"],
        "durations": stats["durations"],
        "employers": len(stats["employers"]),
        "locations": len(stats["locations"]),
        "hashes": len(stats["hashes"]),
        "words": stats["words"],
        "anomalies": stats["anomalies"],
        "with_budget": stats["with_budget"],
        "budget_fcfa": round(stats["budget_fcfa"], 2),
        "duration_sum": stats["duration_sum"],
        "duration_max": stats["duration_max"],
        "duration_outliers": stats["duration_outliers"],
        "categories": dict(sorted(stats["categories"].items())),
    }


# ---------------------------------------------------------------------------
# Decoupage
# ---------------------------------------------------------------------------
def line_starts(path: Path, parts: int) -> list[tuple[int, int]]:
    """Coupe un fichier en `parts` intervalles qui commencent sur une ligne."""

    size = path.stat().st_size
    if parts <= 1 or size <= MIN_PART_BYTES:
        return [(0, size)]

    cuts = [0]
    with open(path, "rb") as handle:
        for index in range(1, parts):
            handle.seek(size * index // parts)
            handle.readline()  # termine la ligne courante
            position = handle.tell()
            if 0 < position < size and position > cuts[-1]:
                cuts.append(position)
    cuts.append(size)
    return list(zip(cuts, cuts[1:]))


def split_counts(sizes: list[int], parts: int) -> list[int]:
    """Repartit `parts` morceaux entre fichiers, proportionnellement aux octets."""

    if parts <= len(sizes):
        return [1] * len(sizes)

    total = sum(sizes)
    ideal = [parts * size / total for size in sizes]
    counts = [max(1, int(value)) for value in ideal]

    while sum(counts) > parts:
        index = max(range(len(counts)), key=lambda i: counts[i] - ideal[i])
        if counts[index] <= 1:
            break
        counts[index] -= 1
    while sum(counts) < parts:
        index = max(range(len(counts)), key=lambda i: ideal[i] - counts[i])
        counts[index] += 1
    return counts


def build_tasks(files: list[Path], parts: int) -> list[tuple[str, int, int]]:
    sizes = [path.stat().st_size for path in files]
    tasks: list[tuple[str, int, int]] = []
    for path, count in zip(files, split_counts(sizes, parts)):
        for start, end in line_starts(path, count):
            tasks.append((str(path), start, end))
    return tasks


# ---------------------------------------------------------------------------
# Mesures
# ---------------------------------------------------------------------------
def run_sequential(tasks: list[tuple[str, int, int]]) -> tuple[dict[str, Any], float]:
    started = time.perf_counter()
    stats = merge_all(process_chunk(task) for task in tasks)
    return stats, time.perf_counter() - started


def run_parallel(
    tasks: list[tuple[str, int, int]], workers: int
) -> tuple[dict[str, Any], float, float]:
    """Retourne (agregat, duree du map, duree de creation du pool)."""

    started = time.perf_counter()
    pool = mp.Pool(processes=workers)
    spawn = time.perf_counter() - started
    try:
        # Barriere : sur Windows, les processus sont lances par `spawn` et
        # importent le module a leur demarrage. Sans cette attente, le premier
        # `map` paierait l'import des workers et non le travail.
        pool.map(int, [1] * workers)
        started = time.perf_counter()
        parts = pool.map(process_chunk, tasks)
        stats = merge_all(parts)
        elapsed = time.perf_counter() - started
    finally:
        pool.close()
        pool.join()
    return stats, elapsed, spawn


def _sequential_entry(
    tasks: list[tuple[str, int, int]], queue: Any
) -> None:
    """Corps du tir sequentiel, execute dans un processus neuf."""

    started = time.perf_counter()
    cpu_started = time.process_time()
    stats = merge_all(process_chunk(task) for task in tasks)
    queue.put(
        {
            "seconds": time.perf_counter() - started,
            "cpu_seconds": time.process_time() - cpu_started,
            "digest": digest(stats),
        }
    )


def run_sequential_fresh(
    tasks: list[tuple[str, int, int]], timeout: float = 900.0
) -> tuple[dict[str, Any], float]:
    """T(1) dans un processus neuf : indispensable pour une mesure honnete.

    Un processus Python qui enchaine plusieurs passages sur 300 Mo de JSON
    ralentit (le tas se fragmente) : mesure faite plus haut, 1,7 s puis 2,6 s
    puis 5,5 s pour exactement le meme travail. Comme chaque tir parallele
    demarre des processus neufs, chaque tir sequentiel doit en faire autant.
    """

    context = mp.get_context("spawn")
    queue = context.Queue()
    started = time.perf_counter()
    process = context.Process(target=_sequential_entry, args=(tasks, queue))
    process.start()
    spawn = time.perf_counter() - started
    try:
        result = queue.get(timeout=timeout)
    except Exception:  # noqa: BLE001
        process.terminate()
        raise
    finally:
        process.join()
        queue.close()
    return result, spawn


def measure_io(files: list[Path]) -> float:
    """Lecture brute, sans parsing : plancher impose par les octets."""

    started = time.perf_counter()
    for path in files:
        with open(path, "rb") as handle:
            while handle.read(8 * 1024 * 1024):
                pass
    return time.perf_counter() - started


def amplitude(speedup: float, workers: int) -> float | None:
    """Fraction sequentielle vue par la metrique de Karp-Flatt."""

    if workers <= 1 or speedup <= 0:
        return None
    return (1 / speedup - 1 / workers) / (1 - 1 / workers)


def fit_serial_fraction(points: list[tuple[int, float]]) -> tuple[float, float]:
    """Ajuste f dans S(P) = 1 / (f + (1-f)/P), par balayage grossier."""

    usable = [(p, s) for p, s in points if p > 1]
    if not usable:
        return 0.0, 0.0

    best_f, best_error = 0.0, float("inf")
    for step in range(0, 1000):
        fraction = step / 1000
        error = 0.0
        for workers, speedup in usable:
            predicted = 1 / (fraction + (1 - fraction) / workers)
            error += (predicted - speedup) ** 2
        if error < best_error:
            best_f, best_error = fraction, error
    return best_f, (best_error / len(usable)) ** 0.5


# ---------------------------------------------------------------------------
# Affichage
# ---------------------------------------------------------------------------
def banner(text: str) -> None:
    print("\n" + "=" * 70)
    print(f"  {text}")
    print("=" * 70)


def human_bytes(size: int) -> str:
    return f"{size / 1024 / 1024:.1f} Mo"


def ascii_text(value: Any) -> str:
    """Texte sans accent pour la console.

    Certaines consoles Windows affichent l'UTF-8 avec une page de codes CJK :
    « Santé » devient alors des caracteres chinois. La sortie standard reste
    donc en ASCII pur ; le fichier JSON, lui, garde les accents en UTF-8.
    """

    text = unicodedata.normalize("NFKD", str(value))
    return text.encode("ascii", "ignore").decode("ascii")


def printable(digest_value: dict[str, Any]) -> dict[str, Any]:
    """Copie du digest dont les cles de categories sont en ASCII."""

    result = dict(digest_value)
    result["categories"] = {
        ascii_text(name): count for name, count in digest_value["categories"].items()
    }
    return result


def physical_cores() -> int | None:
    """Coeurs physiques si psutil est la, sinon on ne devine pas."""

    try:
        import psutil
    except Exception:  # noqa: BLE001
        return None
    return psutil.cpu_count(logical=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Experience 1 - loi d'Amdahl sur les archives JSONL."
    )
    parser.add_argument(
        "--files",
        nargs="+",
        default=list(DEFAULT_FILES),
        help="fichiers JSONL a traiter (defaut : offres + appels d'offres)",
    )
    parser.add_argument(
        "--workers",
        nargs="+",
        type=int,
        default=[2, 4, 8],
        help="nombres de processus a comparer, hors P=1 (defaut : 2 4 8)",
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=3,
        help="mesures par configuration, on garde la meilleure (defaut : 3)",
    )
    parser.add_argument(
        "--json",
        default="backend/lab/bigdata/results/amdahl.json",
        help="fichier de resultats (defaut : backend/lab/bigdata/results/amdahl.json)",
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="verifie le decoupage sur 2 Mo par fichier, sans chronometrage",
    )
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parents[3]
    files = [Path(item) if Path(item).is_absolute() else root / item for item in args.files]
    missing = [str(path) for path in files if not path.is_file()]
    if missing:
        print("Fichiers introuvables :", ", ".join(missing), file=sys.stderr)
        return 1

    banner("Experience 1 - loi d'Amdahl")

    workers = sorted({value for value in args.workers if value > 1})
    if len(workers) != len(set(args.workers)):
        print("  note : P = 1 correspond au temps sequentiel mesure ci-dessous.")
    if not workers:
        print("  Indiquez au moins un P superieur a 1.", file=sys.stderr)
        return 1

    if args.smoke:
        # Un seul morceau de 2 Mo par fichier, coupe sur une fin de ligne.
        tasks = []
        for path in files:
            with open(path, "rb") as handle:
                head = handle.read(2_000_000)
            end = head.rfind(b"\n") + 1
            tasks.append((str(path), 0, end))
        sequential, _ = run_sequential(tasks)
        parallel, _, _ = run_parallel(tasks, min(2, os.cpu_count() or 1))
        left, right = digest(sequential), digest(parallel)
        print(f"  morceaux         : {len(tasks)}")
        print(f"  fiches lues      : {left['records']}")
        print(f"  digest sequentiel: {printable(left)}")
        print(f"  digest parallele : {printable(right)}")
        if left != right:
            print("\n  ECHEC : le decoupage ne conserve pas les fiches.", file=sys.stderr)
            return 1
        print("\n  OK : les deux chemins produisent le meme resultat.")
        print("  Lancez maintenant la mesure complete (sans --smoke).")
        return 0

    sizes = [path.stat().st_size for path in files]
    print(f"  fichiers         : {len(files)}")
    for path, size in zip(files, sizes):
        print(f"    {path.name:16} {human_bytes(size):>9}")
    print(f"  volume total     : {human_bytes(sum(sizes))}")
    print(f"  python           : {platform.python_version()}")
    cores = physical_cores()
    suffix = f" ({cores} physiques)" if cores else ""
    print(f"  cpu logiques     : {os.cpu_count()}{suffix}")
    print(f"  repetitions      : {args.repeat} (meilleur temps conserve)")

    print("\n  lecture brute (cache chaud)...")
    io_seconds = measure_io(files)
    print(f"    {io_seconds:.2f} s pour {human_bytes(sum(sizes))}")

    # Meme decoupage pour tous les P : seule la taille du pool change. Un
    # decoupage different par P comparerait deux travaux differents.
    tasks = build_tasks(files, max(workers) * PARTITIONS_PER_WORKER)

    print("\n  warm-up sequentiel...")
    warm_stats = empty_stats()
    file_counts = {str(path): 0 for path in files}
    for task in tasks:
        part = process_chunk(task)
        merge_into(warm_stats, part)
        file_counts[task[0]] += part["records"]
    file_rows = [
        {"path": str(path), "bytes": size, "records": file_counts[str(path)]}
        for path, size in zip(files, sizes)
    ]
    for row in file_rows:
        print(f"    {Path(row['path']).name:16} {row['records']:>7} fiches")
    print(f"    decoupage        {len(tasks)} morceaux (identique pour tous les P)")

    reference = digest(warm_stats)
    sequential_runs: list[float] = []
    sequential_cpu: list[float] = []
    sequential_spawn: list[float] = []
    for index in range(args.repeat):
        result, spawn = run_sequential_fresh(tasks)
        if result["digest"] != reference:
            print("  ECHEC : resultat instable en sequentiel.", file=sys.stderr)
            return 1
        sequential_runs.append(result["seconds"])
        sequential_cpu.append(result["cpu_seconds"])
        sequential_spawn.append(spawn)
        print(
            f"    tir {index + 1}/{args.repeat} : {result['seconds']:.2f} s "
            f"(cpu {result['cpu_seconds']:.2f} s, demarrage {spawn:.2f} s)"
        )
    t1 = min(sequential_runs)
    t1_total = min(
        seconds + spawn for seconds, spawn in zip(sequential_runs, sequential_spawn)
    )

    parallel_rows: list[dict[str, Any]] = []
    for workers in workers:
        map_runs: list[float] = []
        spawn_runs: list[float] = []
        elapsed_runs: list[float] = []
        print(f"\n  P = {workers} processus ({len(tasks)} morceaux)...")
        for index in range(args.repeat):
            stats, map_seconds, spawn_seconds = run_parallel(tasks, workers)
            if digest(stats) != reference:
                print(
                    f"  ECHEC : le resultat change avec P = {workers}.",
                    file=sys.stderr,
                )
                return 1
            map_runs.append(map_seconds)
            spawn_runs.append(spawn_seconds)
            elapsed_runs.append(map_seconds + spawn_seconds)
            print(
                f"    tir {index + 1}/{args.repeat} : map {map_seconds:.2f} s "
                f"+ demarrage {spawn_seconds:.2f} s"
            )

        best_map = min(map_runs)
        speedup = t1 / best_map
        parallel_rows.append(
            {
                "workers": workers,
                "parts": len(tasks),
                "map_runs": map_runs,
                "spawn_runs": spawn_runs,
                "total_runs": elapsed_runs,
                "best_map": best_map,
                "best_total": min(elapsed_runs),
                "best_spawn": min(spawn_runs),
                "speedup": speedup,
                "efficiency": speedup / workers,
                "karp_flatt": amplitude(speedup, workers),
            }
        )

    f_fit, rmse = fit_serial_fraction(
        [(row["workers"], row["speedup"]) for row in parallel_rows]
    )
    ceiling = 1 / f_fit if f_fit > 0 else float("inf")

    print("\n  " + "-" * 66)
    print(f"  {'P':>2}  {'T map (s)':>9}  {'T total':>8}  {'S':>5}  {'E':>5}  {'f (KF)':>6}")
    print("  " + "-" * 66)
    print(f"  {1:>2}  {t1:>9.2f}  {t1_total:>8.2f}  {1.0:>5.2f}  {1.0:>5.2f}  {'-':>6}")
    for row in parallel_rows:
        kf = row["karp_flatt"]
        kf_text = f"{kf:.2f}" if kf is not None else "-"
        print(
            f"  {row['workers']:>2}  {row['best_map']:>9.2f}  "
            f"{row['best_total']:>8.2f}  {row['speedup']:>5.2f}  "
            f"{row['efficiency']:>5.2f}  {kf_text:>6}"
        )
    print("  " + "-" * 66)
    print(f"  f ajuste : {f_fit:.2f} (RMSE {rmse:.2f})")
    if ceiling != float("inf"):
        print(f"  acceleration maximale theorique : {ceiling:.1f}x")

    total_counts = reference
    print("\n  resultat agrege (identique quel que soit P) :")
    print(f"    fiches            {total_counts['records']}")
    print(f"    offres actives    {total_counts['active']}")
    print(f"    employeurs        {total_counts['employers']}")
    print(f"    localites         {total_counts['locations']}")
    print(f"    contenus uniques  {total_counts['hashes']}")
    mean_duration = total_counts["duration_sum"] / max(total_counts["durations"], 1)
    print(f"    duree moyenne     {mean_duration:.1f} j")
    print(f"    dates aberrantes  {total_counts['duration_outliers']}")
    top = sorted(total_counts["categories"].items(), key=lambda item: -item[1])[:5]
    print(
        "    categories        "
        + ", ".join(f"{ascii_text(name)} {count}" for name, count in top)
    )

    payload = {
        "meta": {
            "experience": "amdahl",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpu_logical": os.cpu_count(),
            "cpu_physical": physical_cores(),
            "files": file_rows,
            "repeat": args.repeat,
        },
        "io_seconds": io_seconds,
        "sequential": {
            "runs": sequential_runs,
            "cpu_runs": sequential_cpu,
            "spawn_runs": sequential_spawn,
            "best": t1,
            "best_total": t1_total,
        },
        "parallel": parallel_rows,
        "amdahl": {
            "f_fit": f_fit,
            "rmse": rmse,
            "max_speedup": ceiling if ceiling != float("inf") else None,
        },
        "digest": reference,
    }

    target = Path(args.json)
    if not target.is_absolute():
        target = root / target
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"\n  resultats ecrits dans {target}")
    return 0


if __name__ == "__main__":
    mp.freeze_support()
    raise SystemExit(main())
