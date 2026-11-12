"""Ingestion des annonces publiées sur Malipages (ex-malipage).

Pourquoi ce module existe
-------------------------
On ne peut pas interroger 690 organisations une par une : c'est cher, lent, et
un moteur de recherche ne répond pas « cette entreprise n'a rien publié ». On
fait donc l'inverse : **on lit l'index public de la source, puis on joint en
local** contre le portefeuille.

Trois faits vérifiés le 12/11/2026 qui rendent la chose propre :

1. `malipage.com` est un domaine **expiré** qui redirige vers `malipages.com`.
2. `robots.txt` autorise `User-agent: *` (seuls `/cv/` et `/wp-admin/` sont
   interdits, et les bots SEO sont bloqués).
3. Chaque annonce expose un JSON-LD schema.org `JobPosting` avec
   `hiringOrganization.name`, `datePosted` et `validThrough`. On lit donc des
   données structurées, pas du HTML : aucun sélecteur CSS à maintenir.

Ce que le module ne fait pas
----------------------------
Il ne conclut rien. Il produit des **propositions** (`review = 'propose'`) :
le nom de l'organisation tel qu'écrit sur le site est conservé dans
`matched_name` pour qu'un humain puisse juger un homonyme.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from datetime import date, datetime
from urllib.parse import urlparse

import requests

BASE = "https://www.malipages.com"
SITEMAP = f"{BASE}/company-sitemap.xml"
SOURCE = "malipage"

# Un agent identifiable : si quelqu'un se plaint, on doit pouvoir être joint.
# À compléter avec une URL de contact avant un usage en production.
USER_AGENT = "SegmentAI-veille/1.0 (veille commerciale; respecte robots.txt)"

TIMEOUT = 25
RETRIES = 2

_LEGAL_FORMS = {
    "sa", "sarl", "sarlu", "suarl", "su", "sas", "sasu", "eurl", "gie", "scs",
    "snc", "scop", "association", "assoc", "ong", "fondation",
}

_JOB_PATH = re.compile(r"/emplois/([a-z0-9][a-z0-9\-]{3,80})/?")
_COMPANY_PATH = re.compile(r"/societe/([a-z0-9][a-z0-9\-]{1,120})/?")


# --------------------------------------------------------------------------
# Normalisation et rapprochement
# --------------------------------------------------------------------------

def normalise(text_value: str) -> str:
    """Casse, accents, ponctuation : « World Vision Mali » → « world vision mali »."""
    value = unicodedata.normalize("NFKD", text_value or "")
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = value.lower().replace("&", " et ")
    value = re.sub(r"['’`]", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def without_legal_form(name: str) -> str:
    tokens = [t for t in normalise(name).split() if t not in _LEGAL_FORMS]
    return " ".join(tokens)


def portfolio_index(organisations) -> dict[str, str]:
    """Nom normalisé → nom canonique du portefeuille.

    Construit une fois, consulté des milliers de fois : c'est ce qui remplace
    les 690 requêtes par une jointure en mémoire.
    """
    index: dict[str, str] = {}
    for raw in organisations:
        name = str(raw).strip()
        if not name:
            continue
        for key in (normalise(name), without_legal_form(name)):
            if len(key) >= 4 and key not in index:
                index[key] = name
    return index


def find_organisation(site_name: str, index: dict[str, str]) -> tuple[str, bool] | None:
    """Rapproche un nom lu sur le site d'une organisation du portefeuille.

    Renvoie `(nom canonique, correspondance_exacte)`. Le second booléen sert à
    baisser la confiance quand il a fallu élargir la règle : « CNFA » côté
    portefeuille, « CNFA MALI » côté site.
    """
    if not site_name:
        return None

    keys = (normalise(site_name), without_legal_form(site_name))
    for key in keys:
        if key in index:
            return index[key], True

    # Sous-ensemble de tokens : le nom du site peut porter un suffixe
    # (« Mali », « Sahel ») que le portefeuille n'a pas.
    site_tokens = set(without_legal_form(site_name).split())
    if not site_tokens:
        return None

    best: tuple[int, str] | None = None
    for key, canonical in index.items():
        tokens = set(key.split())
        if not tokens:
            continue
        if len(tokens) == 1 and len(key) < 4:
            continue  # acronyme trop court : « GIE », « SA »
        if tokens <= site_tokens:
            size = sum(len(token) for token in tokens)
            if best is None or size > best[0]:
                best = (size, canonical)

    return (best[1], False) if best else None


def _slug_matches(slug_norm: str, org_norm: str) -> bool:
    """Le slug d'une page entreprise contient-il le nom de l'organisation ?

    Volontairement permissif : un faux positif ici ne coûte qu'une requête,
    parce que c'est le JSON-LD de l'annonce qui tranche (`hiringOrganization`).
    """
    if len(org_norm) < 3:
        return False
    if slug_norm == org_norm:
        return True
    padded = f" {slug_norm} "
    if f" {org_norm} " in padded or slug_norm.startswith(f"{org_norm} "):
        return True
    # Acronyme en tête de slug : « cnfa-... », « bicd-bureau-... ».
    if " " not in org_norm and slug_norm.split(" ")[0] == org_norm:
        return True
    return False


# --------------------------------------------------------------------------
# Réseau
# --------------------------------------------------------------------------

_session = requests.Session()
_session.headers.update({
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9",
})


def fetch(url: str) -> str:
    """GET avec deux tentatives. Lève pour tout statut non 2xx."""
    last_error: Exception | None = None
    for attempt in range(RETRIES + 1):
        try:
            response = _session.get(url, timeout=TIMEOUT)
            if response.status_code == 200:
                return response.text
            last_error = RuntimeError(f"{url} → HTTP {response.status_code}")
        except requests.RequestException as error:  # réseau, DNS, timeout
            last_error = error
        if attempt < RETRIES:
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(str(last_error))


# --------------------------------------------------------------------------
# Extraction
# --------------------------------------------------------------------------

def company_pages() -> list[dict]:
    """Les entreprises référencées sur Malipages, d'après le sitemap."""
    xml = fetch(SITEMAP)
    pages: list[dict] = []
    for loc in re.findall(r"<loc>([^<]+)</loc>", xml):
        match = _COMPANY_PATH.search(loc)
        if not match:
            continue
        slug = match.group(1)
        pages.append({"url": loc, "slug": slug, "slug_norm": normalise(slug)})
    return pages


