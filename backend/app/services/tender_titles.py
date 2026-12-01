"""Intitulés des appels d'offres, récupérés depuis l'API du site source.

`tenders` a été importée depuis `tenders_details.json`, un dump qui ne
contenait pas le titre. Résultat : 41 lignes sans objet, dont on ne pouvait pas
dire ce qui était acheté — et deux organisations différentes peuvent publier le
même jour sur le même secteur.

Le site expose un JSON public (`malibaara-services.com/Tenders/…`) qui porte
`tenderNumber` et `title`. `Tenders/list` couvre les appels en cours,
`Tenders/archive/list` les clos : on interroge les deux, et l'appel en cours
prime en cas de doublon.

Aucune invention : un appel absent des deux listes reste sans titre. On préfère
une case vide à un intitulé faux.
"""

from __future__ import annotations

import re

import requests
from sqlalchemy import text

from app.database import engine

CURRENT_URL = "https://malibaara-services.com/Tenders/list"
ARCHIVE_URL = "https://malibaara-services.com/Tenders/archive/list"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; SegmentAI-veille/1.0)",
    "Accept": "application/json",
}


def tender_number(url: str | None) -> int | None:
    """`…/tenders/details/3937` → `3937`."""
    if not url:
        return None

    match = re.search(r"(\d+)\s*$", str(url))
    return int(match.group(1)) if match else None


def _load(url: str, key: str) -> list[dict]:
    response = requests.get(url, headers=HEADERS, timeout=60)
    response.raise_for_status()
    return response.json().get(key) or []


def fetch_titles() -> dict[int, str]:
    """`tenderNumber` → `title`, archive puis appels en cours (prioritaires)."""
    titles: dict[int, str] = {}

    for url, key in ((ARCHIVE_URL, "archiveTendersList"), (CURRENT_URL, "tendersList")):
        try:
            entries = _load(url, key)
        except (requests.RequestException, ValueError):
            # Une source indisponible ne doit pas empêcher l'autre d'aboutir.
            continue

        for entry in entries:
            try:
                number = int(entry.get("tenderNumber"))
            except (TypeError, ValueError):
                continue

            title = entry.get("title")
            if title and str(title).strip():
                titles[number] = " ".join(str(title).split())

    return titles


def backfill(apply: bool = True) -> dict:
    """Complète les `tenders.title` vides. Retourne un compte rendu."""
    titles = fetch_titles()

    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, url, title FROM tenders ORDER BY id")
        ).mappings().all()

    updates: list[dict] = []
    unknown: list[int] = []

    for row in rows:
        if row["title"]:
            continue

        title = titles.get(tender_number(row["url"]))
        if title:
            updates.append({"id": row["id"], "title": title})
        else:
            unknown.append(int(row["id"]))

    if apply and updates:
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE tenders SET title = :title WHERE id = :id"),
                updates,
            )

    return {
        "tenders": len(rows),
        "titles_from_source": len(titles),
        "filled": len(updates) if apply else 0,
        "pending": 0 if apply else len(updates),
        "unknown_ids": unknown,
    }
