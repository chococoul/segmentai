from playwright.sync_api import sync_playwright
from sqlalchemy import text
import pandas as pd
import re

from app.database import engine
from app.services.organisation_identity import canonical_name
from app.services import job_titles, tender_titles


def run_sync_jobs():

    jobs = []

    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=True
        )

        page = browser.new_page()

        page.goto(
            "https://malibaara.com/jobs/search",
            timeout=60000
        )

        page.wait_for_timeout(8000)

        text_content = page.locator(
            "body"
        ).inner_text()

        browser.close()

    pattern = re.compile(
        r"(?P<titre>.*?)\n"
        r"Date de Publication:\s*(?P<date_pub>.*?)\n"
        r"Date Limite:\s*(?P<date_limite>.*?)\n"
        r"(?P<secteur>.*?)\n"
        r".*?\n"
        r"Par\s+(?P<entreprise>.*?)\n",
        re.DOTALL
    )

    for match in pattern.finditer(
        text_content
    ):

        jobs.append(
            {
                "nom_entreprise":
                    match.group("entreprise").strip(),

                "date_publication":
                    match.group("date_pub").strip(),

                "type_publication":
                    "offre_emploi",

                "montant_fcfa":
                    None,

                "secteur":
                    match.group("secteur").strip(),

                "ville":
                    None,
            }
        )

    df = pd.DataFrame(jobs)

    df = df[
        ~df["nom_entreprise"]
        .str.contains(
            "Accueil|Offres D'emploi",
            na=False
        )
    ]

    # Le site écrit parfois le même client de deux façons : on écrit le nom
    # canonique à l'import, sinon le doublon revient à chaque synchronisation.
    df["nom_entreprise"] = df["nom_entreprise"].map(canonical_name)

    # Version simple : recharge les emplois

    with engine.begin() as conn:

        conn.execute(
            text(
                """
                TRUNCATE TABLE publications
                RESTART IDENTITY
                """
            )
        )

    df.to_sql(
        "publications",
        engine,
        if_exists="append",
        index=False
    )

    return len(df)


def run_sync_tenders():

    try:

        tenders = pd.read_json(
            "tenders_details.json"
        )

        tenders["organization"] = tenders["organization"].map(canonical_name)

        with engine.begin() as conn:

            conn.execute(
                text(
                    """
                    TRUNCATE TABLE tenders
                    RESTART IDENTITY
                    """
                )
            )

        tenders.to_sql(
            "tenders",
            engine,
            if_exists="append",
            index=False
        )

        return len(tenders)

    except Exception as e:

        print(
            f"Erreur tenders : {e}"
        )

        return 0


def run_sync():

    jobs_count = run_sync_jobs()

    tenders_count = run_sync_tenders()

    # `tenders_details.json` ne porte pas le titre : sans ce rattrapage, chaque
    # synchronisation reperdrait les 40 intitulés récupérés depuis l'API.
    titles = tender_titles.backfill(apply=True)

    # Même logique pour les offres d'emploi : `Jobs/list` porte le titre, le
    # fichier de synchronisation non. Sans ce rattrapage, une synchro
    # reblanchirait les intitulés à chaque passage.
    job_titles_report = job_titles.backfill(apply=True)

    total = jobs_count + tenders_count

    with engine.begin() as conn:

        conn.execute(
            text("""
                INSERT INTO sync_logs
                (
                    records,
                    status
                )
                VALUES
                (
                    :records,
                    :status
                )
            """),
            {
                "records": total,
                "status": "success"
            }
        )

    return {
        "status": "success",
        "jobs": jobs_count,
        "tenders": tenders_count,
        "titles_filled": titles["filled"],
        "job_titles_filled": job_titles_report["filled"],
        "total": total
    }