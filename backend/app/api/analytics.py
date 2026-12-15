import pandas as pd
import requests

from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException
from app.services.db_service import( load_db_data, load_tenders)
from sqlalchemy import text
from app.database import engine
from app.services.sync_service import run_sync
from app.services import verification
from app.services import malipages
from app.services.organisation_duplicates import duplicate_report
from app.services.organisation_alias import confirm_alias, reject_alias
from app.services.publications import (
    organisation_rows,
    secteur_rows,
    type_counts,
    unified_publications,
    ville_rows,
)
from app.services.segmentation import (
    ACTIVE_MIN_PUBLICATIONS,
    PREMIUM_MIN_PUBLICATIONS,
    SEGMENT_ORDER,
    segment_counts,
    with_segment,
)
from app.services.weekly_activity import weekly_activity
from app.services.contrats import (
    lister_contrats,
    echeances_a_relancer,
    clients_sans_contrat,
    creer_contrat,
    modifier_contrat,
    archiver_contrat,
    renew_contract,
)
from app.services.contract_renewal import renewal_assessment
from app.config import DATABASE_URL, N8N_API_KEY, N8N_BASE_URL, WRITE_API_KEY
from client_score import (
    get_client_scores,
    get_segments,
    get_risks,
    get_recommendations,
    get_alerts,
    get_dormant_key_accounts,
    get_risk_summary,
    get_structural_losses,
    get_verification_queue,
    get_client_360,
    get_reactivation_list,
    get_dormant_clients,
    SILENCE_FERMETURE_JOURS,
)
from client_score import build_client_scores
from predict_churn import predict_clients
from pydantic import BaseModel

class ReactivationAction(BaseModel):

    organisation: str
    channel: str
    result: str
    notes: str
    
    
    
router = APIRouter()


@router.get("/config")
def app_config():
    """Non-sensitive runtime configuration, used by the Settings screen."""

    try:
        from sqlalchemy.engine import make_url

        url = make_url(DATABASE_URL)
        database = {
            "host": url.host,
            "port": url.port,
            "name": url.database,
        }
    except Exception:
        database = None

    return {
        "database": database,
        "n8n": {
            "base_url": N8N_BASE_URL,
            "configured": bool(N8N_API_KEY),
        },
        "segmentation": {
            "premium_min_publications": PREMIUM_MIN_PUBLICATIONS,
            "active_min_publications": ACTIVE_MIN_PUBLICATIONS,
        },
        "write_protection_enabled": bool(WRITE_API_KEY),
    }


@router.get("/client-reactivation")
def client_reactivation():
    """Liste de réactivation à priorité unique (moteur Python unique).

    Utilise `build_client_scores()` et `_score_frame()` : la même définition
    de priorité que la fiche client et le tableau de bord. Remplace les
 anciennes vues SQL `client_reactivation_priority` et `client_reactivation_realtime`.
    """

    return get_reactivation_list()
    
@router.get(
    "/client-reactivation/{organisation}"
)
def client_details(
    organisation: str
):
    """Fiche de relance calculée sur le moteur Python (priorité unique)."""

    df = build_client_scores("realtime")

    if df.empty:
        return {
            "organisation": organisation,
            "insight": "Aucune donnée disponible."
        }

    cle = organisation.strip().lower()
    match = df[
        df["organisation"].astype(str).str.strip().str.lower() == cle
    ]

    if match.empty:
        return {
            "organisation": organisation,
            "insight": "Aucune donnée disponible."
        }

    client = match.iloc[0]

    total_jobs = int(client["total_jobs"]) if pd.notna(client["total_jobs"]) else 0
    total_tenders = int(client["total_tenders"]) if pd.notna(client["total_tenders"]) else 0
    total_interactions = int(client["total_interactions"]) if pd.notna(client["total_interactions"]) else 0

    priorite = client["priority"]
    action = client["action"]
    jours = int(client["jours_depuis_pub"])
    derniere = str(client["derniere_activite"])

    insight = (
        f"{client['organisation']} représente une opportunité de "
        f"réactivation {priorite.lower()}. "
        f"L'organisation totalise {total_interactions} interactions historiques "
        f"sur Malibaara ({total_jobs} Jobs et {total_tenders} AO). "
        f"La dernière activité remonte au {derniere}, "
        f"soit {jours} jours d'inactivité. "
        f"Compte tenu de son historique important "
        f"et de sa période d'absence prolongée, "
        f"une action de reconquête est recommandée. "
        f"Action suggérée : {action}."
    )

    return {
        "organisation": client["organisation"],
        "total_jobs": total_jobs,
        "total_tenders": total_tenders,
        "total_interactions": total_interactions,
        "derniere_activite": derniere,
        "jours_inactivite": jours,
        "priorite": priorite,
        "action": action,
        "score": total_jobs + total_tenders + total_interactions,
        "insight": insight,
    }

@router.get("/client-history/{organisation}")
def client_history(organisation: str):

    query = """
    WITH jobs AS (

        SELECT
            EXTRACT(
                YEAR FROM date_publication_date
            ) AS annee,

            COUNT(*) AS jobs

        FROM publications_archive

        WHERE nom_entreprise ILIKE :organisation

        GROUP BY annee

    ),

    tenders AS (

        SELECT
            EXTRACT(
                YEAR FROM date_publication_date
            ) AS annee,

            COUNT(*) AS tenders

        FROM tenders_archive

        WHERE organisation ILIKE :organisation

        GROUP BY annee

    )

    SELECT

        COALESCE(
            jobs.annee,
            tenders.annee
        ) AS annee,

        COALESCE(
            jobs.jobs,
            0
        ) AS jobs,

        COALESCE(
            tenders.tenders,
            0
        ) AS tenders

    FROM jobs

    FULL OUTER JOIN tenders

    ON jobs.annee = tenders.annee

    ORDER BY annee
    """

    df = pd.read_sql(
        text(query),
        engine,
        params={
            "organisation": f"%{organisation}%"
        }
    )
    if df.empty:
        return []
    # Supprime tous les NaN
    df = df.fillna(0)

    # Conversion explicite
    df["annee"] = df["annee"].astype(int)
    df["jobs"] = df["jobs"].astype(int)
    df["tenders"] = df["tenders"].astype(int)

    return df.to_dict(
        orient="records"
    )