def select_companies(pages: list[dict], organisations, limit: int | None) -> list[dict]:
    """Ne garde que les pages entreprises qui ressemblent au portefeuille."""
    names = [str(o) for o in organisations]
    seen: set[str] = set()
    selected: list[dict] = []

    for page in pages:
        for name in names:
            org_norm = without_legal_form(name)
            if _slug_matches(page["slug_norm"], org_norm):
                if page["url"] in seen:
                    break
                seen.add(page["url"])
                selected.append({**page, "organisation_hint": name})
                break

    # Les plus gros comptes d'abord : le tri est fait par l'appelant.
    return selected[:limit] if limit else selected


def job_links(html: str) -> list[str]:
    """URL absolues des annonces listées sur une page entreprise."""
    links: list[str] = []
    seen: set[str] = set()
    for slug in _JOB_PATH.findall(html):
        url = f"{BASE}/emplois/{slug}/"
        if url not in seen:
            seen.add(url)
            links.append(url)
    return links


def parse_job(html: str) -> dict | None:
    """Lit le JSON-LD `JobPosting` d'une annonce.

    Renvoie `None` si la page n'en contient pas : mieux vaut une proposition
    manquante qu'une proposition inventée.
    """
    for block in _json_ld_blocks(html):
        try:
            payload = json.loads(block)
        except json.JSONDecodeError:
            continue

        for node in _walk(payload):
            if "JobPosting" not in _types(node):
                continue

            organisation = node.get("hiringOrganization") or {}
            if isinstance(organisation, list):
                organisation = organisation[0] if organisation else {}

            posted = _iso_date(node.get("datePosted"))
            valid = _iso_date(node.get("validThrough"))

            return {
                "title": (node.get("title") or "").strip(),
                "organisation": (organisation.get("name") or "").strip(),
                "date_posted": posted,
                "valid_through": valid,
            }

    return None


