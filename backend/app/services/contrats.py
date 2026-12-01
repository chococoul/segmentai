"""Contrats de publication — module Contract 360 (Phase 1).

Source : « Liste des contrats de publications.docx » fournie par la direction.
Les montants réels sont confidentiels : la valeur est **estimée**.

Règle d'estimation (validée avec la direction le 26/11/2026) :

* clients à volume visible → `valeur = volume(3 ans) × prix unitaire`
  (64 900 FCFA l'offre, 112 100 FCFA l'AO) ;
* clients **confidentiels** (MAS, Morila, qui publient anonymement) → leur
  volume est masqué derrière des libellés génériques, on applique un **forfait**
  égal à la moyenne annualisée du portefeuille.

Deux régimes économiques (décision D1 du plan) :

* `abonnement`        — contrat récurrent, échéance connue (la liste du DG) ;
* `a_la_publication`  — transactionnel, pas de contrat, facturé à l'acte.

Le `type` ne vient pas de la source : il se déduit de l'appartenance à la
liste. Tous les clients de la liste sont `abonnement` (titre « sponsoring »).
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import text

from app.database import engine
from app.services.organisation_identity import is_confidential_employer

PRIX_OFFRE_TTC = 64900
PRIX_AO_TTC = 112100

# Seuils du taux de consommation (usage vs forfait) :
#   < 50 %  → sous-consommé (risque de non-renouvellement) ;
#   > 120 % → sur-consommé (opportunité de montée en gamme).
SEUIL_SOUS_CONSOMMATION = 50
SEUIL_SUR_CONSOMMATION = 120

# (nom, organisation canonique, début, fin, note, confidentiel, statut)
# Le rapprochement des identités a été fait le 26/11/2026. `confidentiel=True`
# signifie que le client publie anonymement : son volume n'est pas attribuable.
# `statut` est un fait de gestion (notes de la direction), pas une déduction de
# la seule date de fin :
#   actif     — contrat en cours (date de fin future) ;
#   renouvele — reconduit (« prolongé », « en cours », « 1re tranche », « 6 mois ») ;
#   resilie   — « non renouveler » ;
#   expire    — arrivé à échéance sans reconduction.
CONTRATS: list[tuple[str, str, str, str, str | None, bool, str]] = [
    ("SAER Emploi", "SAER EMPLOI", "2025-11-01", "2026-10-30", None, False, "expire"),
    ("Mali Assistance Service", "Mali Assistance Services (MAS)", "2026-02-17", "2027-02-17", None, True, "actif"),
    ("Ambassade des Etats Unis", "Embassy of the United States of America", "2026-01-26", "2027-01-27", None, False, "actif"),
    ("UMO", "UMO Mali", "2025-05-24", "2026-05-23", "prolongé : 24/05/2026 → 23/05/2027", False, "renouvele"),
    ("NRC", "Conseil Norvégien pour les Réfugiés (NRC)", "2025-06-13", "2026-06-13", "1re tranche 2026-2027 : 13/06/2026 → 11/08/2026", False, "renouvele"),
    ("Save The Children", "Save the Children", "2024-07-26", "2026-06-25", "en cours", False, "renouvele"),
    ("MORILA SA/Timbuktu", "Morila SA", "2025-10-27", "2026-10-26", None, True, "expire"),
    ("ONG Acted", "ACTED", "2025-07-21", "2026-01-20", "6 mois : 30/03/2026 → 30/09/2026", False, "renouvele"),
    ("IRC", "International Rescue Committee", "2026-01-13", "2027-01-12", None, False, "actif"),
    ("Société des mines de Komana", "Société des Mines de Komana (SMK) SA", "2026-01-15", "2027-01-14", None, False, "actif"),
    ("SEMOS", "SEMOS SA", "2025-07-01", "2026-06-30", "en cours", False, "renouvele"),
    ("IMC", "International Medical Corps (IMC)", "2025-11-11", "2026-05-10", "non renouveler", False, "resilie"),
    ("CORICA MINING", "CORICA MINING SERVICES", "2024-11-18", "2025-11-17", None, False, "expire"),
]


def _volume_3ans(organisation: str) -> tuple[int, int]:
    """Nombre d'offres et d'AO publiés par `organisation` sur 36 mois."""

    query = """
        SELECT type_interaction, count(*) AS n
        FROM client_activities
        WHERE lower(trim(organisation)) = lower(trim(:org))
          AND date_activite >= CURRENT_DATE - INTERVAL '3 years'
        GROUP BY type_interaction
    """

    jobs = 0
    tenders = 0

    with engine.connect() as conn:
        for row in conn.execute(text(query), {"org": organisation}).mappings():
            if row["type_interaction"] == "job":
                jobs = int(row["n"])
            elif row["type_interaction"] == "tender":
                tenders = int(row["n"])

    return jobs, tenders


def _volume_12_mois(organisation: str) -> tuple[int, int]:
    """Nombre d'offres et d'AO publiés par `organisation` sur 12 mois."""

    query = """
        SELECT type_interaction, count(*) AS n
        FROM client_activities
        WHERE lower(trim(organisation)) = lower(trim(:org))
          AND date_activite >= CURRENT_DATE - INTERVAL '12 months'
        GROUP BY type_interaction
    """

    jobs = 0
    tenders = 0

    with engine.connect() as conn:
        for row in conn.execute(text(query), {"org": organisation}).mappings():
            if row["type_interaction"] == "job":
                jobs = int(row["n"])
            elif row["type_interaction"] == "tender":
                tenders = int(row["n"])

    return jobs, tenders


def _duree_annees(debut: str, fin: str) -> float:
    d0 = date.fromisoformat(debut)
    d1 = date.fromisoformat(fin)
    return max((d1 - d0).days, 0) / 365.25


def estimer_contrats() -> list[dict]:
    """Calcule la valeur estimée de chaque contrat, sans écrire en base."""

    brut = []

    for nom, organisation, debut, fin, note, confidentiel, statut in CONTRATS:

        jobs, tenders = _volume_3ans(organisation)
        jobs_12m, tenders_12m = _volume_12_mois(organisation)

        # Taux de consommation : volume des 12 derniers mois rapporté au
        # volume annuel moyen (3 ans / 3). Indéfini pour un client confidentiel
        # (volume masqué) ou sans historique.
        reference_annuel = (jobs + tenders) / 3
        if confidentiel or reference_annuel <= 0:
            taux_consommation = None
        else:
            taux_consommation = int(
                round(100 * (jobs_12m + tenders_12m) / reference_annuel)
            )

        brut.append(
            {
                "nom_contrat": nom,
                "organisation": organisation,
                "date_debut": debut,
                "date_fin": fin,
                "jobs_3ans": jobs,
                "tenders_3ans": tenders,
                "jobs_12m": jobs_12m,
                "tenders_12m": tenders_12m,
                "taux_consommation": taux_consommation,
                "valeur_volume": jobs * PRIX_OFFRE_TTC + tenders * PRIX_AO_TTC,
                "confidentiel": confidentiel,
                "statut": statut,
                "note": note,
            }
        )

    # Forfait = moyenne annualisée des contrats à volume visible.
    visibles = [b for b in brut if not b["confidentiel"]]
    forfait_annuel = (
        sum(b["valeur_volume"] for b in visibles) / len(visibles) / 3
        if visibles
        else 0
    )

    for b in brut:
        if b["confidentiel"]:
            # Volume masqué : on applique le forfait (moyenne du portefeuille).
            b["valeur_estimee"] = int(round(
                forfait_annuel * _duree_annees(b["date_debut"], b["date_fin"])
            ))
            b["source_valeur"] = "estimee_forfait"
            b["jobs_3ans"] = 0
            b["tenders_3ans"] = 0
        else:
            b["valeur_estimee"] = int(b["valeur_volume"])
            b["source_valeur"] = "estimee"

    return brut


def lister_contrats() -> list[dict]:
    """Contrats en base, sérialisés pour l'API (dates en ISO, montants en int)."""

    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT nom_contrat, organisation, type, objet, confidentiel,
                       date_debut, date_fin, jobs_3ans, tenders_3ans,
                       jobs_12m, tenders_12m, taux_consommation,
                       valeur_estimee, source_valeur, statut, note
                FROM contrats
                ORDER BY valeur_estimee DESC
                """
            )
        ).mappings().all()

    today = date.today()
    result = []

    for row in rows:
        item = dict(row)
        fin_date = item["date_fin"]
        item["valeur_estimee"] = int(item["valeur_estimee"])
        item["date_debut"] = (
            item["date_debut"].isoformat() if item["date_debut"] else None
        )
        item["date_fin"] = fin_date.isoformat() if fin_date else None
        item["jours_restants"] = (fin_date - today).days if fin_date else None
        taux = item["taux_consommation"]
        item["sous_consommation"] = (
            taux is not None and taux < SEUIL_SOUS_CONSOMMATION
        )
        item["sur_consommation"] = (
            taux is not None and taux > SEUIL_SUR_CONSOMMATION
        )
        result.append(item)

    return result


def echeances_a_relancer(seuil_jours: int = 90) -> list[dict]:
    """Contrats à notifier : échéance proche ou dépassée, hors renouvelés/résiliés.

    Les contrats déjà reconduits (`renouvele`) ou terminés (`resilie`) sont
    exclus : il n'y a plus rien à faire dessus. Triés par urgence.
    """

    result = [
        c for c in lister_contrats()
        if c["statut"] not in ("renouvele", "resilie")
        and c["jours_restants"] is not None
        and c["jours_restants"] <= seuil_jours
    ]

    result.sort(key=lambda c: c["jours_restants"])

    return result


def clients_sans_contrat(activite_mois: int = 12) -> list[dict]:
    """Clients actifs sans contrat (prospects à qualifier).

    Un client est « sans contrat » s'il n'apparaît pas dans `contrats`, qu'il a
    publié au cours des `activite_mois` derniers mois et qu'il porte un nom réel
    (les libellés d'employeurs confidentiels ne sont pas qualifiables).
    """

    cutoff = date.today() - timedelta(days=activite_mois * 30)

    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT organisation, total_interactions, derniere_activite
                FROM client_interactions_realtime
                WHERE organisation IS NOT NULL
                  AND derniere_activite >= :cutoff
                ORDER BY total_interactions DESC
                """
            ),
            {"cutoff": cutoff},
        ).mappings().all()

        contractees = set(
            conn.execute(text("SELECT organisation FROM contrats")).scalars().all()
        )

    result = []

    for row in rows:
        organisation = row["organisation"]

        if organisation in contractees:
            continue
        if is_confidential_employer(organisation):
            continue

        result.append(
            {
                "organisation": organisation,
                "total_interactions": int(row["total_interactions"]),
                "derniere_activite": (
                    row["derniere_activite"].isoformat()
                    if row["derniere_activite"]
                    else None
                ),
            }
        )

    return result


