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

from datetime import date, datetime, timedelta

from sqlalchemy import text

from app.database import engine
from app.services.organisation_identity import is_confidential_employer
from app.services.contract_renewal import (
    format_duration,
    renewal_base_date,
    suggest_renewal_date,
)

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
                SELECT id, nom_contrat, organisation, type, objet, confidentiel,
                       date_debut, date_fin, jobs_3ans, tenders_3ans,
                       jobs_12m, tenders_12m, taux_consommation,
                       valeur_estimee, source_valeur, statut, note, archive
                FROM contrats
                ORDER BY valeur_estimee DESC
                """
            )
        ).mappings().all()

    today = date.today()
    result = []

    for row in rows:
        item = dict(row)
        item["id"] = int(item["id"])
        item["archive"] = bool(item["archive"])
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


# ---------------------------------------------------------------------------
# Écritures (créer / modifier / archiver)
# ---------------------------------------------------------------------------

def _forfait_annuel() -> int:
    """Moyenne annualisée des contrats non confidentiels.

    Sert à estimer la valeur d'un contrat confidentiel, dont le volume est
    masqué derrière des libellés anonymes.
    """

    with engine.connect() as conn:
        valeur = conn.execute(
            text(
                """
                SELECT avg(valeur_estimee / (1.0 * (date_fin - date_debut) / 365.25))
                FROM contrats
                WHERE NOT confidentiel
                  AND date_debut IS NOT NULL
                  AND date_fin IS NOT NULL
                  AND archive = false
                """
            )
        ).scalar()

    return int(valeur) if valeur else 0


def _volume_et_valeur(
    organisation: str, confidentiel: bool, debut: str | None, fin: str | None
) -> dict:
    """Re-calcule volume, taux de consommation et valeur estimée d'un contrat."""

    jobs, tenders = _volume_3ans(organisation)
    jobs_12m, tenders_12m = _volume_12_mois(organisation)

    if confidentiel:
        jobs = tenders = jobs_12m = tenders_12m = 0
        valeur = (
            int(_forfait_annuel() * _duree_annees(debut, fin))
            if debut and fin
            else 0
        )
        return {
            "jobs_3ans": 0,
            "tenders_3ans": 0,
            "jobs_12m": 0,
            "tenders_12m": 0,
            "taux_consommation": None,
            "valeur_estimee": valeur,
            "source_valeur": "estimee_forfait",
        }

    reference = (jobs + tenders) / 3
    taux = (
        int(round(100 * (jobs_12m + tenders_12m) / reference))
        if reference > 0
        else None
    )

    return {
        "jobs_3ans": jobs,
        "tenders_3ans": tenders,
        "jobs_12m": jobs_12m,
        "tenders_12m": tenders_12m,
        "taux_consommation": taux,
        "valeur_estimee": jobs * PRIX_OFFRE_TTC + tenders * PRIX_AO_TTC,
        "source_valeur": "estimee",
    }


def _contrat_par_id(contrat_id: int) -> dict | None:
    """Contrat sérialisé (même forme que `lister_contrats`), ou None."""

    for contrat in lister_contrats():
        if contrat["id"] == contrat_id:
            return contrat
    return None


def creer_contrat(data: dict) -> dict:
    """Crée un contrat et retourne sa version sérialisée."""

    nom = (data.get("nom_contrat") or "").strip()
    organisation = (data.get("organisation") or "").strip()

    if not nom or not organisation:
        raise ValueError("nom_contrat et organisation sont obligatoires.")

    confidentiel = bool(data.get("confidentiel", False))
    debut = data.get("date_debut") or None
    fin = data.get("date_fin") or None
    est = _volume_et_valeur(organisation, confidentiel, debut, fin)

    with engine.begin() as conn:
        nouveau_id = conn.execute(
            text(
                """
                INSERT INTO contrats
                    (nom_contrat, organisation, type, objet, confidentiel,
                     date_debut, date_fin, jobs_3ans, tenders_3ans,
                     jobs_12m, tenders_12m, taux_consommation,
                     valeur_estimee, source_valeur, statut, note)
                VALUES
                    (:nom, :org, :type, :objet, :conf, :debut, :fin,
                     :jobs, :tenders, :jobs12, :tenders12, :taux,
                     :valeur, :source, :statut, :note)
                RETURNING id
                """
            ),
            {
                "nom": nom,
                "org": organisation,
                "type": data.get("type", "abonnement"),
                "objet": data.get("objet", "sponsoring"),
                "conf": confidentiel,
                "debut": debut,
                "fin": fin,
                "jobs": est["jobs_3ans"],
                "tenders": est["tenders_3ans"],
                "jobs12": est["jobs_12m"],
                "tenders12": est["tenders_12m"],
                "taux": est["taux_consommation"],
                "valeur": est["valeur_estimee"],
                "source": est["source_valeur"],
                "statut": data.get("statut", "actif"),
                "note": data.get("note"),
            },
        ).scalar_one()

    return _contrat_par_id(int(nouveau_id))


