"""Backfill rejouable des archives Malibaara (offres d'emploi et appels d'offres).

Lit les index d'archives de l'API publique `malibaara-services.com`, récupère
chaque fiche détail, la normalise et écrit :

- `jobs.jsonl` / `tenders.jsonl` : un objet par fiche, 29 champs, UTF-8 ;
- `coverage.json` : volumes, taux de remplissage, erreurs et étiquettes.

Aucune donnée confidentielle n'est conservée : le champ `employer.password`
renvoyé par l'API est systématiquement écarté, et seul un sous-ensemble de
clés employeur est écrit. Les fiches détail assainies sont mises en cache sous
`.cache/malibaara/{jobs,tenders}/` pour rendre le backfill rejouable et
idempotent.

Usage :

    python backfill_malibaara.py --kind both --workers 6 --out data/backfill
    python backfill_malibaara.py --kind tenders --workers 4
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from html import unescape
from pathlib import Path

import requests

BASE_URL = "https://malibaara-services.com"
DEFAULT_CACHE_DIR = Path(".cache/malibaara")

# Seul sous-ensemble conservé de l'objet `employer` renvoyé par l'API. Le champ
# `password` (et tout autre champ) est écarté : on n'écrit jamais de secret.
EMPLOYER_WHITELIST = (
    "id",
    "companyName",
    "email",
    "companyEmailContact",
    "companyPhoneNumber1Contact",
    "companyPhoneNumber2Contact",
    "logoUrl",
)

# Le endpoint archive/details renvoie "0001-01-01T00:00:00" comme date nulle.
NULL_DATE_YEAR = 1
# Une date limite antérieure à 2000 est conservée mais signalée comme suspecte.
ANCIENT_YEAR = 2000
# Une date limite à plus de deux ans de la publication est signalée.
FAR_FUTURE_DAYS = 730

SITE_URL = "https://malibaara.com"

KINDS = {
    "jobs": {
        "list_path": "/Jobs/archive/list",
        "details_path": "/Jobs/archive/details/{number}",
        "list_key": "archiveJobsList",
        "number_key": "jobNumber",
        "source_path": "/jobs/details/{number}",
    },
    "tenders": {
        "list_path": "/Tenders/archive/list",
        "details_path": "/Tenders/archive/details/{number}",
        "list_key": "archiveTendersList",
        "number_key": "tenderNumber",
        "source_path": "/tenders/details/{number}",
    },
}


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

def _get_json(url: str, retries: int = 5, timeout: int = 60) -> dict:
    """GET avec retries sur 429 et 5xx, puis parse JSON."""

    last_error: Exception | None = None

    for attempt in range(retries):
        try:
            response = requests.get(url, timeout=timeout)
        except requests.RequestException as exc:
            last_error = exc
            time.sleep(2 ** attempt)
            continue

        if response.status_code == 429:
            time.sleep(2 ** attempt)
            continue

        if response.status_code >= 500:
            last_error = RuntimeError(f"HTTP {response.status_code}")
            time.sleep(2 ** attempt)
            continue

        response.raise_for_status()
        return response.json()

    raise last_error or RuntimeError(f"GET {url} a échoué après {retries} essais")


# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------

def _sanitize_employer(employer: dict | None) -> dict:
    """Ne conserve que les clés en liste blanche de l'objet employeur."""

    if not isinstance(employer, dict):
        return {}

    return {
        key: employer[key]
        for key in EMPLOYER_WHITELIST
        if key in employer and employer[key] is not None
    }


def _strip_html(html: str | None) -> str:
    """Convertit une description HTML en texte brut, sans balises."""

    if not html:
        return ""

    text = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.IGNORECASE)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    return text.strip()