class ReactivationAction(BaseModel):

    organisation: str
    channel: str
    result: str
    notes: str

@router.post("/client-reactivation-history")
def add_reactivation_history(
    payload: ReactivationAction
):

    query = """
    INSERT INTO client_reactivation_history
    (
        organisation,
        channel,
        result,
        notes
    )
    VALUES
    (
        :organisation,
        :channel,
        :result,
        :notes
    )
    """

    with engine.begin() as conn:

        conn.execute(
            text(query),
            payload.model_dump()
        )

    return {
        "message": "Action enregistrée"
    }

@router.get("/client-recent-activity/{organisation}")
def client_recent_activity(organisation: str):

    query = """
    SELECT
        titre,
        date_publication_date,
        'Job' AS type

    FROM publications_archive

    WHERE nom_entreprise ILIKE :organisation

    UNION ALL

    SELECT
        titre,
        date_publication_date,
        'AO' AS type

    FROM tenders_archive

    WHERE organisation ILIKE :organisation

    ORDER BY date_publication_date DESC

    LIMIT 20
    """

    df = pd.read_sql(
        text(query),
        engine,
        params={
            "organisation": f"%{organisation}%"
        }
    )

    return df.to_dict(
        orient="records"
    )

@router.get("/dormant-clients")
def dormant_clients():
    """Grands comptes dormants, selon la définition unique du moteur Python."""

    return get_dormant_clients()


@router.get("/executive-overview")
def executive_overview():

    query = """
    SELECT
        COUNT(*) AS organisations,
        SUM(total_jobs) AS total_jobs,
        SUM(total_tenders) AS total_tenders,
        SUM(total_interactions) AS total_interactions
    FROM client_interactions
    """

    return pd.read_sql(
        text(query),
        engine
    ).iloc[0].to_dict()
    
@router.get("/top-opportunities")
def top_opportunities(limit: int = 5):
    """Meilleures relances, comptes fermés exclus.

    La table `client_reactivation_priority` est une archive figée : elle
    listait encore MINUSMA, fermée depuis 2023, en tête des appels à passer.
    On lit la vue temps réel, qui exclut les fermetures confirmées.
    """

    return client_reactivation_realtime()[:limit]

@router.get("/interaction-history")
def interaction_history():

    query = """
    WITH jobs AS (

        SELECT
            EXTRACT(
                YEAR FROM date_publication_date
            ) AS annee,

            COUNT(*) AS jobs

        FROM publications_archive

        WHERE date_publication_date IS NOT NULL

        GROUP BY annee

    ),

    tenders AS (

        SELECT
            EXTRACT(
                YEAR FROM date_publication_date
            ) AS annee,

            COUNT(*) AS tenders

        FROM tenders_archive

        WHERE date_publication_date IS NOT NULL

        GROUP BY annee

    )

    SELECT

        COALESCE(
            jobs.annee,
            tenders.annee
        ) AS annee,

        COALESCE(
            jobs.jobs,
            0
        ) AS jobs,

        COALESCE(
            tenders.tenders,
            0
        ) AS tenders

    FROM jobs

    FULL OUTER JOIN tenders

    ON jobs.annee = tenders.annee

    ORDER BY annee
    """

    df = pd.read_sql(
        text(query),
        engine
    )

    df = df.fillna(0)

    df["annee"] = df["annee"].astype(int)
    df["jobs"] = df["jobs"].astype(int)
    df["tenders"] = df["tenders"].astype(int)

    return df.to_dict(
        orient="records"
    )

def _fr_int(value: int | float) -> str:
    """Sépare les milliers par une espace, comme en français."""
    return f"{int(value):,}".replace(",", " ")


def _fr_pct(value: float) -> str:
    """Écrit un pourcentage avec la virgule décimale française."""
    return str(value).replace(".", ",")


def _trend_sentence() -> str | None:
    """Compare les deux dernières années complètes, sans extrapoler l'année en cours."""

    query = """
    WITH jobs AS (
        SELECT EXTRACT(YEAR FROM date_publication_date)::int AS annee,
               COUNT(*) AS n
        FROM publications_archive
        WHERE date_publication_date IS NOT NULL
        GROUP BY 1
    ),
    tenders AS (
        SELECT EXTRACT(YEAR FROM date_publication_date)::int AS annee,
               COUNT(*) AS n
        FROM tenders_archive
        WHERE date_publication_date IS NOT NULL
        GROUP BY 1
    )
    SELECT COALESCE(jobs.annee, tenders.annee) AS annee,
           COALESCE(jobs.n, 0) AS jobs,
           COALESCE(tenders.n, 0) AS tenders
    FROM jobs
    FULL OUTER JOIN tenders ON jobs.annee = tenders.annee
    ORDER BY annee
    """

    df = pd.read_sql(text(query), engine)

    if df.empty:
        return None

    # Une année incomplète (celle en cours) ne se compare pas : on l'écarte.
    df = df[df["annee"] < date.today().year].tail(2)

    if len(df) < 2:
        return None

    precedent, dernier = df.iloc[0], df.iloc[1]
    ecart = int(dernier["tenders"]) - int(precedent["tenders"])

    if ecart > 0:
        tendance = f"Les appels d'offres progressent (+{ecart})."
    elif ecart < 0:
        tendance = f"Les appels d'offres reculent ({ecart})."
    else:
        tendance = "Les appels d'offres sont stables."

    return (
        f"En {int(dernier['annee'])}, la plateforme comptait "
        f"{_fr_int(dernier['jobs'])} offres d'emploi et "
        f"{_fr_int(dernier['tenders'])} appels d'offres, contre "
        f"{_fr_int(precedent['jobs'])} et {_fr_int(precedent['tenders'])} "
        f"en {int(precedent['annee'])}. {tendance}"
    )