def modifier_contrat(contrat_id: int, data: dict) -> dict:
    """Met à jour partiellement un contrat, puis re-calcule volume/valeur.

    Seuls les champs présents dans `data` sont modifiés. Un PATCH ne doit pas
    réinitialiser les autres colonnes (statut, note, dates, nom…) : les valeurs
    absentes sont reprises de l'existant. Le `nom_contrat` est désormais
    éditable, comme dans le formulaire frontend.
    """

    actuel = _contrat_par_id(contrat_id)

    if actuel is None:
        raise LookupError(f"Contrat {contrat_id} introuvable.")

    def _valeur(cle, defaut=None):
        """Valeur fournie si la clé est présente, sinon valeur actuelle."""
        if cle in data:
            return data[cle]
        return actuel.get(cle, defaut)

    nom = (_valeur("nom_contrat") or "").strip()
    organisation = (_valeur("organisation") or "").strip()

    if not nom or not organisation:
        raise ValueError("nom_contrat et organisation sont obligatoires.")

    confidentiel = bool(_valeur("confidentiel", False))
    debut = _valeur("date_debut") or None
    fin = _valeur("date_fin") or None
    est = _volume_et_valeur(organisation, confidentiel, debut, fin)

    with engine.begin() as conn:
        mis_a_jour = conn.execute(
            text(
                """
                UPDATE contrats
                SET nom_contrat = :nom,
                    organisation = :org,
                    type = :type,
                    objet = :objet,
                    confidentiel = :conf,
                    date_debut = :debut,
                    date_fin = :fin,
                    jobs_3ans = :jobs,
                    tenders_3ans = :tenders,
                    jobs_12m = :jobs12,
                    tenders_12m = :tenders12,
                    taux_consommation = :taux,
                    valeur_estimee = :valeur,
                    source_valeur = :source,
                    statut = :statut,
                    note = :note
                WHERE id = :id
                """
            ),
            {
                "id": contrat_id,
                "nom": nom,
                "org": organisation,
                "type": _valeur("type", "abonnement"),
                "objet": _valeur("objet", "sponsoring"),
                "conf": confidentiel,
                "debut": debut,
                "fin": fin,
                "jobs": est["jobs_3ans"],
                "tenders": est["tenders_3ans"],
                "jobs12": est["jobs_12m"],
                "tenders12": est["tenders_12m"],
                "taux": est["taux_consommation"],
                "valeur": est["valeur_estimee"],
                "source": est["source_valeur"],
                "statut": _valeur("statut", "actif"),
                "note": _valeur("note"),
            },
        ).rowcount

    if not mis_a_jour:
        raise LookupError(f"Contrat {contrat_id} introuvable.")

    return _contrat_par_id(contrat_id)


def archiver_contrat(contrat_id: int, archive: bool) -> dict:
    """Archive (ou restaure) un contrat. Les données restent consultables."""

    with engine.begin() as conn:
        mis_a_jour = conn.execute(
            text("UPDATE contrats SET archive = :archive WHERE id = :id"),
            {"id": contrat_id, "archive": archive},
        ).rowcount

    if not mis_a_jour:
        raise LookupError(f"Contrat {contrat_id} introuvable.")

    return _contrat_par_id(contrat_id)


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