def _parse_iso_date(value) -> date | None:
    """Parse la partie date d'une valeur ISO renvoyée par l'API."""

    if value is None:
        return None

    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _closing_info(closing_raw, posted: date | None) -> tuple[str | None, str | None]:
    """Retourne (closing_date_iso, anomalie) pour une date limite brute.

    - "0001-01-01" (ou année nulle) → aucune date limite ;
    - année < 2000 mais valide → conservée, anomalie "avant_2000" ;
    - antérieure à la publication → anomalie "avant_publication" ;
    - à plus de deux ans de la publication → anomalie "plus_de_2_ans".
    """

    closing = _parse_iso_date(closing_raw)

    if closing is None or closing.year <= NULL_DATE_YEAR:
        return None, None

    if closing.year < ANCIENT_YEAR:
        return closing.isoformat(), "avant_2000"

    if posted is not None:
        if closing < posted:
            return closing.isoformat(), "avant_publication"
        if (closing - posted).days > FAR_FUTURE_DAYS:
            return closing.isoformat(), "plus_de_2_ans"

    return closing.isoformat(), None


# ---------------------------------------------------------------------------
# Extraction heuristique (texte de la description)
# ---------------------------------------------------------------------------

_FR_MONTHS = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4,
    "mai": 5, "juin": 6, "juillet": 7, "août": 8, "aout": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
}

_INFERRED_DATE_PATTERNS = [
    re.compile(
        r"au plus tard le\s+(\d{1,2})[/ ](\d{1,2}|" + "|".join(_FR_MONTHS) + r")[/ ](\d{4})",
        re.IGNORECASE,
    ),
    re.compile(
        r"avant le\s+(\d{1,2})[/ ](\d{1,2}|" + "|".join(_FR_MONTHS) + r")[/ ](\d{4})",
        re.IGNORECASE,
    ),
    re.compile(
        r"date limite[^\n]{0,40}?(\d{1,2})[/.](\d{1,2})[/.](\d{4})",
        re.IGNORECASE,
    ),
]


def _infer_closing_date(text: str) -> tuple[str | None, float | None]:
    """Tente de retrouver une date limite dans le texte (confiance modeste)."""

    for pattern in _INFERRED_DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue

        day, month, year = match.group(1), match.group(2), match.group(3)

        try:
            day_int = int(day)
            year_int = int(year)
        except ValueError:
            continue

        month_int = _FR_MONTHS.get(month.lower())
        if month_int is None:
            try:
                month_int = int(month)
            except ValueError:
                continue

        try:
            inferred = date(year_int, month_int, day_int)
        except ValueError:
            continue

        # Une date trouvée par expression régulière reste une supposition.
        return inferred.isoformat(), 0.6

    return None, None


_AMOUNT_RE = re.compile(
    r"(\d{1,3}(?:[\s.]\d{3})+|\d{4,})\s*(?:F\s*\.?\s*CFA|FCFA|francs?\s*CFA)",
    re.IGNORECASE,
)

_NUMBER_WORD_RE = re.compile(
    r"\b(un|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|quinze|vingt|"
    r"trente|quarante|cinquante|cent|deux\s*cents|cinq\s*cents)\s+"
    r"(millions?|milliards?|mille)",
    re.IGNORECASE,
)

_NUMBER_WORDS = {
    "un": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6,
    "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "quinze": 15, "vingt": 20,
    "trente": 30, "quarante": 40, "cinquante": 50, "cent": 100,
}

_BUDGET_KEYWORDS = (
    ("budget", "budget"),
    ("frais de dossier", "frais_dossier"),
    ("seuil", "seuil_financier"),
    ("caution", "caution"),
    ("prix", "prix"),
)


def _to_int_amount(raw: str) -> int | None:
    digits = re.sub(r"[^\d]", "", raw)
    if not digits:
        return None
    return int(digits)


def _extract_amounts(text: str) -> list[dict]:
    """Repère les montants FCFA numériques dans le texte."""

    out = []

    for match in _AMOUNT_RE.finditer(text):
        raw = match.group(0)
        amount = _to_int_amount(match.group(1))
        if amount is None or amount == 0:
            continue

        start, end = match.start(), match.end()
        context = text[max(0, start - 120): min(len(text), end + 120)]
        window = text[max(0, start - 80): start]

        label = "autre"
        for keyword, key_label in _BUDGET_KEYWORDS:
            if keyword in window.lower() or keyword in context.lower():
                label = key_label
                break

        out.append({
            "amount_fcfa": amount,
            "label": label,
            "confidence": 0.85 if label != "autre" else 0.5,
            "raw": raw.strip(),
            "context": " ".join(context.split()),
        })

    return out


