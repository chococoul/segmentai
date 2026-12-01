"""Aligne l'orthographe d'une même organisation dans toutes les tables.

    python normalize_organisations.py            # simulation
    python normalize_organisations.py --apply    # écrit en base

Pourquoi un script et pas une vue : les vues du portefeuille
(`client_activities`, `client_reactivation_realtime`) appartiennent au rôle
`postgres`, le rôle applicatif ne peut pas les remplacer. Corriger les noms à
la source fait converger d'un coup les vues, les archives et le CRM, sans
toucher au schéma.

Deux règles, jamais de rapprochement flou :

* casse et espaces identiques → même société (« ADRA MALI » / « ADRA Mali ») ;
* alias confirmés dans `app/services/organisation_identity.py` → même société
  (« SOMISY » / « Societe des Mines de Syama (SOMISY-SA) »).

Le script n'invente aucun rapprochement. Il choisit seulement, entre plusieurs
graphies déjà reconnues comme identiques, celle qui sera affichée : le nom
confirmé s'il existe, sinon la graphie la plus fréquente.
"""

from __future__ import annotations

import sys

from sqlalchemy import text

from app.database import engine
from app.services.organisation_identity import (
    CONFIRMED_ALIASES,
    normalize_key,
)

# Couples (table, colonne) de base — pas les vues : elles se recalculent.
TARGETS = (
    ("publications", "nom_entreprise"),
    ("publications_archive", "nom_entreprise"),
    ("tenders", "organization"),
    ("tenders_archive", "organisation"),
    ("client_notes", "organisation"),
    ("client_campaigns", "organisation"),
    ("client_loss_history", "organisation"),
    ("client_reactivation_history", "organisation"),
    ("organisation_verification", "organisation"),
)


def _preference(spelling: str) -> tuple[int, int, str]:
    """Départage à fréquence égale : pas d'espace parasite, puis graphie mixte."""
    return (
        1 if spelling == spelling.strip() else 0,
        0 if spelling.isupper() else 1,
        spelling,
    )


def collect() -> dict[str, dict[str, int]]:
    """`clé normalisée` → {graphie brute: nombre de lignes}, toutes tables confondues."""
    groups: dict[str, dict[str, int]] = {}

    with engine.connect() as conn:
        for table, column in TARGETS:
            rows = conn.execute(
                text(f'SELECT "{column}" AS value, COUNT(*) AS n FROM "{table}" GROUP BY 1')
            ).all()

            for value, count in rows:
                key = normalize_key(value)
                if key is None:
                    continue

                spellings = groups.setdefault(key, {})
                spellings[str(value)] = spellings.get(str(value), 0) + int(count)

    return groups


def build_plan(groups: dict[str, dict[str, int]]) -> dict[str, dict]:
    """`clé` → {cible, variantes à réécrire, poids}."""
    plan: dict[str, dict] = {}

    for key, spellings in groups.items():
        if key in CONFIRMED_ALIASES:
            target = CONFIRMED_ALIASES[key]
        else:
            best = max(spellings, key=lambda s: (spellings[s], _preference(s)))
            # Une graphie peut porter des espaces parasites : on écrit propre.
            target = " ".join(best.split())

        # Les alias confirmés comptent même quand la clé n'a qu'une graphie :
        # « SOMISY » seul doit tout de même devenir le nom légal.
        variants = {s: n for s, n in spellings.items() if s != target}

        if variants:
            plan[key] = {
                "target": target,
                "variants": variants,
                "total": sum(spellings.values()),
            }

    return plan


def apply_plan(plan: dict[str, dict]) -> dict[str, int]:
    """Réécrit chaque variante vers sa cible. Retourne les lignes touchées."""
    touched: dict[str, int] = {}

    with engine.begin() as conn:
        for key, entry in plan.items():
            target = entry["target"]

            for variant in entry["variants"]:
                for table, column in TARGETS:
                    result = conn.execute(
                        text(
                            f'UPDATE "{table}" SET "{column}" = :target '
                            f'WHERE "{column}" = :variant'
                        ),
                        {"target": target, "variant": variant},
                    )
                    if result.rowcount:
                        touched[f"{table}.{column}"] = (
                            touched.get(f"{table}.{column}", 0) + result.rowcount
                        )

    return touched


def portfolio_names(key: str) -> list[str]:
    with engine.connect() as conn:
        return conn.execute(
            text(
                """
                SELECT organisation FROM client_reactivation_realtime
                WHERE lower(trim(organisation)) = :key
                ORDER BY organisation
                """
            ),
            {"key": key},
        ).scalars().all()


def main() -> int:
    apply = "--apply" in sys.argv[1:]

    plan = build_plan(collect())

    if not plan:
        print("Aucune variante d'orthographe à aligner.")
        return 0

    print(f"{len(plan)} organisation(s) écrite(s) de plusieurs façons :")
    for key, entry in sorted(plan.items()):
        print()
        print(f"  → {entry['target']}   ({entry['total']} lignes)")
        for variant, count in sorted(entry["variants"].items(), key=lambda kv: -kv[1]):
            print(f"      {variant!r} : {count} ligne(s)")

    if not apply:
        print()
        print("Simulation : rien n'a été écrit. Relancer avec --apply.")
        return 0

    before = {key: portfolio_names(key) for key in plan}
    touched = apply_plan(plan)

    print()
    print("Lignes réécrites :")
    for table, count in sorted(touched.items()):
        print(f"  {table}: {count}")

    print()
    print("Vérification portefeuille :")
    for key, entry in plan.items():
        print(f"  {entry['target']}")
        print(f"      avant : {before[key]}")
        print(f"      après : {portfolio_names(key)}")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