def renew_contract(
    contrat_id: int,
    *,
    months: int = 12,
    renewed_by: str | None = None,
    preuve: str | None = None,
    note: str | None = None,
) -> dict:
    """Renouvellement humain : +12 mois (1 an) ou +6 mois, même logique D3K.

    `renewalBaseDate` : échéance actuelle si valide, sinon date du renouvellement.
    `new_expiration = addMonths(base, months)`.
    `months` : 6 (6 mois) ou 12 (1 an), plus 24/36 si besoin. Rien n'est
    facturé ; `POST` est une action humaine explicite. Journal `contrat_renewal`.
    """

    if not isinstance(months, int) or months <= 0:
        raise ValueError("La durée du renouvellement est invalide.")
    if months not in (6, 12, 24, 36):
        raise ValueError("months doit être 6, 12, 24 ou 36")

    contracts = lister_contrats()
    contrat = next((c for c in contracts if int(c["id"]) == int(contrat_id)), None)
    if contrat is None:
        raise LookupError(f"Contrat {contrat_id} introuvable")

    date_fin = contrat.get("date_fin")
    if not date_fin:
        raise ValueError(
            "La date d'expiration est invalide. Corrigez-la avant de renouveler."
        )

    # `date_fin` est ISO ; `suggest_renewal_date` revalide et refuse inchangé.
    previous_expiration = str(date_fin)[:10]
    try:
        previous_date = date.fromisoformat(previous_expiration)
    except ValueError as exc:
        raise ValueError(
            "La date d'expiration est invalide. Corrigez-la avant de renouveler."
        ) from exc

    base = renewal_base_date(previous_date)
    new_expiration = suggest_renewal_date(previous_date, months=months)
    if new_expiration == previous_expiration:
        raise ValueError("La nouvelle échéance n'a pas pu être calculée.")

    renewed_at = datetime.now()
    duree = format_duration(months)
    note_renouvellement = (
        f"Renouvellement +{duree} ; échéance {previous_expiration} → "
        f"{new_expiration}"
    )
    if note:
        note_renouvellement += f" ; {note}"
    note_complete = (
        (contrat.get("note") or "") + " | " + note_renouvellement
    ).strip(" |")

    _init_renewal_table()

    updated = modifier_contrat(
        int(contrat_id),
        {
            "date_fin": new_expiration,
            "statut": "renouvele",
            "note": note_complete,
        },
    )

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO contrat_renewal (
                    contrat_id, organisation, nom_contrat, months,
                    previous_expiration, new_expiration, base_de_calcul,
                    renewed_at, renewed_by, preuve, note
                ) VALUES (
                    :contrat_id, :organisation, :nom_contrat, :months,
                    :previous_expiration, :new_expiration, :base_de_calcul,
                    :renewed_at, :renewed_by, :preuve, :note
                )
                """
            ),
            {
                "contrat_id": int(contrat_id),
                "organisation": contrat.get("organisation"),
                "nom_contrat": contrat.get("nom_contrat"),
                "months": months,
                "previous_expiration": previous_expiration,
                "new_expiration": new_expiration,
                "base_de_calcul": base,
                "renewed_at": renewed_at,
                "renewed_by": renewed_by,
                "preuve": preuve,
                "note": note_renouvellement,
            },
        )

    return {
        "id": int(contrat_id),
        "organisation": contrat.get("organisation"),
        "nom_contrat": contrat.get("nom_contrat"),
        "months": months,
        "duree": duree,
        "previousExpiration": previous_expiration,
        "newExpiration": new_expiration,
        "previous_expiration": previous_expiration,
        "new_expiration": new_expiration,
        "base_de_calcul": base,
        "renewedAt": renewed_at.isoformat(),
        "renewed_at": renewed_at.isoformat(),
        "renewedBy": renewed_by,
        "renewed_by": renewed_by,
        "renewedByName": renewed_by or "Utilisateur",
        "renewedByUsername": renewed_by or "",
        "preuve": preuve,
        "note": note_renouvellement,
        "statut": "renouvele",
        "modele": "renewalBaseDate + addMonths (D3K)",
        "human_review": True,
        "auto_action": False,
        "contrat": updated,
    }


def _init_renewal_table() -> None:
    """Journal de renouvellement, séparé de l'archivage."""

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS contrat_renewal (
                    id SERIAL PRIMARY KEY,
                    contrat_id INTEGER NOT NULL,
                    organisation TEXT,
                    nom_contrat TEXT,
                    months INTEGER NOT NULL,
                    previous_expiration DATE,
                    new_expiration DATE,
                    base_de_calcul DATE,
                    renewed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    renewed_by TEXT,
                    preuve TEXT,
                    note TEXT,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )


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
        conn.execute(text(
            "ALTER TABLE contrats ADD COLUMN IF NOT EXISTS archive boolean NOT NULL DEFAULT false"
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
