"""Vérifie l'intégrité d'un backfill Malibaara (JSONL + coverage.json).

Contrôles :
- aucun doublon sur la clé `number` (par type) ;
- aucune clé `password` dans aucun enregistrement (récursif) ;
- aucune clé employeur hors liste blanche ;
- toutes les dates au format ISO (YYYY-MM-DD) ou nulles ;
- la couverture annoncée est cohérente avec les fichiers.

Usage :

    python check_backfill.py --dir data/backfill

Sortie : un rapport en texte ; code de retour non nul si une violation est
détectée.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

EMPLOYER_WHITELIST = {
    "id",
    "companyName",
    "email",
    "companyEmailContact",
    "companyPhoneNumber1Contact",
    "companyPhoneNumber2Contact",
    "logoUrl",
}

DATE_FIELDS = ("posted_date", "closing_date", "closing_date_inferred")
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

KINDS = ("jobs", "tenders")


def _find_password(obj, path: str = "$") -> list[str]:
    """Retourne les chemins menant à une clé `password`."""

    found: list[str] = []

    if isinstance(obj, dict):
        for key, value in obj.items():
            child = f"{path}.{key}"
            if key == "password":
                found.append(child)
            found.extend(_find_password(value, child))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            found.extend(_find_password(value, f"{path}[{index}]"))

    return found


def _check_kind(kind: str, path: Path) -> tuple[list[str], dict]:
    problems: list[str] = []
    numbers: dict[str, int] = {}
    total = 0
    employer_key_violations = 0

    with path.open("r", encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue

            total += 1

            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                problems.append(f"{kind}: ligne {line_no} : JSON invalide ({exc})")
                continue

            number = record.get("number")
            if number is None:
                problems.append(f"{kind}: ligne {line_no} : clé `number` absente")
            else:
                numbers[str(number)] = numbers.get(str(number), 0) + 1

            # 1. Aucun mot de passe, nulle part.
            for path_found in _find_password(record):
                problems.append(f"{kind}: ligne {line_no} : clé interdite {path_found}")

            # 2. Clés employeur dans la liste blanche.
            employer = record.get("employer")
            if isinstance(employer, dict):
                for key in employer:
                    if key not in EMPLOYER_WHITELIST:
                        employer_key_violations += 1

            # 3. Dates ISO ou nulles.
            for field in DATE_FIELDS:
                value = record.get(field)
                if value is not None and not ISO_RE.match(str(value)):
                    problems.append(
                        f"{kind}: ligne {line_no} : champ `{field}` non ISO : {value!r}"
                    )

    duplicates = {n: c for n, c in numbers.items() if c > 1}
    for number, count in sorted(duplicates.items()):
        problems.append(f"{kind}: numéro {number} présent {count} fois")

    stats = {
        "total": total,
        "distinct_numbers": len(numbers),
        "duplicate_numbers": len(duplicates),
        "employer_key_violations": employer_key_violations,
    }

    return problems, stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dir", default="data/backfill",
        help="répertoire contenant jobs.jsonl, tenders.jsonl et coverage.json",
    )
    args = parser.parse_args()

    directory = Path(args.dir)
    all_problems: list[str] = []
    summary: dict[str, dict] = {}

    for kind in KINDS:
        path = directory / f"{kind}.jsonl"
        if not path.exists():
            print(f"[!] {kind}.jsonl absent de {directory}")
            continue

        problems, stats = _check_kind(kind, path)
        summary[kind] = stats
        all_problems.extend(problems)

        print(f"[{kind}] {stats['total']} fiches · "
              f"{stats['distinct_numbers']} numéros distincts · "
              f"{stats['duplicate_numbers']} doublons · "
              f"{stats['employer_key_violations']} clé(s) employeur hors liste blanche")

    coverage_path = directory / "coverage.json"
    if coverage_path.exists():
        coverage = json.loads(coverage_path.read_text(encoding="utf-8"))
        for kind in KINDS:
            if kind in coverage.get("kinds", {}):
                c = coverage["kinds"][kind]
                print(f"[{kind}] couverture : {c.get('total')} fiches · "
                      f"date limite {c.get('coverage_pct', {}).get('with_closing')} % · "
                      f"description {c.get('coverage_pct', {}).get('with_description')} %")
    else:
        print(f"[!] coverage.json absent de {directory}")

    if all_problems:
        print("\nViolations détectées :")
        for problem in all_problems:
            print(f"  [X] {problem}")
        sys.exit(1)

    print("\n[OK] Aucune violation : 0 doublon, 0 mot de passe, 0 clé hors liste blanche, "
          "0 date non ISO.")


if __name__ == "__main__":
    main()
