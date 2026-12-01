"""Intitulés des offres d'emploi, lus dans l'API publique du site.

`publications` est remplie par un scraping du texte de la page d'accueil : le
scraper ne retenait que l'entreprise, la date et le secteur. D'où 22 lignes sans
intitulé — on savait qui recrutait, pas pour quel poste.

L'API (`malibaara-services.com/Jobs/list` et `/archive/list`) expose `title`,
`employer` et `postedDate`. Le rapprochement se fait sur le couple **entreprise
normalisée + date de publication** : c'est exactement ce que le scraper a
conservé, et c'est un identifiant, pas une ressemblance de texte.

Quand plusieurs annonces partagent ce couple, on ne devine pas. La `category`
de l'API ne sert qu'à **écarter** : une candidate dont la catégorie renseignée
ne parle pas du `secteur` déjà en base est éliminée. Une catégorie absente
n'écarte rien — l'archive en est dépourvue sur ses 15 375 lignes, donc son
absence n'est pas une information. S'il reste plusieurs candidates, la ligne
reste vide.
"""

from __future__ import annotations

import unicodedata
from datetime import date

import requests
from sqlalchemy import text

from app.database import engine
from app.services.organisation_identity import canonical_name, normalize_key
from app.services.publications import parse_date_fr

CURRENT_URL = "https://malibaara-services.com/Jobs/list"
ARCHIVE_URL = "https://malibaara-services.com/Jobs/archive/list"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; SegmentAI-veille/1.0)",
    "Accept": "application/json",
}


def _fold(value: str | None) -> str:
    if not value:
        return ""

    decomposed = unicodedata.normalize("NFKD", str(value))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower().strip()


def _employer(entry: dict) -> str | None:
    """`employer` est un objet dans `Jobs/list`, une chaîne dans l'archive."""
    employer = entry.get("employer")
    if isinstance(employer, dict):
        employer = employer.get("companyName")
    return normalize_key(canonical_name(employer))


def _posted(entry: dict) -> date | None:
    """ISO (`2026-11-12T15:59:32.2`) pour les offres en cours, texte FR pour l'archive."""
    value = entry.get("postedDate")
    if not value:
        return None

    raw = str(value)
    if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
        try:
            return date(int(raw[:4]), int(raw[5:7]), int(raw[8:10]))
        except ValueError:
            return None

    return parse_date_fr(raw)


def _load(url: str, key: str) -> list[dict]:
    response = requests.get(url, headers=HEADERS, timeout=60)
    response.raise_for_status()
    return response.json().get(key) or []


def fetch_candidates() -> dict[tuple[str, date], list[dict]]:
    """`(entreprise normalisée, date)` → annonces candidates, sans doublon."""
    index: dict[tuple[str, date], list[dict]] = {}

    for url, key, source in (
        (ARCHIVE_URL, "archiveJobsList", "archive"),
        (CURRENT_URL, "jobsList", "current"),
    ):
        try:
            entries = _load(url, key)
        except (requests.RequestException, ValueError):
            # Une source indisponible ne doit pas empêcher l'autre d'aboutir.
            continue

        for entry in entries:
            employer = _employer(entry)
            posted = _posted(entry)
            if not employer or not posted:
                continue

            title = " ".join(str(entry.get("title") or "").split())
            if not title:
                continue

            candidates = index.setdefault((employer, posted), [])
            number = entry.get("jobNumber")

            if any(c["job_number"] == number and c["title"] == title for c in candidates):
                continue

            candidates.append(
                {
                    "title": title,
                    "category": entry.get("category"),
                    "location": entry.get("location"),
                    "job_number": number,
                    "source": source,
                }
            )

    return index


def _contradicts(secteur: str | None, category: str | None) -> bool:
    """La catégorie renseignée parle-t-elle d'un autre secteur que celui en base ?

    Le site publie un groupe (« Banque - Assurance ») là où l'API donne la
    feuille (« Banque »). Une catégorie absente n'est jamais une contradiction :
    l'archive n'en porte aucune, ce n'est donc pas une preuve.
    """
    group, leaf = _fold(secteur), _fold(category)
    if not group or not leaf:
        return False
    return not (leaf in group or group in leaf)


def backfill(apply: bool = True) -> dict:
    """Complète les `publications.titre` vides. Retourne un compte rendu."""
    index = fetch_candidates()

    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT id, nom_entreprise, date_publication, secteur, titre
                FROM publications
                ORDER BY id
                """
            )
        ).mappings().all()

    updates: list[dict] = []
    ambiguous: list[dict] = []
    unmatched: list[int] = []

    for row in rows:
        if row["titre"]:
            continue

        employer = normalize_key(canonical_name(row["nom_entreprise"]))
        posted = parse_date_fr(row["date_publication"])
        candidates = index.get((employer, posted), []) if employer and posted else []

        if not candidates:
            unmatched.append(int(row["id"]))
            continue

        # On écarte les candidates dont la catégorie contredit le secteur, puis
        # on n'écrit que s'il n'en reste qu'une. Aucune pondération, aucun vote.
        survivors = [
            candidate
            for candidate in candidates
            if not _contradicts(row["secteur"], candidate["category"])
        ]

        if len(survivors) == 1:
            updates.append({"id": row["id"], "titre": survivors[0]["title"]})
            continue

        ambiguous.append(
            {
                "id": int(row["id"]),
                "nom_entreprise": row["nom_entreprise"],
                "date_publication": row["date_publication"],
                "secteur": row["secteur"],
                "candidates": [c["title"] for c in survivors],
            }
        )

    if apply and updates:
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE publications SET titre = :titre WHERE id = :id"),
                updates,
            )

    return {
        "publications": len(rows),
        "filled": len(updates) if apply else 0,
        "pending": 0 if apply else len(updates),
        "titles": [{"id": u["id"], "titre": u["titre"]} for u in updates],
        "ambiguous": ambiguous,
        "unknown_ids": unmatched,
    }
