from playwright.sync_api import sync_playwright

def scrape_tenders():

    with sync_playwright() as p:

        browser = p.chromium.launch(headless=False)

        page = browser.new_page()

        page.goto(
            "https://malibaara.com/tenders/search",
            wait_until="domcontentloaded",
            timeout=60000
        )

        print(page.title())
        print(page.url)
        print(page.content()[:1000])


        page.wait_for_timeout(10000)

        text = page.locator("body").inner_text()

    with open(
        "tenders.txt",
        "w",
        encoding="utf-8"
    ) as f:
        f.write(text)

        print("tenders.txt créé ✅")

        browser.close()


if __name__ == "__main__":
    scrape_tenders()