def _extract_budget(text: str) -> tuple[list[dict], int | None, float | None]:
    """Retourne (candidats, montant retenu, confiance) pour le budget."""

    candidates = _extract_amounts(text)

    budget = [c for c in candidates if c["label"] == "budget"]

    if budget:
        best = max(budget, key=lambda c: c["confidence"])
        return candidates, best["amount_fcfa"], best["confidence"]

    if candidates:
        # Le montant le plus élevé étiqueté "prix" ou "autre" reste un indice.
        best = max(candidates, key=lambda c: c["amount_fcfa"])
        return candidates, None, None

    return candidates, None, None


_LOT_UNIQUE_RE = re.compile(
    r"\b(lot unique|en un seul lot|en lot unique|lot simple)\b", re.IGNORECASE
)
_LOTS_COUNT_RE = re.compile(
    r"\b(\d{1,2})\s+lots\b|\ben\s+(\d{1,2})\s+lots\b|\b(deux|trois|quatre|cinq)\s+lots\b",
    re.IGNORECASE,
)
_LOT_WORD_VALUES = {"deux": 2, "trois": 3, "quatre": 4, "cinq": 5}


def _extract_lots(text: str) -> tuple[int, str | None]:
    """Compte les lots et renseigne la méthode de comptage."""

    if _LOT_UNIQUE_RE.search(text):
        return 1, "lot unique"

    match = _LOTS_COUNT_RE.search(text)
    if match:
        if match.group(1) or match.group(2):
            count = int(match.group(1) or match.group(2))
            return count, "total declare"
        word = match.group(3).lower()
        if word in _LOT_WORD_VALUES:
            return _LOT_WORD_VALUES[word], "total declare"

    # "lot 1", "lot n°1", "lot 01" : identifiants de lots.
    identifiants = re.findall(r"\blots?\s*(?:n[°o]?\s*)?(\d{1,2})\b", text, re.IGNORECASE)
    if identifiants:
        return len(set(identifiants)), "identifiants"

    return 0, None


_CAUTION_RE = re.compile(r"\bcaution\b", re.IGNORECASE)


def _extract_caution(text: str, candidates: list[dict]) -> tuple[int | None, bool]:
    """Détecte la mention d'une caution et son montant le cas échéant."""

    mentioned = bool(_CAUTION_RE.search(text))

    if mentioned:
        for candidate in candidates:
            if candidate["label"] == "caution":
                return candidate["amount_fcfa"], True

    return None, mentioned


_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _extract_emails(text: str) -> list[str]:
    emails = _EMAIL_RE.findall(text)
    seen: list[str] = []
    for email in emails:
        email = email.strip().rstrip(".,;:/")
        if email and email not in seen and not email.endswith("yopmail.com"):
            seen.append(email)
    return seen


# ---------------------------------------------------------------------------
# Cache et récupération des fiches détail
# ---------------------------------------------------------------------------

def _cache_path(kind: str, number: str, cache_dir: Path) -> Path:
    return cache_dir / kind / f"{number}.json"


def _load_cache(kind: str, number: str, cache_dir: Path) -> dict | None:
    path = _cache_path(kind, number, cache_dir)
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
    return None


def _save_cache(kind: str, number: str, detail: dict, cache_dir: Path) -> None:
    path = _cache_path(kind, number, cache_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(detail, ensure_ascii=False), encoding="utf-8")


def _fetch_detail(kind: str, number: str, cache_dir: Path) -> tuple[dict | None, bool]:
    """Récupère une fiche détail, en passant par le cache quand possible.

    Retourne (detail_sanitized, from_cache). Le champ `employer` est assaini
    avant tout stockage : jamais de `password`.
    """

    cached = _load_cache(kind, number, cache_dir)
    if cached is not None:
        return cached, True

    config = KINDS[kind]
    url = BASE_URL + config["details_path"].format(number=number)

    detail = _get_json(url)
    detail["employer"] = _sanitize_employer(detail.get("employer"))

    _save_cache(kind, number, detail, cache_dir)

    return detail, False


# ---------------------------------------------------------------------------
# Construction d'une fiche normalisée (29 champs)
# ---------------------------------------------------------------------------