@router.get("/executive-insight")
def executive_insight():
    """Résumé exécutif calculé, jamais rédigé à l'avance.

    L'ancien texte affirmait « les appels d'offres ont fortement progressé
    depuis 2022 » sans le mesurer, et comptait 678 organisations (archive)
    quand le portefeuille en affiche 679. Chaque phrase est désormais dérivée
    des données ; une tendance n'est annoncée que si elle est vérifiée.
    """

    df = build_client_scores("realtime")
    counts = type_counts()
    organisations = organisation_rows()
    secteurs = secteur_rows()
    villes = ville_rows()
    metrics = business_metrics()

    total = int(len(df))
    jours = df["jours_depuis_pub"]

    if total:
        actifs = int(((jours <= 90) & (~df["est_ferme"])).sum())
        relancer = int(
            (
                (jours > 90)
                & (jours < SILENCE_FERMETURE_JOURS)
                & (~df["est_ferme"])
                & (~df["activite_ailleurs"])
            ).sum()
        )
        candidats = int(df["fermeture_candidate"].sum())
        fermes = int(df["est_ferme"].sum())
        ailleurs = int(
            (
                df["activite_ailleurs"]
                & (~df["est_ferme"])
                & (jours > 90)
            ).sum()
        )
    else:
        actifs = relancer = candidats = fermes = ailleurs = 0

    publications = counts["offres_emploi"] + counts["appels_offre"]
    part_ao = (
        round(100 * counts["appels_offre"] / publications, 1)
        if publications
        else 0.0
    )

    phrases = []

    portefeuille = (
        f"Portefeuille : {total} organisations suivies, dont {actifs} actives "
        f"(moins de 90 jours), {relancer} à relancer (91 à 364 jours), "
        f"{candidats} à vérifier (silence de 12 mois ou plus, fermeture non "
        f"confirmée) et {fermes} fermée{'s' if fermes > 1 else ''} "
        f"(perte documentée ou preuve humaine)."
    )
    if ailleurs:
        portefeuille += (
            f" {ailleurs} publient ailleurs sans avoir repris ici."
        )
    phrases.append(portefeuille)

    if publications:
        ca = _fr_int(metrics["ca_ht"])
        phrases.append(
            f"Flux courant : {publications} publications — "
            f"{counts['appels_offre']} appels d'offres ({_fr_pct(part_ao)} %) et "
            f"{counts['offres_emploi']} offres d'emploi — portées par "
            f"{len(organisations)} organisations, soit {ca} FCFA HT."
        )

    if secteurs and villes:
        phrases.append(
            f"Le secteur le plus actif est {secteurs[0]['secteur']} "
            f"({secteurs[0]['total']} publications) et la ville, "
            f"{villes[0]['ville']} ({villes[0]['total']})."
        )

    tendance = _trend_sentence()
    if tendance:
        phrases.append(tendance)

    return {
        "insight": " ".join(phrases),
        # Même synthèse sans la première phrase, qui décrit le portefeuille :
        # l'e-mail hebdomadaire affiche déjà ces chiffres dans un bloc dédié.
        "insight_sans_portefeuille": " ".join(phrases[1:]),
        "chiffres": {
            "organisations": total,
            "actifs": actifs,
            "a_relancer": relancer,
            "candidats_fermeture": candidats,
            "fermes": fermes,
            "actifs_ailleurs": ailleurs,
            "publications": int(publications),
            "appels_offres": int(counts["appels_offre"]),
            "offres_emploi": int(counts["offres_emploi"]),
            "ca_ht": int(metrics["ca_ht"]),
        },
    }


@router.get("/automation-workflows")
def automation_workflows():

    if not N8N_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="N8N_API_KEY is not configured on the server.",
        )

    try:
        response = requests.get(
            f"{N8N_BASE_URL}/api/v1/workflows",
            headers={
                "X-N8N-API-KEY": N8N_API_KEY
            },
            timeout=10,
        )
        response.raise_for_status()
    except requests.exceptions.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail="n8n est indisponible pour le moment. "
                   "Vérifiez que le service est démarré, puis réessayez.",
        ) from exc

    workflows = []

    for wf in response.json()["data"]:

        workflows.append({
            "id": wf["id"],
            "nom": wf["name"],
            "statut": (
                "Actif"
                if wf["active"]
                else "Inactif"
            ),
            "created_at": wf["createdAt"],
            "updated_at": wf["updatedAt"],
        })

    return workflows


@router.get(
    "/client-reactivation-history/{organisation}"
)
def client_reactivation_history(
    organisation: str
):

    query = """
    SELECT *
    FROM client_reactivation_history
    WHERE organisation = :organisation
    ORDER BY action_date DESC
    """

    df = pd.read_sql(
        text(query),
        engine,
        params={
            "organisation": organisation
        }
    )

    return df.to_dict(
        orient="records"
    )


@router.get(
    "/client-loss-history/{organisation}"
)
def client_loss_history(
    organisation: str
):

    query = """
    SELECT *
    FROM client_loss_history
    WHERE organisation = :organisation
    ORDER BY loss_date DESC
    """

    df = pd.read_sql(
        text(query),
        engine,
        params={
            "organisation": organisation
        }
    )

    return df.to_dict(
        orient="records"
    )


