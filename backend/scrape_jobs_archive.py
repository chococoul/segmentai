"""Import incrémental de l'archive des offres d'emploi.

Source : `https://malibaara-services.com/Jobs/archive/list` (même donnée que
la page publique `malibaara.com/jobs/archive/list`).

Ce script remplace l'ancien `TRUNCATE + INSERT` :

* un `TRUNCATE` efface tout avant de réécrire ; si l'appel API échoue à
  mi-chemin, on perd l'archive entière ;
* il ne met jamais à jour une offre déjà connue (titre corrigé, employeur
  renommé) ;
* il ne conserve pas les métadonnées (`secteur`, `source_url`, `source_page`).

Désormais :

1. on lit l'API en une fois ;
2. on déduplique par `reference_id` (numéro d'offre du site) ;
3. on met à jour les offres existantes et on insère les nouvelles ;
4. on remplit `date_publication_date` (indispensable à la récence).

Aucune ligne n'est supprimée. Le script peut donc tourner tous les jours.
"""

from __future__ import annotations

import pandas as pd
import requests
from sqlalchemy import text

from app.database import engine
from app.services.dates_fr import parse_date_fr
from app.services.organisation_identity import canonical_name

URL = "https://malibaara-services.com/Jobs/archive/list"

STAGING = "_publications_archive_staging"


def fetch_jobs() -> pd.DataFrame:
    """Lit l'API archive et renvoie un DataFrame propre, dédupliqué."""

    response = requests.get(URL, timeout=60)
    response.raise_for_status()

    jobs = response.json().get("archiveJobsList") or []

    records = []

    for job in jobs:

        reference_id = job.get("jobNumber")

        if reference_id is None:
            continue

        records.append(
            {
                "reference_id": str(reference_id),
                "titre": job.get("title"),
                "date_publication": job.get("postedDate"),
                # Nom canonique dès l'import : sans cela, « US Embassy » et
                # « Embassy of the United States of America » réapparaissent
                # comme deux clients à chaque synchronisation.
                "nom_entreprise": canonical_name(job.get("employer")),
            }
        )

    df = pd.DataFrame(records)

    if df.empty:
        raise RuntimeError(
            "Archive vide : l'API n'a renvoyé aucune offre. "
            "La base existante est conservée."
        )

    # Le même numéro peut apparaître deux fois dans la réponse : on garde la
    # dernière version, la plus récente.
    df = df.drop_duplicates(subset=["reference_id"], keep="last")

    # On stocke la date au format ISO dans la table de transit ; la conversion
    # en `date` est faite par PostgreSQL à l'insertion.
    df["date_publication_date"] = df["date_publication"].map(
        lambda value: (
            parsed.isoformat()
            if (parsed := parse_date_fr(value)) is not None
            else None
        )
    )

    df["scraped_at"] = pd.Timestamp.now()

    return df


def upsert_jobs(df: pd.DataFrame) -> dict[str, int]:

    df.to_sql(
        STAGING,
        engine,
        if_exists="replace",
        index=False,
        chunksize=1000,
    )

    with engine.begin() as conn:

        updated = conn.execute(
            text(
                f"""
                UPDATE publications_archive AS a
                SET titre = s.titre,
                    date_publication = s.date_publication,
                    date_publication_date =
                        NULLIF(trim(s.date_publication_date), '')::date,
                    nom_entreprise = s.nom_entreprise,
                    scraped_at = s.scraped_at
                FROM {STAGING} AS s
                WHERE a.reference_id = s.reference_id
                """
            )
        ).rowcount

        inserted = conn.execute(
            text(
                f"""
                INSERT INTO publications_archive
                (
                    reference_id,
                    titre,
                    date_publication,
                    date_publication_date,
                    nom_entreprise,
                    scraped_at
                )
                SELECT
                    s.reference_id,
                    s.titre,
                    s.date_publication,
                    NULLIF(trim(s.date_publication_date), '')::date,
                    s.nom_entreprise,
                    s.scraped_at
                FROM {STAGING} AS s
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM publications_archive AS a
                    WHERE a.reference_id = s.reference_id
                )
                """
            )
        ).rowcount

        conn.execute(text(f"DROP TABLE {STAGING}"))

    return {
        "recues": len(df),
        "mises_a_jour": updated,
        "inserees": inserted,
    }


def scrape_jobs_archive() -> dict[str, int]:

    df = fetch_jobs()

    report = upsert_jobs(df)

    print(
        f"{report['recues']} offres reçues · "
        f"{report['mises_a_jour']} mises à jour · "
        f"{report['inserees']} nouvelles"
    )

    return report


if __name__ == "__main__":

    scrape_jobs_archive()
