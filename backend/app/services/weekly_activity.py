"""Activité de la semaine pour le rapport exécutif.

Le rapport précédent ouvrait sur des cumuls — 10 261 offres d'emploi depuis
2010, 12 208 interactions — que personne ne peut relier à la semaine écoulée.
Ici on calcule une fenêtre glissante et on laisse à zéro ce qui n'a pas eu
lieu : une semaine sans relance doit se voir, pas être noyée dans un total
historique.

Deux familles de chiffres, volontairement séparées :

* ce qui a été **publié** dans la fenêtre, d'après la date de la source ;
* ce qui a été **fait** dans la fenêtre : relances, campagnes, vérifications
  de veille. Ces actions viennent des tables de suivi, pas du scraping.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import text

from app.database import engine
from app.services.organisation_identity import canonical_name, normalize_key
from app.services.publications import unified_publications

MOIS_FR = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)


def _date_fr(value: date) -> str:
    return f"{value.day} {MOIS_FR[value.month - 1]} {value.year}"


def _libelle_periode(debut: date, fin: date) -> str:
    """« du 7 au 13 novembre 2026 » plutôt que deux dates complètes."""
    if debut.year == fin.year and debut.month == fin.month:
        return f"du {debut.day} au {fin.day} {MOIS_FR[fin.month - 1]} {fin.year}"

    if debut.year == fin.year:
        return (
            f"du {debut.day} {MOIS_FR[debut.month - 1]} "
            f"au {fin.day} {MOIS_FR[fin.month - 1]} {fin.year}"
        )

    return f"du {_date_fr(debut)} au {_date_fr(fin)}"


def _scalar(query: str, params: dict) -> int:
    with engine.connect() as conn:
        value = conn.execute(text(query), params).scalar()
    return int(value or 0)


def weekly_activity(days: int = 7, today: date | None = None) -> dict:
    """Ce qui s'est passé entre `fin - days + 1` et `fin` inclus."""

    fin = today or date.today()
    debut = fin - timedelta(days=days - 1)
    bornes = {"debut": debut, "fin": fin}

    flux = unified_publications(limit=None)

    publiees = [
        row
        for row in flux
        if row["date_iso"] and debut.isoformat() <= row["date_iso"] <= fin.isoformat()
    ]
    offres = [row for row in publiees if row["type_publication"] != "appel_offre"]
    appels = [row for row in publiees if row["type_publication"] == "appel_offre"]

    organisations = {
        normalize_key(canonical_name(row["nom_entreprise"]))
        for row in publiees
        if row["nom_entreprise"]
    }

    # Échéances qui tombent dans la fenêtre : c'est la seule partie du flux
    # encore actionnable, même quand la publication est plus ancienne.
    echeances = [
        row
        for row in flux
        if row["echeance_iso"]
        and debut.isoformat() <= row["echeance_iso"] <= fin.isoformat()
    ]

    montant = sum(int(row["montant_fcfa"] or 0) for row in publiees)

    nouvelles = _scalar(
        """
        SELECT COUNT(*)
        FROM client_interactions
        WHERE premiere_activite BETWEEN :debut AND :fin
        """,
        bornes,
    )
    relances = _scalar(
        """
        SELECT COUNT(*)
        FROM client_reactivation_history
        WHERE action_date::date BETWEEN :debut AND :fin
        """,
        bornes,
    )
    campagnes = _scalar(
        """
        SELECT COUNT(*)
        FROM client_campaigns
        WHERE send_date::date BETWEEN :debut AND :fin
        """,
        bornes,
    )
    verifications = _scalar(
        """
        SELECT COUNT(*)
        FROM organisation_verification
        WHERE created_at::date BETWEEN :debut AND :fin
        """,
        bornes,
    )
    fermetures = _scalar(
        """
        SELECT COUNT(*)
        FROM organisation_verification
        WHERE created_at::date BETWEEN :debut AND :fin
          AND review = 'confirme'
          AND result = 'ferme'
        """,
        bornes,
    )

    with engine.connect() as conn:
        # `last_seen_at` et non `created_at` : l'upsert ne réécrit pas
        # `created_at`, MAX(created_at) stagnerait à la date du dernier
        # appel d'offres *nouveau* au lieu de dater la dernière collecte.
        collecte = conn.execute(
            text("SELECT MAX(last_seen_at) FROM tenders")
        ).scalar()

    return {
        "periode": {
            "debut": debut.isoformat(),
            "fin": fin.isoformat(),
            "jours": days,
            "libelle": _libelle_periode(debut, fin),
        },
        "publications": {
            "total": len(publiees),
            "offres_emploi": len(offres),
            "appels_offre": len(appels),
            "montant_fcfa": montant,
        },
        "organisations": len(organisations),
        "nouvelles_organisations": nouvelles,
        "appels_a_echeance": len(echeances),
        "relances": relances,
        "campagnes": campagnes,
        "verifications": verifications,
        "fermetures_confirmees": fermetures,
        "fil_courant": len(flux),
        "derniere_collecte": collecte.date().isoformat() if collecte else None,
    }
