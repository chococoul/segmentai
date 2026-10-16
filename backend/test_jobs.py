from playwright.sync_api import sync_playwright

with sync_playwright() as p:

    browser = p.chromium.launch(
        headless=False
    )

    page = browser.new_page()

    page.goto(
        "https://malibaara.com/jobs/search",
        timeout=60000
    )

    page.wait_for_timeout(10000)

    text = page.locator("body").inner_text()

print(text)

with open(
    "jobs.txt",
    "w",
    encoding="utf-8"
) as f:
    f.write(text)

    input("Entrée...")

    browser.close()