@router.get("/client-loss-history")
def client_losses(limit: int = 100):

    query = """
    SELECT id, organisation, loss_date, reason
    FROM client_loss_history
    ORDER BY loss_date DESC
    LIMIT :limit
    """

    df = pd.read_sql(
        text(query),
        engine,
        params={
            "limit": limit
        }
    )

    return df.to_dict(
        orient="records"
    )


class ClientLoss(BaseModel):

    organisation: str
    reason: str
    loss_date: Optional[date] = None


@router.post("/client-loss-history")
def add_client_loss(payload: ClientLoss):

    query = """
    INSERT INTO client_loss_history
    (
        organisation,
        loss_date,
        reason
    )
    VALUES
    (
        :organisation,
        COALESCE(:loss_date, CURRENT_DATE),
        :reason
    )
    RETURNING id
    """

    with engine.begin() as conn:

        row = conn.execute(
            text(query),
            {
                "organisation": payload.organisation,
                "loss_date": payload.loss_date,
                "reason": payload.reason
            }
        ).first()

    return {
        "message": "Perte enregistrée",
        "id": row[0] if row else None
    }


@router.get(
    "/client-campaigns/{organisation}"
)
def client_campaigns(
    organisation: str
):

    query = """
    SELECT *
    FROM client_campaigns
    WHERE organisation = :organisation
    ORDER BY send_date DESC
    """

    df = pd.read_sql(
        text(query),
        engine,
        params={
            "organisation": organisation
        }
    )

    return df.to_dict(
        orient="records"
    )

@router.get(
    "/client-notes/{organisation}"
)
def client_notes(
    organisation: str
):

    query = """
    SELECT *
    FROM client_notes
    WHERE organisation = :organisation
    ORDER BY note_date DESC
    """

    df = pd.read_sql(
        text(query),
        engine,
        params={
            "organisation": organisation
        }
    )

    return df.to_dict(
        orient="records"
    )
    

class ClientNote(BaseModel):

    organisation: str
    auteur: str
    note: str
    

@router.post("/client-notes")
def add_client_note(
    payload: ClientNote
):

    query = """
    INSERT INTO client_notes
    (
        organisation,
        auteur,
        note
    )
    VALUES
    (
        :organisation,
        :auteur,
        :note
    )
    """

    with engine.begin() as conn:

        conn.execute(
            text(query),
            payload.model_dump()
        )

    return {
        "message": "Note ajoutée"
    }



@router.get("/weekly-report")
def weekly_report():
    """Contenu de l'e-mail hebdomadaire, lu tel quel par n8n.

    Trois blocs : l'activité de la semaine (fenêtre glissante de 7 jours),
    l'état du portefeuille, puis les risques et opportunités. Les cumuls
    historiques ont été retirés : « Jobs : 10 261 » ne disait rien de la
    semaine écoulée et laissait croire à un volume courant.

    Les opportunités venaient de `client_reactivation_priority`, une table
    d'archive qui plaçait MINUSMA — fermée depuis 2023 — en tête des relances.
    La liste temps réel exclut les fermetures confirmées ; les comptes
    seulement silencieux restent relançables et passent par la vérification.
    """

    sante = portfolio_health()
    activite = weekly_activity()

    overview = executive_overview()
    # La table d'interactions compte 678 lignes, le scoring 680 : on retient le
    # chiffre du scoring, seule source de vérité du tableau de bord.
    overview["organisations"] = sante["organisations"]

    return {
        "periode": activite["periode"],
        "semaine": {key: value for key, value in activite.items() if key != "periode"},
        "portefeuille": {
            "organisations": sante["organisations"],
            **sante["activite"],
        },
        "overview": overview,
        "churn": churn_summary(),
        "opportunities": client_reactivation_realtime()[:5],
        "insight": executive_insight()
    }
@router.get("/alerts")
def alerts():
    return get_alerts()
@router.get("/today-actions")
def today_actions():
    alerts = get_alerts()
    return alerts[:5]
@router.get("/churn-predictions")
def churn_predictions():

    df = predict_clients()

    return (
        df[
            [
                "organisation",
                "rfm_score",
                "predicted_churn"
            ]
        ]
        .sort_values(
            "predicted_churn",
            ascending=False
        )
        .to_dict(orient="records")
    )
@router.get("/churn-summary")
def churn_summary():
    """Risque des comptes ouverts, avec les définitions du tableau de bord.

    La version précédente moyennait les 680 lignes, fermées incluses : elle
    annonçait 632 « clients à risque » dont 490 muets depuis un an, et un
    churn moyen de 83,8 % qui ne décrivait plus aucun compte réel.
    """

    df = build_client_scores("realtime")

    ouverts = df[(~df["est_perdu"]) & (~df["est_ferme"])]

    if ouverts.empty:
        return {
            "risque_eleve": 0,
            "vip": 0,
            "churn_moyen": 0.0,
            "actions": 0
        }

    return {
        "risque_eleve": int((ouverts["rfm_score"] <= 8).sum()),
        "vip": int((ouverts["segment"] == "VIP").sum()),
        "churn_moyen": round(float(ouverts["predicted_churn"].mean()), 1),
        "actions": int(len(ouverts))
    }


@router.get("/risk-summary")
def risk_summary(source: str = "realtime"):
    return get_risk_summary(source=source)


@router.get("/dormant-key-accounts")
def dormant_key_accounts(limit: int = 20):
    return get_dormant_key_accounts(limit=limit)


@router.get("/structural-losses")
def structural_losses(source: str = "realtime"):
    return get_structural_losses(source=source)