def _build_record(kind: str, entry: dict, detail: dict | None) -> dict:
    config = KINDS[kind]
    number = str(entry[config["number_key"]])

    description_html = (detail or {}).get("description") or ""
    description_text = _strip_html(description_html)
    description_words = len(description_text.split())

    posted = _parse_iso_date((detail or {}).get("postedDate"))
    closing_raw = (detail or {}).get("closingDate")
    closing_date, closing_anomaly = _closing_info(closing_raw, posted)

    inferred_date, inferred_confidence = (None, None)
    if closing_date is None and description_text:
        inferred_date, inferred_confidence = _infer_closing_date(description_text)

    candidates, budget_fcfa, budget_confidence = _extract_budget(description_text)
    lots_count, lots_method = _extract_lots(description_text)
    caution_fcfa, caution_mentioned = _extract_caution(description_text, candidates)

    record = {
        "kind": kind,
        "number": number,
        "id": (detail or {}).get("id") or entry.get("id"),
        "title": (detail or {}).get("title") or entry.get("title") or "",
        "category": (detail or {}).get("category"),
        "location": (detail or {}).get("location"),
        "posted_date": posted.isoformat() if posted else None,
        "closing_date": closing_date,
        "closing_date_anomaly": closing_anomaly,
        "closing_date_inferred": inferred_date,
        "closing_date_inferred_confidence": inferred_confidence,
        "is_active": bool((detail or {}).get("isActive")),
        "application_email": (detail or {}).get("applicationEmail"),
        "employer": (detail or {}).get("employer") or {},
        "description_text": description_text,
        "description_words": description_words,
        "budget_candidates": candidates,
        "budget_fcfa": budget_fcfa,
        "budget_confidence": budget_confidence,
        "caution_amount_fcfa": caution_fcfa,
        "lots_count": lots_count,
        "lots_method": lots_method,
        "caution_mentioned": caution_mentioned,
        "emails": _extract_emails(description_html or description_text),
        "source_url": SITE_URL + config["source_path"].format(number=number),
        "details_available": detail is not None,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "description_html": description_html,
        "content_sha1": hashlib.sha1(description_text.encode("utf-8")).hexdigest(),
    }

    return record


# ---------------------------------------------------------------------------
# Rapport de couverture
# ---------------------------------------------------------------------------

def _coverage(kind: str, records: list[dict], index_total: int, duplicates: int,
              invalid: int, errors: list[str], from_cache: int) -> dict:
    total = len(records)

    def pct(n: int) -> float:
        return round(100.0 * n / total, 1) if total else 0.0

    with_closing = sum(1 for r in records if r["closing_date"])
    with_closing_inferred = sum(1 for r in records if r["closing_date_inferred"])
    with_closing_suspect = sum(1 for r in records if r["closing_date_anomaly"])
    with_description = sum(1 for r in records if r["description_words"] >= 20)
    with_employer = sum(1 for r in records if r["employer"].get("companyName"))
    with_application_email = sum(1 for r in records if r["application_email"])
    with_budget = sum(1 for r in records if r["budget_fcfa"])
    with_lots = sum(1 for r in records if r["lots_count"])
    with_caution = sum(1 for r in records if r["caution_amount_fcfa"])

    years: dict[str, int] = {}
    categories: dict[str, int] = {}
    for r in records:
        if r["posted_date"]:
            years[r["posted_date"][:4]] = years.get(r["posted_date"][:4], 0) + 1
        if r["category"]:
            categories[r["category"]] = categories.get(r["category"], 0) + 1

    return {
        "total": total,
        "details": total,
        "missing_details": sum(1 for r in records if not r["details_available"]),
        "from_cache": from_cache,
        "with_closing": with_closing,
        "with_closing_inferred": with_closing_inferred,
        "with_closing_suspect": with_closing_suspect,
        "with_description": with_description,
        "with_employer": with_employer,
        "with_application_email": with_application_email,
        "with_budget": with_budget,
        "with_lots": with_lots,
        "with_caution": with_caution,
        "years": dict(sorted(years.items())),
        "categories": dict(sorted(categories.items(), key=lambda kv: -kv[1])),
        "errors": errors,
        "coverage_pct": {
            "with_closing": pct(with_closing),
            "with_closing_inferred": pct(with_closing_inferred),
            "with_closing_suspect": pct(with_closing_suspect),
            "with_description": pct(with_description),
            "with_employer": pct(with_employer),
            "with_application_email": pct(with_application_email),
            "with_budget": pct(with_budget),
            "with_lots": pct(with_lots),
            "with_caution": pct(with_caution),
        },
        "index_entries": index_total,
        "duplicates_skipped": duplicates,
        "invalid_skipped": invalid,
    }


