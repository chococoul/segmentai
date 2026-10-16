from playwright.sync_api import sync_playwright

with sync_playwright() as p:

    browser = p.chromium.launch(
        headless=False
    )

    page = browser.new_page()

    page.goto(
        "https://www.malibaara.com",
        timeout=60000
    )

    print("Titre :", page.title())

    page.screenshot(
        path="malibaara_home.png",
        full_page=True
    )

    print("URL :", page.url)

    input("Appuyez sur Entrée...")

    browser.close()