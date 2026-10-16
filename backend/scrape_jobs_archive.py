import requests
import pandas as pd

from sqlalchemy import text

from app.database import engine


URL = "https://malibaara-services.com/Jobs/archive/list"


def scrape_jobs_archive():

    response = requests.get(URL)

    response.raise_for_status()

    data = response.json()

    jobs = data["archiveJobsList"]

    records = []

    for job in jobs:

        records.append(
            {
                "reference_id": str(job.get("jobNumber")),
                "titre": job.get("title"),
                "date_publication": job.get("postedDate"),
                "nom_entreprise": job.get("employer")
            }
        )

    df = pd.DataFrame(records)

    print(f"{len(df)} archives récupérées")

    with engine.begin() as conn:

        conn.execute(
            text("""
                TRUNCATE TABLE publications_archive
                RESTART IDENTITY
            """)
        )

    df.to_sql(
        "publications_archive",
        engine,
        if_exists="append",
        index=False
    )

    return df

if __name__ == "__main__":

    df = scrape_jobs_archive()

    print(df.head())

    print(df.shape)