# ---------------------------------------------------------------------------
# Exécution
# ---------------------------------------------------------------------------

def _fetch_one(kind: str, entry: dict, cache_dir: Path) -> tuple[str, dict, bool]:
    config = KINDS[kind]
    number = str(entry[config["number_key"]])

    try:
        detail, from_cache = _fetch_detail(kind, number, cache_dir)
    except Exception as exc:  # une fiche injoignable n'arrête pas le lot
        detail, from_cache = None, False
        print(f"  [erreur] {kind} #{number} : {exc}", file=sys.stderr)

    return number, _build_record(kind, entry, detail), from_cache


def _fetch_index(kind: str) -> list[dict]:
    config = KINDS[kind]
    payload = _get_json(BASE_URL + config["list_path"])
    return payload.get(config["list_key"], [])


def run(kind: str, workers: int, out_dir: Path, cache_dir: Path) -> dict:
    print(f"[{kind}] lecture de l'index…")
    entries = _fetch_index(kind)
    index_total = len(entries)

    # Dédoublonnage sur la clé stable (le numéro), et rejet des entrées sans
    # numéro.
    seen: set[str] = set()
    unique: list[dict] = []
    duplicates = 0
    invalid = 0

    config = KINDS[kind]
    for entry in entries:
        number = entry.get(config["number_key"])
        if number is None or str(number).strip() == "":
            invalid += 1
            continue
        key = str(number)
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        unique.append(entry)

    print(f"[{kind}] {index_total} entrées, {duplicates} doublons, "
          f"{invalid} sans numéro → {len(unique)} uniques")

    results: dict[str, dict] = {}
    errors: list[str] = []
    from_cache = 0

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_fetch_one, kind, entry, cache_dir): entry
            for entry in unique
        }
        done = 0
        for future in as_completed(futures):
            done += 1
            number, record, cached = future.result()
            results[number] = record
            from_cache += int(cached)
            if done % 500 == 0 or done == len(unique):
                print(f"[{kind}] {done}/{len(unique)} fiches traitées", flush=True)

    records = [results[n] for n in seen if n in results]

    coverage = _coverage(
        kind, records, index_total, duplicates, invalid, errors, from_cache
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{kind}.jsonl"
    with out_path.open("w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"[{kind}] {len(records)} fiches écrites dans {out_path}")

    return coverage


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kind", choices=["both", "jobs", "tenders"], default="both",
        help="quels index traiter (défaut : both)",
    )
    parser.add_argument(
        "--workers", type=int, default=6,
        help="nombre de requêtes concurrentes (défaut : 6)",
    )
    parser.add_argument(
        "--out", default="data/backfill",
        help="répertoire de sortie des JSONL (défaut : data/backfill)",
    )
    parser.add_argument(
        "--cache", default=str(DEFAULT_CACHE_DIR),
        help="répertoire de cache des fiches détail (défaut : .cache/malibaara)",
    )
    args = parser.parse_args()

    kinds = ["jobs", "tenders"] if args.kind == "both" else [args.kind]
    out_dir = Path(args.out)
    cache_dir = Path(args.cache)

    coverage = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "source": BASE_URL, "kinds": {}}

    for kind in kinds:
        coverage["kinds"][kind] = run(kind, args.workers, out_dir, cache_dir)

    out_dir.mkdir(parents=True, exist_ok=True)
    coverage_path = out_dir / "coverage.json"
    coverage_path.write_text(
        json.dumps(coverage, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"couverture écrite dans {coverage_path}")


if __name__ == "__main__":
    main()