@router.get("/client-reactivation-realtime")
def client_reactivation_realtime():
    """Liste de réactivation à priorité unique (moteur Python).

    Auparavant calculée sur la vue SQL `client_reactivation_realtime` avec ses
    propres seuils de priorité (80/60/40). Désormais la priorité et l'action
    viennent du même moteur que la fiche client et le tableau de bord : une
    seule grille pour toute l'application.
    """

    return get_reactivation_list()


@router.get("/client-segments")
def client_segments():
    return get_segments()


@router.get("/client-risk")
def client_risk():
    return get_risks()


@router.get("/recommendations")
def recommendations():
    return get_recommendations()
@router.get("/client-scores")
def client_scores():
    return get_client_scores()
@router.get("/tenders-dashboard")
def tenders_dashboard():

    df = load_tenders()

    return {
        "total": len(df),
        "organisations": df["organization"].nunique(),
        "villes": df["city"].nunique(),
        "categories": df["category"].nunique()
    }


@router.get("/contrats")
def contrats():
    """Liste des contrats de publication (module Contract 360).

    Les montants réels étant confidentiels, `valeur_estimee` est reconstituée
    depuis le volume publié sur 3 ans × prix unitaire (`source_valeur` =
    `estimee`). À afficher avec un badge « Estimé ».
    """
    return lister_contrats()


@router.get("/contrats/renouvellement-risque")
def contrats_renouvellement_risque(horizon: int = 90):
    """M3 — renouvellement survie + baseline, rien d'automatique."""

    if horizon < 1 or horizon > 365:
        raise HTTPException(status_code=422, detail="horizon doit être entre 1 et 365")

    contracts = lister_contrats()
    rows = [
        renewal_assessment(c, horizon=horizon, training=contracts)
        for c in contracts
        if not c.get("archive")
    ]
    rows.sort(key=lambda r: (-r["probabilite_renouvellement"], r["organisation"]))

    return {
        "phase": "M3",
        "modele": "baseline_heuristique + kaplan_meier",
        "horizon_jours": horizon,
        "total": len(rows),
        "human_review": True,
        "auto_action": False,
        "rows": rows,
    }


@router.get("/contrats/echeances")
def contrats_echeances(seuil: int = 90):
    """Contrats à notifier aux commerciaux : échéance ≤ `seuil` jours ou expirés.

    C'est la source de données du workflow n8n d'email quotidien.
    """
    return echeances_a_relancer(seuil)


@router.get("/contrats/sans-contrat")
def contrats_sans_contrat():
    """Clients actifs sans contrat (prospects à qualifier)."""
    return clients_sans_contrat()


class ContratInput(BaseModel):
    """Champs éditables d'un contrat.

    `nom_contrat` et `organisation` ne sont requis qu'à la création : un PATCH
    partiel peut n'envoyer qu'un seul champ. La validation métier est faite
    dans le service (`creer_contrat` / `modifier_contrat`).
    """

    nom_contrat: Optional[str] = None
    organisation: Optional[str] = None
    type: str = "abonnement"
    objet: str = "sponsoring"
    confidentiel: bool = False
    date_debut: Optional[str] = None
    date_fin: Optional[str] = None
    statut: str = "actif"
    note: Optional[str] = None


class ContratArchiveInput(BaseModel):
    archive: bool = True


