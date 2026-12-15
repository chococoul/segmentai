"""Captures d'écran de la démonstration publique.

Le rendu est produit à 1440 px de large (desktop), à partir des données
synthétiques : aucune donnée client réelle n'apparaît.

    .\\.venv\\Scripts\\python.exe scripts\\captures_demo.py

Par défaut la source est le site public. Pour capturer avant déploiement, on
peut viser le serveur local (`vite preview`) avec la variable d'environnement :

    $env:SEGMENTAI_BASE = "http://localhost:5180"

Le navigateur utilisé est Chrome installé sur la machine (channel="chrome"),
pour éviter le téléchargement des binaires Playwright.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("SEGMENTAI_BASE", "https://segmentai-wine.vercel.app")
RACINE = Path(__file__).resolve().parents[2]
SORTIE = RACINE / "screenshots"

# `n8n` n'existe pas sur la démonstration publique : l'écran Automatisations
# est volontairement absent du menu, on ne le capture donc pas.
PAGES = [
    ("dashboard.png", "/", "Aujourd"),
    ("pilotage.png", "/pilotage", "Pilotage"),
    ("clients.png", "/customers", "Clients"),
    ("contrats.png", "/contrats", "Contrats"),
    ("reactivation-clients.png", "/reactivation-clients", "Réactivation"),
    ("veille.png", "/veille", "Preuves de veille"),
]


def attendre(page) -> None:
    """Attend la fin de l'écran de chargement et des appels API."""

    page.wait_for_load_state("networkidle", timeout=90_000)
    page.wait_for_function(
        """() => {
            const texte = document.body.innerText || "";
            return !texte.includes("Chargement de SegmentAI") && texte.trim().length > 200;
        }""",
        timeout=90_000,
    )
    page.wait_for_timeout(1200)


def capturer(page, nom: str) -> None:
    cible = SORTIE / nom
    page.screenshot(path=str(cible), full_page=True)
    print(f"  {nom} - {cible.stat().st_size // 1024} Ko")


def main() -> int:
    SORTIE.mkdir(parents=True, exist_ok=True)
    print(f"Source : {BASE}")

    with sync_playwright() as p:
        navigateur = p.chromium.launch(channel="chrome", headless=True)
        contexte = navigateur.new_context(
            viewport={"width": 1440, "height": 900},
            device_scale_factor=2,
            locale="fr-FR",
            timezone_id="Africa/Bamako",
        )
        page = contexte.new_page()

        for nom, chemin, repere in PAGES:
            url = BASE + chemin
            print(f"-> {url}")
            page.goto(url, wait_until="domcontentloaded", timeout=120_000)
            attendre(page)

            # Un contrat sélectionné montre le détail et le panneau de
            # renouvellement : plus parlant qu'une liste vide à droite.
            if chemin == "/contrats":
                premier = page.locator(".list-item").first
                if premier.count():
                    premier.click()
                    page.wait_for_timeout(1500)

            if repere not in page.inner_text("body"):
                print(f"  ! repere << {repere} >> absent, capture quand meme")

            capturer(page, nom)

        # Fiche client : on ouvre la première ligne du tableau des clients.
        page.goto(BASE + "/customers", wait_until="domcontentloaded", timeout=120_000)
        attendre(page)
        lien = page.locator('a[href^="/clients/"]').first
        if lien.count():
            lien.click()
            attendre(page)
            capturer(page, "client-details.png")
        else:
            print("  ! aucune fiche client trouvee")

        contexte.close()
        navigateur.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