def importer_contrats() -> dict[str, int]:
    """Crée la table `contrats` (si besoin) et y insère les 13 contrats."""

    with engine.begin() as conn:

        conn.execute(text(
            """
            CREATE TABLE IF NOT EXISTS contrats (
                id             serial PRIMARY KEY,
                nom_contrat    text NOT NULL UNIQUE,
                organisation   text NOT NULL,
                type           text NOT NULL DEFAULT 'abonnement',
                objet          text DEFAULT 'sponsoring',
                confidentiel   boolean NOT NULL DEFAULT false,
                date_debut     date,
                date_fin       date,
                jobs_3ans      integer NOT NULL DEFAULT 0,
                tenders_3ans   integer NOT NULL DEFAULT 0,
                jobs_12m       integer NOT NULL DEFAULT 0,
                tenders_12m    integer NOT NULL DEFAULT 0,
                taux_consommation integer,
                valeur_estimee numeric NOT NULL DEFAULT 0,
                source_valeur  text NOT NULL DEFAULT 'estimee',
                statut         text NOT NULL DEFAULT 'actif',
                note           text,
                importe_le     timestamp NOT NULL DEFAULT now()
            )
            """
        ))

        conn.execute(text(
            "ALTER TABLE contrats ADD COLUMN IF NOT EXISTS confidentiel boolean NOT NULL DEFAULT false"
        ))
        conn.execute(text(
            "ALTER TABLE contrats ADD COLUMN IF NOT EXISTS jobs_12m integer NOT NULL DEFAULT 0"
        ))
        conn.execute(text(
            "ALTER TABLE contrats ADD COLUMN IF NOT EXISTS tenders_12m integer NOT NULL DEFAULT 0"
        ))
        conn.execute(text(
            "ALTER TABLE contrats ADD COLUMN IF NOT EXISTS taux_consommation integer"
        ))

    lignes = estimer_contrats()

    with engine.begin() as conn:
        for ligne in lignes:
            conn.execute(
                text(
                    """
                    INSERT INTO contrats
                        (nom_contrat, organisation, type, objet, confidentiel,
                         date_debut, date_fin, jobs_3ans, tenders_3ans,
                         jobs_12m, tenders_12m, taux_consommation,
                         valeur_estimee, source_valeur, statut, note)
                    VALUES
                        (:nom, :org, 'abonnement', 'sponsoring', :conf,
                         :debut, :fin, :jobs, :tenders, :jobs12, :tenders12,
                         :taux, :valeur, :source, :statut, :note)
                    ON CONFLICT (nom_contrat) DO UPDATE SET
                        organisation = EXCLUDED.organisation,
                        confidentiel = EXCLUDED.confidentiel,
                        date_debut = EXCLUDED.date_debut,
                        date_fin = EXCLUDED.date_fin,
                        jobs_3ans = EXCLUDED.jobs_3ans,
                        tenders_3ans = EXCLUDED.tenders_3ans,
                        jobs_12m = EXCLUDED.jobs_12m,
                        tenders_12m = EXCLUDED.tenders_12m,
                        taux_consommation = EXCLUDED.taux_consommation,
                        valeur_estimee = EXCLUDED.valeur_estimee,
                        source_valeur = EXCLUDED.source_valeur,
                        statut = EXCLUDED.statut,
                        note = EXCLUDED.note
                    """
                ),
                {
                    "nom": ligne["nom_contrat"],
                    "org": ligne["organisation"],
                    "conf": ligne["confidentiel"],
                    "debut": ligne["date_debut"],
                    "fin": ligne["date_fin"],
                    "jobs": ligne["jobs_3ans"],
                    "tenders": ligne["tenders_3ans"],
                    "jobs12": ligne["jobs_12m"],
                    "tenders12": ligne["tenders_12m"],
                    "taux": ligne["taux_consommation"],
                    "valeur": ligne["valeur_estimee"],
                    "source": ligne["source_valeur"],
                    "statut": ligne["statut"],
                    "note": ligne["note"],
                },
            )

    return {"contrats": len(lignes)}


if __name__ == "__main__":

    rapport = importer_contrats()
    print(f"{rapport['contrats']} contrat(s) importé(s).")