@router.post("/contrats")
def contrats_creer(payload: ContratInput):
    """Crée un contrat. Le volume et la valeur sont recalculés côté serveur."""
    try:
        return creer_contrat(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/contrats/{contrat_id}")
def contrats_modifier(contrat_id: int, payload: ContratInput):
    """Met à jour un contrat, puis recalcule volume, taux et valeur."""
    try:
        return modifier_contrat(contrat_id, payload.model_dump(exclude_unset=True))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/contrats/{contrat_id}/archive")
def contrats_archiver(contrat_id: int, payload: ContratArchiveInput):
    """Archive (ou restaure) un contrat, sans supprimer ses données."""
    try:
        return archiver_contrat(contrat_id, payload.archive)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/contrats/{contrat_id}/renouvellement")
def contrat_renouvellement(contrat_id: int, horizon: int = 90):
    """M3 — renouvellement d'un contrat : baseline + survie, humain requis."""

    if horizon < 1 or horizon > 365:
        raise HTTPException(status_code=422, detail="horizon doit être entre 1 et 365")

    contracts = lister_contrats()
    contrat = next((c for c in contracts if int(c.get("id", -1)) == contrat_id), None)
    if contrat is None:
        raise HTTPException(status_code=404, detail=f"Contrat {contrat_id} introuvable")

    return renewal_assessment(contrat, horizon=horizon, training=contracts)


class ContratRenewalInput(BaseModel):
    """Renouvellement humain. `months=12` = +1 an, `months=6` = +6 mois."""

    months: int = 12
    renewed_by: Optional[str] = None
    preuve: Optional[str] = None
    note: Optional[str] = None


@router.post("/contrats/{contrat_id}/renouvellement")
def contrat_renouvellement_appliquer(
    contrat_id: int,
    payload: ContratRenewalInput,
):
    """Applique le renouvellement D3K : `renewalBaseDate` + `addMonths`.

    `months=12` ajoute une année, `months=6` ajoute 6 mois. `POST` explicite =
    action humaine. Pas de renouvellement automatique ni de facturation.
    """

    try:
        return renew_contract(
            contrat_id,
            months=payload.months,
            renewed_by=payload.renewed_by,
            preuve=payload.preuve,
            note=payload.note,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/dashboard")
def dashboard():
    """KPI globaux, sur le fil unifié.

    Lire `publications` seul donnait 18 organisations, 22 publications et un
    taux d'appels d'offres de 0 % — alors que la page Publications en affiche
    37 et 63. Un tableau de bord qui contredit l'écran d'à côté ne sert à rien.
    """
    organisations = organisation_rows()
    counts = type_counts()

    publications = counts["offres_emploi"] + counts["appels_offre"]

    segments = (
        segment_counts(pd.DataFrame(organisations))
        if organisations
        else {segment: 0 for segment in SEGMENT_ORDER}
    )

    taux_appels_offres = (
        round(counts["appels_offre"] / publications * 100, 1)
        if publications
        else 0.0
    )

    return {
        "organisations": len(organisations),
        "publications": publications,
        "offres_emploi": counts["offres_emploi"],
        "appels_offres": counts["appels_offre"],
        "premium": segments["Fréquent"],
        "actives": segments["Régulier"],
        "occasionnelles": segments["Occasionnel"],
        "taux_appels_offres": taux_appels_offres
    }

@router.get("/portfolio-health")
def portfolio_health():
    """Santé d'activité du portefeuille suivi.

    Une seule source de vérité : le scoring (`build_client_scores`), qui
    distingue une fermeture confirmée d'un simple candidat à vérifier. Lire la
    vue brute comptait 493 « dormants » dont MINUSMA, fermée depuis 2023, en
    tête des relances.
    """

    df = build_client_scores("realtime")

    if df.empty:
        return {
            "organisations": 0,
            "activite": {
                "actifs": 0,
                "a_relancer": 0,
                "candidats_fermeture": 0,
                "fermes": 0,
                "actifs_ailleurs": 0,
            },
            "interactions_fermees": 0,
            "derniere_activite": None,
            "prochaine_relance": None,
        }

    jours = df["jours_depuis_pub"]

    # Fermeture = preuve confirmée uniquement. Un compte silencieux depuis
    # 12 mois reste ouvert : il devient candidat à vérifier.
    fermes = df[df["est_ferme"]]
    candidats = df[df["fermeture_candidate"]]
    actifs = df[(jours <= 90) & (~df["est_ferme"])]
    a_relancer = df[
        (jours > 90)
        & (jours < SILENCE_FERMETURE_JOURS)
        & (~df["est_ferme"])
        & (~df["fermeture_candidate"])
        & (~df["activite_ailleurs"])
    ]
    # Silencieux ici, mais une annonce récente a été retrouvée ailleurs : ni
    # actif sur Malibaara, ni fermé. On le dit au lieu de le ranger de force.
    actifs_ailleurs = df[
        df["activite_ailleurs"]
        & (~df["est_ferme"])
        & (jours > 90)
    ]

    ouverts = df[(~df["est_ferme"]) & (~df["est_perdu"]) & (jours >= 90)]
    ouverts = ouverts.sort_values(
        ["est_dormant", "predicted_churn", "ca_estime_split"],
        ascending=[False, False, False],
    )

    prochaine = None
    if not ouverts.empty:
        top = ouverts.iloc[0]
        prochaine = {
            "organisation": top["organisation"],
            "priority": top["priority"],
            "jours_inactivite": int(top["jours_depuis_pub"]),
            "derniere_activite": str(pd.Timestamp(top["derniere_activite"]).date()),
            "ca_estime": int(top["ca_estime_split"]),
        }

    return {
        "organisations": int(len(df)),
        "activite": {
            "actifs": int(len(actifs)),
            "a_relancer": int(len(a_relancer)),
            "candidats_fermeture": int(len(candidats)),
            "fermes": int(len(fermes)),
            "actifs_ailleurs": int(len(actifs_ailleurs)),
        },
        "interactions_fermees": int(fermes["total_interactions"].sum()),
        "derniere_activite": (
            str(pd.Timestamp(df["derniere_activite"].max()).date())
            if df["derniere_activite"].notna().any()
            else None
        ),
        "prochaine_relance": prochaine,
    }


@router.get("/verification-queue")
def verification_queue(
    limit: int = 50,
    offset: int = 0,
    sample: Optional[int] = None,
    seed: int = 20261112,
):
    """File des comptes candidats à vérifier (silence ≥ 12 mois).

    `sample` tire un échantillon reproductible (même `seed`, même tirage) pour
    mesurer l'erreur de la règle sans se limiter aux plus gros comptes.
    """
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=422, detail="limit doit être entre 1 et 500")

    if offset < 0:
        raise HTTPException(status_code=422, detail="offset doit être positif")

    if sample is not None and not 1 <= sample <= 500:
        raise HTTPException(status_code=422, detail="sample doit être entre 1 et 500")

    return get_verification_queue(
        limit=limit,
        offset=offset,
        sample=sample,
        seed=seed,
    )


@router.get("/verification-meta")
def verification_meta():
    """Valeurs acceptées pour une preuve de veille."""
    return {
        "sources": list(verification.SOURCES),
        "results": list(verification.RESULTATS),
        "resultat_robot": verification.RESULTAT_ROBOT,
        "origines": list(verification.ORIGINES),
        "decisions": list(verification.DECISIONS),
    }


@router.get("/verification-summary")
def verification_summary(days: int = 30):
    """Totaux + agrégat par jour, pour l'écran « preuves »."""
    return {
        "totals": verification.totals(),
        "days": verification.daily_summary(days),
    }


@router.get("/verification-records")
def verification_records(limit: int = 200, review: Optional[str] = None):
    if review is not None and review not in (*verification.DECISIONS, "propose"):
        raise HTTPException(
            status_code=422,
            detail=f"Statut de revue inconnu : {review}",
        )
    return verification.list_records(limit=limit, review=review)


class VerificationRecord(BaseModel):

    organisation: str
    source: str
    result: str
    confidence: int = 0
    checked_on: Optional[date] = None
    evidence_url: Optional[str] = None
    notes: Optional[str] = None


@router.post("/verification-records")
def add_verification_record(payload: VerificationRecord):

    if payload.source not in verification.SOURCES:
        raise HTTPException(
            status_code=422,
            detail=f"Source inconnue : {payload.source}",
        )

    if payload.result not in verification.RESULTATS:
        raise HTTPException(
            status_code=422,
            detail=f"Résultat inconnu : {payload.result}",
        )

    if not payload.organisation.strip():
        raise HTTPException(status_code=422, detail="Organisation vide")

    if not 0 <= payload.confidence <= 100:
        raise HTTPException(
            status_code=422,
            detail="La confiance doit être comprise entre 0 et 100",
        )

    return verification.create_record(
        organisation=payload.organisation,
        source=payload.source,
        result=payload.result,
        confidence=payload.confidence,
        checked_on=payload.checked_on,
        evidence_url=payload.evidence_url,
        notes=payload.notes,
    )


class ReviewDecision(BaseModel):
    decision: str
    result: Optional[str] = None


@router.post("/verification-records/{record_id}/review")
def review_verification_record(record_id: int, payload: ReviewDecision):
    """Confirmer ou rejeter une proposition du robot.

    Une proposition confirmée devient une preuve ordinaire ; une proposition
    rejetée disparaît de l'écran mais reste en base (trace de l'erreur).
    """
    if payload.decision not in verification.DECISIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Décision inconnue : {payload.decision}",
        )

    if payload.result is not None and payload.result not in verification.RESULTATS:
        raise HTTPException(
            status_code=422,
            detail=f"Résultat inconnu : {payload.result}",
        )

    try:
        return verification.review_record(
            record_id, payload.decision, payload.result
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))


