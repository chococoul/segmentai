"""Fil unifié des publications : offres d'emploi **et** appels d'offres.

Les deux vivent dans des tables différentes (`publications` et `tenders`) avec
des colonnes qui ne portent pas les mêmes noms. L'écran, lui, doit répondre à
une seule question : « qu'est-ce qui a été publié, et est-ce encore ouvert ? »

D'où cette normalisation en un seul format, avec deux champs qui n'existaient
pas côté API :

* `statut` — `ouvert` / `cloture` pour un appel d'offres, calculé à partir de
  `deadline`. Afficher 41 appels d'offres dont la plupart sont clos comme s'ils
  étaient actionnables serait le même défaut que le « 606 clients à risque ».
* `date_iso` — `publication_date` est un texte français (« 3 Novembre 2026 »),
  donc trier dessus classe « 3 » après « 12 ». On parse pour trier juste et on
  garde le texte d'origine pour l'affichage.
"""

from __future__ import annotations

import unicodedata
from datetime import date

from sqlalchemy import text

from app.database import engine
from app.services.organisation_alias import confirmed_aliases
from app.services.organisation_identity import (
    canonical_name,
    normalize_key,
)

MOIS = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11,
    "decembre": 12,
}


def _sans_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def parse_date_fr(value: str | None) -> date | None:
    """« 12 Novembre 2026 » → `date(2026, 11, 12)`.

    Renvoie `None` plutôt que de deviner : une date fausse produit un tri faux.
    """
    if not value:
        return None

    parts = _sans_accents(str(value)).lower().replace(",", " ").split()
    if len(parts) < 3:
        return None

    try:
        day = int(parts[0])
        month = MOIS.get(parts[1][:9])
        year = int(parts[-1])
    except (TypeError, ValueError):
        return None

    if month is None:
        return None

    try:
        return date(year, month, day)
    except ValueError:
        return None


def statut_appel(echeance: date | None, today: date | None = None) -> str | None:
    if echeance is None:
        return "inconnu"
    return "ouvert" if echeance >= (today or date.today()) else "cloture"


def unified_publications(limit: int | None = 300) -> list[dict]:
    """Offres d'emploi + appels d'offres, du plus récent au plus ancien.

    `limit=None` renvoie tout : les agrégats (organisations, secteurs, villes)
    ne doivent pas être calculés sur une page tronquée.
    """
    today = date.today()
    rows: list[dict] = []

    with engine.connect() as conn:
        for row in conn.execute(
            text(
                """
                SELECT id, nom_entreprise, date_publication, type_publication,
                       secteur, ville, titre, montant_fcfa
                FROM publications
                WHERE is_active
                """
            )
        ).mappings():
            published = parse_date_fr(row["date_publication"])
            rows.append(
                {
                    "id": f"offre-{row['id']}",
                    "nom_entreprise": canonical_name(row["nom_entreprise"]),
                    "date_publication": row["date_publication"],
                    "date_iso": published.isoformat() if published else None,
                    "type_publication": row["type_publication"] or "offre_emploi",
                    "secteur": row["secteur"],
                    "ville": row["ville"],
                    "titre": row["titre"],
                    "montant_fcfa": row["montant_fcfa"],
                    "echeance": None,
                    "echeance_iso": None,
                    "statut": None,
                    "source_url": None,
                }
            )

        for row in conn.execute(
            text(
                """
                SELECT id, url, organization, category, city,
                       publication_date, deadline, title
                FROM tenders
                WHERE is_active
                """
            )
        ).mappings():
            published = parse_date_fr(row["publication_date"])
            echeance = parse_date_fr(row["deadline"])
            rows.append(
                {
                    "id": f"appel-{row['id']}",
                    "nom_entreprise": canonical_name(row["organization"]),
                    "date_publication": row["publication_date"],
                    "date_iso": published.isoformat() if published else None,
                    "type_publication": "appel_offre",
                    "secteur": row["category"],
                    "ville": row["city"],
                    "titre": row["title"],
                    "montant_fcfa": None,
                    "echeance": row["deadline"],
                    "echeance_iso": echeance.isoformat() if echeance else None,
                    "statut": statut_appel(echeance, today),
                    "source_url": row["url"],
                }
            )

    # Tri décroissant sur la date parsée ; les dates illisibles passent en fin.
    rows.sort(
        key=lambda row: (
            row["date_iso"] is not None,
            row["date_iso"] or "",
            row["type_publication"],
        ),
        reverse=True,
    )

    return rows if limit is None else rows[:limit]


def _label(value: str | None) -> str | None:
    """Valeur de regroupement : espaces normalisés, vide → `None`.

    Une valeur vide n'est pas une catégorie. La compter sous « None » créerait
    un secteur ou une ville qui n'existe pas.
    """
    if value is None:
        return None

    label = " ".join(str(value).split())
    return label or None


def organisation_rows() -> list[dict]:
    """Une ligne par organisation, offres et appels comptés séparément.

    C'est la liste des clients : une organisation qui ne publie que des appels
    d'offres en fait partie. La colonne `publications` reste le total, parce
    que c'est elle que `with_segment()` consomme pour le segment commercial.
    """
    organisations: dict[str, dict] = {}
    aliases = confirmed_aliases(engine)

    for row in unified_publications(limit=None):
        name = canonical_name(row["nom_entreprise"], aliases)
        key = normalize_key(name)
        if key is None:
            continue

        # Regroupement par identité, pas par orthographe : deux graphies de la
        # même société (casse, espaces, alias confirmé) donnent une seule ligne.
        entry = organisations.setdefault(
            key,
            {
                "nom_entreprise": name,
                "offres_emploi": 0,
                "appels_offre": 0,
                "appels_ouverts": 0,
            },
        )

        if row["type_publication"] == "appel_offre":
            entry["appels_offre"] += 1
            if row["statut"] == "ouvert":
                entry["appels_ouverts"] += 1
        else:
            entry["offres_emploi"] += 1

    rows = list(organisations.values())

    for entry in rows:
        entry["publications"] = entry["offres_emploi"] + entry["appels_offre"]

    rows.sort(key=lambda entry: (-entry["publications"], entry["nom_entreprise"].lower()))
    return rows


def _group_rows(field: str) -> list[dict]:
    """Comptage par `secteur` ou `ville`, avec le détail par type."""
    groups: dict[str, dict] = {}

    for row in unified_publications(limit=None):
        label = _label(row[field])
        if label is None:
            continue

        entry = groups.setdefault(
            label,
            {field: label, "total": 0, "offres_emploi": 0, "appels_offre": 0},
        )

        entry["total"] += 1
        if row["type_publication"] == "appel_offre":
            entry["appels_offre"] += 1
        else:
            entry["offres_emploi"] += 1

    return sorted(groups.values(), key=lambda entry: (-entry["total"], entry[field].lower()))


def secteur_rows() -> list[dict]:
    return _group_rows("secteur")


def ville_rows() -> list[dict]:
    return _group_rows("ville")


def type_counts() -> dict[str, int]:
    """Nombre de publications par type, sur le fil complet.

    `publications` ne contient que des offres d'emploi et `tenders` que des
    appels : lire une seule table sous-compte toujours l'autre.
    """
    counts = {"offres_emploi": 0, "appels_offre": 0}

    for row in unified_publications(limit=None):
        key = "appels_offre" if row["type_publication"] == "appel_offre" else "offres_emploi"
        counts[key] += 1

    return counts
