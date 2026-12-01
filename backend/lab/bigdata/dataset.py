"""Corpus commun du laboratoire Big Data.

Les experiences 2 (skew) et 3 (T(1)/T(P)) doivent lire **exactement les memes
lignes** : un seul export Parquet sert de source a Spark, DuckDB et (apres
chargement) PostgreSQL.

Deux fichiers sont produits :

- `events_malibaara.parquet` : les 18 285 fiches reelles (offres + appels
  d'offres), sans les tenants de demonstration ;
- `events_malibaara_xN_hotM.parquet` : le corpus amplifie pour l'experience
  de skew. Il combine deux effets, volontairement separes :

  1. une replication **uniforme** xN (`range(N)`) : elle ne cree aucune
     asymetrie, elle augmente seulement le volume pour que la duree des
     taches soit mesurable ;
  2. une replication **ciblee** de la cle nulle xM : 32,4 % des fiches n'ont
     pas d'organisation. A l'echelle reelle, ce n'est pas assez pour saturer
     une partition ; on simule donc un cas de production ou une cle par
     defaut represente les deux tiers du volume. Le scenario est etiquete
     comme tel dans le rapport.

`data/` est ignore par git : ces fichiers sont des artefacts regenerables.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

PROJECT_DIR = Path(__file__).resolve().parents[3]
DUCKDB_FILE = PROJECT_DIR / "data" / "warehouse" / "segmentai.duckdb"
LAB_DIR = PROJECT_DIR / "data" / "lab"

BASE_FILE = LAB_DIR / "events_malibaara.parquet"

# Colonnes strictement identiques dans les trois moteurs.
SELECTION = """
    select
        organisation,
        occurred_on,
        event_type,
        cast(unit_value as double) as unit_value,
        source,
        source_ref
    from main_silver.silver_event
    where tenant_id = 'malibaara'
"""

COLONNES = "organisation, occurred_on, event_type, unit_value, source, source_ref"


def skew_file(copies: int, hot: int) -> Path:
    return LAB_DIR / f"events_malibaara_x{copies}_hot{hot}.parquet"


def uniform_file(copies: int) -> Path:
    return LAB_DIR / f"events_malibaara_x{copies}.parquet"


def _export(sql: str, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(DUCKDB_FILE), read_only=True) as conn:
        conn.execute(f"COPY ({sql}) TO '{target.as_posix()}' (FORMAT PARQUET)")
    return target


def build(copies: int = 10, hot: int = 30, force: bool = False) -> dict[str, Path]:
    """Ecrit les Parquet manquants et retourne leurs chemins."""

    if not DUCKDB_FILE.is_file():
        raise FileNotFoundError(f"entrepot introuvable : {DUCKDB_FILE}")

    base = BASE_FILE
    if force or not base.is_file():
        _export(SELECTION, base)

    amplifie = skew_file(copies, hot)
    if force or not amplifie.is_file():
        _export(
            f"""
            with base as ({SELECTION})
            select {COLONNES} from base, range({copies})
            union all
            select {COLONNES} from base, range({hot})
            where organisation is null
            """,
            amplifie,
        )

    return {"base": base, "amplifie": amplifie}


def build_uniform(copies: int = 100, force: bool = False) -> Path:
    """Corpus amplifie **uniformement**, sans asymetrie ajoutee.

    C'est la source de l'experience 3 : on mesure T(1)/T(P), et non l'effet
    d'une cle chaude. Chaque fiche est donc repliquee `copies` fois, ce qui
    conserve exactement les proportions des 18 285 fiches reelles.
    """

    if not DUCKDB_FILE.is_file():
        raise FileNotFoundError(f"entrepot introuvable : {DUCKDB_FILE}")

    if not BASE_FILE.is_file():
        _export(SELECTION, BASE_FILE)

    target = uniform_file(copies)
    if force or not target.is_file():
        _export(
            f"select {COLONNES} from ({SELECTION}) as e, range({copies})",
            target,
        )
    return target


if __name__ == "__main__":  # pragma: no cover
    for nom, chemin in build().items():
        taille = chemin.stat().st_size / 1024 / 1024
        print(f"{nom:10} {chemin}  ({taille:.1f} Mo)")