class IngestRequest(BaseModel):
    """Bornes de l'ingestion : un appel doit rester court."""

    limit_companies: int = 20
    max_jobs: int = 60
    delay: float = 1.0
    dry_run: bool = False


@router.post("/verification-ingest")
def verification_ingest(payload: IngestRequest | None = None):
    """Lit les annonces publiées sur Malipages et crée des propositions.

    Le robot n'écrit que des propositions (`review = 'propose'`) : rien n'entre
    dans les KPI de perte avant validation humaine.
    """
    payload = payload or IngestRequest()

    if not 1 <= payload.limit_companies <= 120:
        raise HTTPException(
            status_code=422, detail="limit_companies doit être entre 1 et 120"
        )
    if not 1 <= payload.max_jobs <= 300:
        raise HTTPException(
            status_code=422, detail="max_jobs doit être entre 1 et 300"
        )
    if not 0 <= payload.delay <= 5:
        raise HTTPException(status_code=422, detail="delay doit être entre 0 et 5")

    verification.ensure_table()

    portfolio = verification.portfolio_organisations()
    organisations = portfolio["organisation"].astype(str).tolist()
    if not organisations:
        raise HTTPException(
            status_code=409,
            detail="Portefeuille vide : impossible de rapprocher les annonces.",
        )

    known = verification.known_evidence_urls(malipages.SOURCE)

    proposals = malipages.collect(
        organisations,
        limit_companies=payload.limit_companies,
        max_jobs=payload.max_jobs,
        delay=payload.delay,
        skip_urls=known,
        log=lambda *_: None,
    )

    created = 0
    if not payload.dry_run:
        created = sum(
            1 for proposal in proposals if verification.create_proposal(**proposal)
        )

    return {
        "organisations_portefeuille": len(organisations),
        "annonces_connues": len(known),
        "propositions": len(proposals),
        "creees": created,
        "dry_run": payload.dry_run,
    }


@router.get("/organisations")
def organisations():
    """Organisations publiant sur Malibaara, offres **et** appels d'offres.

    L'ancienne version ne comptait que la table `publications` : les 19
    organisations qui ne publient que des appels d'offres n'apparaissaient pas
    dans la liste des clients.

    `publications` reste le total (offres + appels) parce que `with_segment()`
    segmente sur cette colonne : deux définitions concurrentes du même mot
    produiraient deux classements différents.
    """
    rows = organisation_rows()
    if not rows:
        return []

    return with_segment(pd.DataFrame(rows)).to_dict(orient="records")


@router.get("/organisation-duplicates")
def organisation_duplicates(min_score: float = 0.82, limit: int = 200):
    """M2 — inventaire + paires doublons non supervisées, rien n'est fusionné."""

    if not 0.0 <= min_score <= 1.0:
        raise HTTPException(status_code=422, detail="min_score doit être entre 0 et 1")

    if limit < 1 or limit > 5000:
        raise HTTPException(status_code=422, detail="limit doit être entre 1 et 5000")

    return duplicate_report(engine, min_score=min_score, limit=limit)


class OrganisationAlias(BaseModel):
    organisation_brut: str
    organisation_canonique: str
    verifie_par: Optional[str] = None
    preuve: Optional[str] = None
    source: Optional[str] = None