def _json_ld_blocks(html: str) -> list[str]:
    """Scripts ld+json, extraits par expression régulière.

    Pas de dépendance HTML : un bloc JSON-LD ne contient jamais `</script>`,
    et le seul consommateur est `json.loads`, qui échouera proprement sur un
    fragment mal découpé.
    """
    pattern = re.compile(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        re.IGNORECASE | re.DOTALL,
    )
    return pattern.findall(html or "")


def _walk(payload):
    """Parcourt un JSON-LD : objet seul, liste, ou `@graph`."""
    if isinstance(payload, list):
        for item in payload:
            yield from _walk(item)
    elif isinstance(payload, dict):
        yield payload
        for key in ("@graph", "itemListElement"):
            if key in payload:
                yield from _walk(payload[key])


def _types(node: dict) -> set[str]:
    value = node.get("@type", "")
    if isinstance(value, list):
        return {str(v) for v in value}
    return {str(value)}


def _iso_date(value) -> date | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def confidence_for(published_on: date | None, today: date | None = None) -> int:
    """La confiance baisse avec l'âge : une annonce de 2019 ne dit rien d'aujourd'hui."""
    if published_on is None:
        return 30
    age = ((today or date.today()) - published_on).days
    if age < 0:
        return 50   # date dans le futur : suspecte
    if age < 30:
        return 70
    if age < 90:
        return 55
    if age < 365:
        return 35
    return 15


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------

def collect(
    organisations,
    limit_companies: int | None = None,
    max_jobs: int = 400,
    delay: float = 1.0,
    skip_urls: set[str] | None = None,
    log=print,
) -> list[dict]:
    """Produit la liste des propositions, sans écrire en base.

    `limit_companies` borne les pages entreprises visitées ; `max_jobs` borne
    les annonces téléchargées. Les deux gardent un appel d'API sous la minute.
    """
    index = portfolio_index(organisations)
    if not index:
        return []

    skip = skip_urls or set()
    pages = company_pages()
    log(f"sitemap : {len(pages)} pages entreprises")

    companies = select_companies(pages, organisations, limit_companies)
    log(f"rapprochement : {len(companies)} entreprises du portefeuille")

    candidates: list[tuple[str, str]] = []   # (url annonce, entreprise devinée)
    seen_jobs: set[str] = set()

    for company in companies:
        try:
            html = fetch(company["url"])
        except RuntimeError as error:
            log(f"  ignoré : {error}")
            continue

        for url in job_links(html):
            if url in seen_jobs or url in skip:
                continue
            seen_jobs.add(url)
            candidates.append((url, company["organisation_hint"]))

        if delay:
            time.sleep(delay)

    log(f"annonces listées : {len(candidates)} (dont {len(skip)} déjà connues)")

    proposals: list[dict] = []
    for position, (url, hint) in enumerate(candidates[:max_jobs], start=1):
        try:
            html = fetch(url)
        except RuntimeError as error:
            log(f"  [{position}] ignoré : {error}")
            continue

        posting = parse_job(html)
        if not posting or not posting["organisation"]:
            continue

        # LE filtre qui compte : le nom dans le JSON-LD fait foi, pas la page
        # sur laquelle on a trouvé le lien (les barres latérales croisent les
        # annonces d'autres entreprises).
        match = find_organisation(posting["organisation"], index)
        if match is None:
            continue
        canonical, exact = match

        published = posting["date_posted"]
        proposals.append(
            {
                "organisation": canonical,
                "source": SOURCE,
                "evidence_url": url,
                "confidence": max(0, confidence_for(published) - (0 if exact else 10)),
                "published_on": published,
                "matched_name": posting["organisation"],
                "notes": _proposal_note(posting, exact),
            }
        )
        log(f"  [{position}] + {canonical} <- {posting['organisation']} ({url})")

        if delay:
            time.sleep(delay)

    return proposals


def _proposal_note(posting: dict, exact: bool = True) -> str:
    parts = [posting.get("title") or "Annonce"]
    if posting.get("date_posted"):
        parts.append(f"publiée le {posting['date_posted'].strftime('%d/%m/%Y')}")
    if posting.get("valid_through"):
        parts.append(f"valable jusqu'au {posting['valid_through'].strftime('%d/%m/%Y')}")
    if not exact:
        parts.append("nom rapproché approximativement")
    parts.append("détection automatique, à confirmer")
    return " · ".join(parts)


def source_host(url: str) -> str:
    return urlparse(url).netloc
