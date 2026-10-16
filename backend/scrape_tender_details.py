from playwright.sync_api import sync_playwright
import json
import re

with open(
    "tender_links.json",
    "r",
    encoding="utf-8"
) as f:
    links = json.load(f)

tenders = []

with sync_playwright() as p:

    browser = p.chromium.launch(
        headless=False
    )

    page = browser.new_page()

    for item in links:

        raw_url = item["url"]

        match = re.search(
            r"https://malibaara\.com/tenders/details/\d+",
            raw_url
        )

        if not match:
            continue

        url = match.group(0)

        print(f"Scraping {url}")

        try:

            page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=60000
            )

            page.wait_for_timeout(3000)

            text = page.locator("body").inner_text()

            org_match = re.search(
                r"Entreprise\s*\n([^\n]+)",
                text
            )

            cat_match = re.search(
                r"Catégorie\s*\n([^\n]+)",
                text
            )

            city_match = re.search(
                r"Ville\s*\n([^\n]+)",
                text
            )

            pub_match = re.search(
                r"Date de publication\s*\n([^\n]+)",
                text
            )

            deadline_match = re.search(
                r"Date limite de dépot\s*\n([^\n]+)",
                text
            )

            organization = (
                org_match.group(1).strip()
                if org_match else None
            )

            category = (
                cat_match.group(1).strip()
                if cat_match else None
            )

            city = (
                city_match.group(1).strip()
                if city_match else None
            )

            publication_date = (
                pub_match.group(1).strip()
                if pub_match else None
            )

            deadline = (
                deadline_match.group(1).strip()
                if deadline_match else None
            )

            tenders.append(
                {
                    "url": url,
                    "organization": organization,
                    "category": category,
                    "city": city,
                    "publication_date": publication_date,
                    "deadline": deadline
                }
            )

            print(
                f"✅ {organization} | {category} | {city}"
            )

        except Exception as e:

            print(f"❌ {url}")
            print(e)

    browser.close()

with open(
    "tenders_details.json",
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        tenders,
        f,
        ensure_ascii=False,
        indent=4
    )

print(
    f"{len(tenders)} fiches enregistrées ✅"
)