@router.post("/organisation-duplicates/confirm")
def organisation_duplicate_confirm(payload: OrganisationAlias):
    """Confirme humainement `brut -> canonique`. Pas de réécriture source."""

    try:
        return confirm_alias(
            engine,
            organisation_brut=payload.organisation_brut,
            organisation_canonique=payload.organisation_canonique,
            verifie_par=payload.verifie_par,
            preuve=payload.preuve,
            source=payload.source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/organisation-duplicates/reject")
def organisation_duplicate_reject(payload: OrganisationAlias):
    """Rejette humainement une paire proposée. Pas de fusion."""

    return reject_alias(
        engine,
        organisation_brut=payload.organisation_brut,
        organisation_canonique=payload.organisation_canonique,
        verifie_par=payload.verifie_par,
        preuve=payload.preuve,
        source=payload.source,
    )


@router.get("/publications")
def publications(limit: int = 300):
    """Offres d'emploi et appels d'offres dans un seul fil.

    `/publications` ne lisait que la table `publications` : les 41 appels
    d'offres stockés dans `tenders` n'étaient affichés nulle part.
    """
    return unified_publications(limit=limit)


@router.get("/secteurs")
def secteurs():
    """Publications par secteur, offres et appels confondus.

    Les appels d'offres portent leur secteur dans `tenders.category` : ne lire
    que `publications` donnait un classement amputé de 41 publications.
    """
    return secteur_rows()

@router.get("/villes")
def villes():
    """Publications par ville, offres et appels confondus."""
    return ville_rows()

@router.get("/insights")
def insights():
    """Tête de classement, sur le même périmètre que la liste des clients."""
    organisations = organisation_rows()
    secteurs = secteur_rows()
    villes = ville_rows()

    top_org = organisations[0] if organisations else None
    top_secteur = secteurs[0] if secteurs else None
    top_ville = villes[0] if villes else None

    return {
        "top_organisation": top_org["nom_entreprise"] if top_org else "Non disponible",
        "top_publications": top_org["publications"] if top_org else 0,

        "top_secteur": top_secteur["secteur"] if top_secteur else "Non disponible",
        "top_secteur_total": top_secteur["total"] if top_secteur else 0,

        "top_ville": top_ville["ville"] if top_ville else "Non disponible",
        "top_ville_total": top_ville["total"] if top_ville else 0,
    }

@router.get("/activity-summary")
def activity_summary():

    jobs = load_db_data()
    tenders = load_tenders()

    return {
        "offres_emploi": len(jobs),
        "appels_offres": len(tenders)
    }
@router.get("/sql-publications")
def sql_publications():

    with engine.connect() as conn:

        result = conn.execute(
            text(
                """
                SELECT *
                FROM publications
                WHERE is_active
                LIMIT 50
                """
            )
        )

        rows = [
            dict(row._mapping)
            for row in result
        ]

    return rows

@router.get("/top-employers")
def top_employers():

    with engine.connect() as conn:

        result = conn.execute(
            text("""
                SELECT
                    nom_entreprise,
                    COUNT(*) as publications
                FROM publications
                WHERE is_active
                GROUP BY nom_entreprise
                ORDER BY publications DESC
                LIMIT 10
            """)
        )

        return [
            dict(row._mapping)
            for row in result
        ]
@router.get("/stats")
def stats():

    with engine.connect() as conn:

        total_publications = conn.execute(
            text(
                "SELECT COUNT(*) FROM publications WHERE is_active"
            )
        ).scalar()

        total_companies = conn.execute(
            text(
                """
                SELECT COUNT(DISTINCT nom_entreprise)
                FROM publications
                WHERE is_active
                """
            )
        ).scalar()

    return {
        "publications": total_publications,
        "organisations": total_companies
    }

@router.post("/sync")
def sync():
    """Relance la collecte. Un échec est expliqué, pas avalé."""
    try:
        return run_sync()
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Synchronisation échouée : {exc}",
        ) from exc

@router.get("/last-sync")
def last_sync():

    with engine.connect() as conn:

        result = conn.execute(
            text("""
                SELECT
                    sync_date,
                    records,
                    status
                FROM sync_logs
                ORDER BY id DESC
                LIMIT 1
            """)
        )

        row = result.fetchone()

        if row:
            return dict(row._mapping)

        return {}
    
@router.get("/business-metrics")
def business_metrics():

    # `publications` ne contient aucune ligne `appel_offre` : compter les
    # appels dans ce DataFrame les facturait 0 FCFA. Les 41 appels d'offres
    # représentent 3 895 000 FCFA HT de chiffre d'affaires exposé.
    counts = type_counts()

    PRIX_OFFRE_HT = 55000
    TVA_OFFRE = 9900
    PRIX_OFFRE_TTC = 64900

    PRIX_APPEL_HT = 95000
    TVA_APPEL = 17100
    PRIX_APPEL_TTC = 112100

    offres = counts["offres_emploi"]
    appels = counts["appels_offre"]

    ca_ht = (
        offres * PRIX_OFFRE_HT
        + appels * PRIX_APPEL_HT
    )

    tva = (
        offres * TVA_OFFRE
        + appels * TVA_APPEL
    )

    ca_ttc = (
        offres * PRIX_OFFRE_TTC
        + appels * PRIX_APPEL_TTC
    )

    return {
        "offres": int(offres),
        "appels_offres": int(appels),
        "ca_ht": int(ca_ht),
        "tva": int(tva),
        "ca_ttc": int(ca_ttc)
    }

@router.get("/trends")
def trends():

    df = load_db_data()

    result = (
        df.groupby("date_publication")
        .size()
        .reset_index(name="publications")
    )

    return result.to_dict(orient="records")

@router.get("/tenders-cities")
def tenders_cities():

    df = load_tenders()

    result = (
        df.groupby("city")
        .size()
        .reset_index(name="total")
        .sort_values("total", ascending=False)
    )

    return result.to_dict(orient="records")
@router.get("/tenders-categories")
def tenders_categories():

    df = load_tenders()

    result = (
        df.groupby("category")
        .size()
        .reset_index(name="total")
        .sort_values("total", ascending=False)
    )

    return result.to_dict(orient="records")

@router.get("/tenders-organizations")
def tenders_organizations():

    df = load_tenders()

    result = (
        df.groupby("organization")
        .size()
        .reset_index(name="total")
        .sort_values("total", ascending=False)
    )

    return result.to_dict(orient="records")

@router.get("/tenders")
def tenders():

    df = load_tenders()

    return (
        df.sort_values(
            "publication_date",
            ascending=False
        )
        .to_dict(orient="records")
    )


@router.get("/client-360/{organisation}")
def client_360(organisation: str):
    """Fiche client agrégée, alignée sur le moteur de priorisation unique."""

    result = get_client_360(organisation)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Organisation introuvable"
        )

    return result
    
