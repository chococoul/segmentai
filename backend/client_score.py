import re
import unicodedata

import pandas as pd
from sqlalchemy import text
from app.database import engine
from app.services.organisation_alias import confirmed_aliases
from app.services.organisation_identity import (
    CONFIRMED_ALIASES,
    canonical_key,
    canonical_name,
    normalize_key,
)

PRIX_OFFRE_TTC = 64900
PRIX_AO_TTC = 112100

# Organisations qui publient gratuitement (partenariat) : leur valeur
# monétaire est nulle pour le scoring, sinon elles gonflent le CA du
# portefeuille et le « M » du RFM. Confirmé par le DG le 26/11/2026 : MINUSMA.
# Clés en minuscules, sans espaces parasites (alignées sur `clients["cle"]`).
ORGANISATIONS_GRATUITES = {
    "minusma",
}

# Seuils métier (voir la recommandation "grands comptes dormants").
INACTIVITE_PLAFOND_JOURS = 180
DORMANT_RFM_MIN = 9
DORMANT_INACTIVITE_MIN = 90

# Signal de silence : un compte sans publication depuis 12 mois, et sans trace
# d'activité ailleurs, devient un CANDIDAT À VÉRIFIER. Il n'est jamais fermé
# automatiquement : une société peut rester deux ou trois ans sans recruter puis
# revenir. Seule une confirmation humaine (`organisation_verification`,
# `review='confirme'` et `result='ferme'`) ferme le compte.
SILENCE_FERMETURE_JOURS = 365

# Fenêtre de recherche d'une preuve d'activité ailleurs. Volontairement séparée
# du seuil de silence : une annonce de plus de 12 mois ne prouve pas une
# activité actuelle, même si le silence, lui, reste un signal à vérifier.
ACTIVITE_AILLEURS_JOURS = 365

# Seuils adaptatifs : le silence n'a pas le même sens pour un compte qui publie
# chaque semaine et pour un compte qui publie chaque trimestre. On compare donc
# le silence au rythme propre de chaque organisation (médiane des écarts entre
# publications successives).
RYTHME_PLANCHER_JOURS = 30   # sous ce rythme, la mesure n'est pas fiable (censure)
RYTHME_SEUIL = 1.5           # silence > 1,5 × le cycle habituel → rupture de rythme

RESULTATS_ACTIVITE_AILLEURS = (
    "parti_concurrent",
    "publie_ailleurs_site",
    "actif_ailleurs",
    "annonce_trouvee",
)

# Sources d'activité autorisées. La récence est calculée par défaut sur la vue
# temps réel, qui inclut les snapshots courants (jobs + appels d'offres).
SOURCES_ACTIVITE = {
    "archive": "client_interactions",
    "realtime": "client_interactions_realtime",
}

COLONNES_DORMANT = [
    "organisation",
    "total_jobs",
    "total_tenders",
    "total_interactions",
    "premiere_activite",
    "derniere_activite",
    "jours_depuis_pub",
    "rfm_score",
    "segment",
    "predicted_churn",
    "priority",
    "action",
    "ca_estime",
    "ca_estime_split",
    "est_dormant",
]


def _resolve_source(source):
    try:
        return SOURCES_ACTIVITE[source]
    except KeyError:
        raise ValueError(
            f"Source inconnue: {source}. "
            f"Valeurs acceptées: {', '.join(SOURCES_ACTIVITE)}"
        )


def load_client_interactions(source="realtime"):

    query = f"""
    SELECT *
    FROM {_resolve_source(source)}
    """

    return pd.read_sql(
        text(query),
        engine
    )


def _load_rythme_client(aliases=None):
    """Médiane des écarts entre publications successives, par organisation.

    Source : `client_activities` (une ligne par publication). Une organisation
    qui n'a publié qu'une seule fois n'a pas de rythme mesurable : sa valeur
    reste absente, et le scoring retombe sur le plancher de 30 jours.
    """

    df = pd.read_sql(
        text("""
        SELECT organisation, date_activite
        FROM client_activities
        """),
        engine
    )

    if df.empty:
        return pd.Series(dtype=float)

    df["date_activite"] = pd.to_datetime(df["date_activite"])
    df["cle"] = df["organisation"].map(
        lambda v: canonical_key(str(v), aliases)
    )

    tri = (
        df[["cle", "date_activite"]]
        .dropna(subset=["cle", "date_activite"])
        .sort_values(["cle", "date_activite"])
        .drop_duplicates(subset=["cle", "date_activite"])
    )

    tri["gap"] = tri.groupby("cle")["date_activite"].diff().dt.days

    return tri.dropna(subset=["gap"]).groupby("cle")["gap"].median()


def segment_client(score):

    if score >= 13:
        return "VIP"

    # « Fidèle » et non « Actif » : le statut d'un compte est déjà « Actif »
    # (voir get_client_360). Deux notions différentes ne doivent pas porter le
    # même mot, sinon la fiche affiche « Actif » à côté de « Critique » sans
    # qu'on sache si c'est un segment ou un état.
    if score >= 9:
        return "Fidèle"

    if score >= 5:
        return "À risque"

    return "À reconquérir"


def action_client(segment, probability):

    if probability >= 80:
        return "Appel immédiat"

    if probability >= 60:
        return "Relance commerciale"

    if segment == "VIP":
        return "Programme VIP"

    if segment == "Fidèle":
        return "Fidélisation"

    return "Suivi normal"


def priority(probability):

    if probability >= 80:
        return "Critique"

    if probability >= 60:
        return "Haute"

    if probability >= 30:
        return "Normale"

    return "Faible"


def churn_probability(score, jours_depuis_pub=None):
    """Seule grille de churn valide — définie par le plan directeur §6.2-6.3.

    Remplace les trois anciennes définitions concurrentes (70/25, 80/60/30,
    "RFM 8/15 ou moindre"). Le seuils sont maintenant fixes et documentés :
    
    - score  VIP (>=13)  → churn = 5  (très faible risque)
    - score Fidèle (>=9) → churn = 25 (risque modéré)
    - score À risque (>=5) → churn = 70 (risque élevé)
    - score <5           → churn = 90 (presque certain de partir)
    - inactivité >= 180j → churn plaqué à 90 (indépendance du volume)
    
    Les seuils de présentation (90/60/30 jours à l'affichage) sont dérivés
    de cette valeur, pas des règles de calcul différentes selon les écrans.
    """
    # Plafond inactivité : >= 180 jours → churn plaqué à 90
    # (indépendance du volume publié passé, comme décidé par la direction)
    if jours_depuis_pub is not None and jours_depuis_pub >= INACTIVITE_PLAFOND_JOURS:
        return 90

    # Seuils RFM unique référence (plus de 3 définitions selon les écrans)
    if score >= 13:
        return 5
    if score >= 9:
        return 25
    if score >= 5:
        return 70

    # < 5 : churn très élevé
    return 90


def _date_reference():
    return pd.Timestamp.today().normalize()


def _load_loss_keys(aliases=None):
    """Clés normalisées des organisations déclarées perdues."""

    try:
        losses = pd.read_sql(
            text("""
            SELECT lower(trim(organisation)) AS cle
            FROM client_loss_history
            """),
            engine
        )
    except Exception:
        return set()

    return {
        canonical_key(v, aliases)
        for v in losses["cle"].dropna()
        if canonical_key(v, aliases)
    }


def _load_closed_keys(aliases=None):
    """Fermetures confirmées : perte documentée ou preuve `ferme` validée."""

    keys = set(_load_loss_keys(aliases))

    try:
        rows = pd.read_sql(
            text("""
            SELECT lower(trim(organisation)) AS cle
            FROM organisation_verification
            WHERE review = 'confirme' AND result = 'ferme'
            """),
            engine
        )
    except Exception:
        return keys

    extra = {
        canonical_key(v, aliases)
        for v in rows["cle"].dropna()
        if canonical_key(v, aliases)
    }

    return keys | extra


def _load_activity_evidence_keys(aliases=None):
    """Organisations vues publiant ailleurs récemment.

    Une preuve d'activité ailleurs écarte le compte de la file de vérification :
    il n'est pas silencieux partout, seulement sur Malibaara. La fenêtre de
    preuve (`ACTIVITE_AILLEURS_JOURS`) est indépendante du seuil de silence.
    """

    try:
        rows = pd.read_sql(
            text("""
            SELECT lower(trim(organisation)) AS cle
            FROM organisation_verification
            WHERE review <> 'rejete'
              AND result = ANY(:resultats)
              AND COALESCE(published_on, checked_on)
                  >= CURRENT_DATE - :jours
            """),
            engine,
            params={
                "resultats": list(RESULTATS_ACTIVITE_AILLEURS),
                "jours": ACTIVITE_AILLEURS_JOURS,
            },
        )
    except Exception:
        return set()

    return {
        canonical_key(v, aliases)
        for v in rows["cle"].dropna()
        if canonical_key(v, aliases)
    }


def _closure_reason(row):
    """Motif lisible de la fermeture ou du signal de vérification."""

    if bool(row["est_ferme_confirme"]):
        return "Fermeture confirmée (perte documentée ou preuve validée)"

    if bool(row.get("fermeture_candidate", False)):
        return (
            "Aucune publication depuis 12 mois, aucune activité trouvée "
            "ailleurs — fermeture à confirmer"
        )

    return ""



def _score_frame(clients, source="realtime"):
    """Applique le scoring à un DataFrame d'activité déjà chargé.

    Utilisé par la liste, les alertes et la fiche client : une seule définition
    de la priorité pour toute l'application.
    """

    if clients.empty:
        return pd.DataFrame()

    clients = clients.copy()

    today = _date_reference()

    clients["derniere_activite"] = pd.to_datetime(
        clients["derniere_activite"]
    )

    clients["jours_depuis_pub"] = (
        today - clients["derniere_activite"]
    ).dt.days

    # Une organisation sans date d'activité est traitée comme très ancienne,
    # jamais comme "récente" (et évite les NaN non sérialisables en JSON).
    clients["jours_depuis_pub"] = (
        clients["jours_depuis_pub"]
        .fillna(9999)
        .astype(int)
    )

    # Clé de rapprochement tolérante : casse/espaces + alias humains persistés.
    aliases = confirmed_aliases(engine)
    clients["cle"] = clients["organisation"].map(
        lambda n: canonical_key(str(n), aliases)
    )

    # Rythme propre à chaque organisation : la médiane des écarts entre deux
    # publications. Le silence est ensuite exprimé en multiples de ce rythme.
    # Un compte qui publie chaque semaine et se tait 60 jours est en rupture ;
    # un compte trimestriel à 60 jours est simplement dans son cycle.
    rythme = _load_rythme_client(aliases)
    clients["rythme_jours"] = clients["cle"].map(rythme).astype(float)
    clients["silence_norme"] = (
        clients["jours_depuis_pub"]
        / clients["rythme_jours"]
        .fillna(RYTHME_PLANCHER_JOURS)
        .clip(lower=RYTHME_PLANCHER_JOURS)
    )
    clients["rythme_depasse"] = clients["silence_norme"] > RYTHME_SEUIL

    # Fermeture : uniquement une preuve confirmée (perte documentée ou preuve
    # humaine `ferme`). Le silence de 12 mois ne ferme plus rien : il produit un
    # candidat à vérifier, calculé plus bas une fois `est_perdu` connu.
    clients["est_ferme_confirme"] = clients["cle"].isin(_load_closed_keys(aliases))
    clients["activite_ailleurs"] = clients["cle"].isin(
        _load_activity_evidence_keys(aliases)
    )
    clients["est_ferme"] = clients["est_ferme_confirme"]

    # =====================
    # RECENCY
    # =====================

    clients["recency_score"] = pd.cut(
        clients["jours_depuis_pub"],
        bins=[-1, 30, 90, 180, 99999],
        labels=[5, 4, 2, 1]
    )

    clients["recency_score"] = (
        clients["recency_score"]
        .cat.add_categories([0])
        .fillna(0)
        .astype(int)
    )

    # =====================
    # FREQUENCY
    # =====================

    clients["frequency_score"] = pd.cut(
        clients["total_interactions"],
        bins=[-1, 5, 20, 100, 999999],
        labels=[1, 2, 4, 5]
    )

    clients["frequency_score"] = (
        clients["frequency_score"]
        .cat.add_categories([0])
        .fillna(0)
        .astype(int)
    )

    # =====================
    # MONETARY
    # =====================

    # Le score monétaire conserve la règle historique (tarif offre appliqué à
    # toutes les interactions) pour rester comparable aux segments existants.
    clients["ca_estime"] = (
        clients["total_interactions"]
        * PRIX_OFFRE_TTC
    )

    # Estimation plus juste pour l'affichage : tarif réel par type.
    clients["ca_estime_split"] = (
        clients["total_jobs"].fillna(0) * PRIX_OFFRE_TTC
        + clients["total_tenders"].fillna(0) * PRIX_AO_TTC
    )

    clients["monetary_score"] = pd.cut(
        clients["ca_estime"],
        bins=[
            -1,
            500000,
            2000000,
            10000000,
            999999999999
        ],
        labels=[1, 2, 4, 5]
    )

    clients["monetary_score"] = (
        clients["monetary_score"]
        .cat.add_categories([0])
        .fillna(0)
        .astype(int)
    )

    # Les organisations « gratuites » ne rapportent rien : leur valeur
    # monétaire est nulle, sinon elles gonfleraient le CA du portefeuille,
    # le M du RFM et les classements par valeur.
    gratuit = clients["cle"].isin(ORGANISATIONS_GRATUITES)
    clients.loc[gratuit, "ca_estime"] = 0
    clients.loc[gratuit, "ca_estime_split"] = 0
    clients.loc[gratuit, "monetary_score"] = 0

    # =====================
    # RFM
    # =====================

    clients["rfm_score"] = (
        clients["recency_score"]
        + clients["frequency_score"]
        + clients["monetary_score"]
    )

    clients["predicted_churn"] = [
        churn_probability(score, jours)
        for score, jours in zip(
            clients["rfm_score"],
            clients["jours_depuis_pub"]
        )
    ]

    clients["segment"] = (
        clients["rfm_score"]
        .apply(segment_client)
    )

    # Organisation déclarée perdue : on la sort des cibles de relance.
    clients["est_perdu"] = (
        clients["cle"].isin(_load_loss_keys(aliases))
    )

    # Candidat à vérifier : silence ≥ 12 mois, aucune activité trouvée ailleurs,
    # pas de fermeture confirmée et pas de perte déclarée. Le compte reste
    # OUVERT et relançable ; il entre seulement dans la file de vérification.
    clients["fermeture_candidate"] = (
        (clients["jours_depuis_pub"] >= SILENCE_FERMETURE_JOURS)
        & (~clients["activite_ailleurs"])
        & (~clients["est_ferme_confirme"])
        & (~clients["est_perdu"])
    )

    # Grand compte dormant : forte valeur (RFM >= 9) ET silence >= 90 jours.
    # C'est le segment que le scoring RFM seul ne remonte pas. Un compte fermé
    # n'est pas une cible de relance, même s'il a beaucoup publié par le passé.
    clients["est_dormant"] = (
        (clients["rfm_score"] >= DORMANT_RFM_MIN)
        & (clients["jours_depuis_pub"] >= DORMANT_INACTIVITE_MIN)
        & (~clients["est_perdu"])
        & (~clients["est_ferme"])
    )

    clients["fermeture"] = clients.apply(_closure_reason, axis=1)

    clients["priority"] = (
        clients["predicted_churn"]
        .apply(priority)
    )

    clients["action"] = clients.apply(
        lambda row: action_client(
            row["segment"],
            row["predicted_churn"]
        ),
        axis=1
    )

    # La priorité traduit l'urgence commerciale, pas seulement la probabilité.
    # Un grand compte dormant reste une cible critique même si son RFM le
    # classe "Fidèle" avec un churn heuristique de 25 %.
    clients.loc[clients["est_dormant"], "priority"] = "Critique"
    clients.loc[clients["est_dormant"], "action"] = "Appel immédiat"

    # Rupture de rythme : un compte ouvert, silencieux bien au-delà de son
    # propre cycle, mérite une relance même s'il n'a pas encore atteint les
    # 90 jours du seuil fixe. On relève la priorité sans jamais rétrograder
    # (Critique et Haute sont conservées), et on explicite l'action.
    rupture = (
        clients["rythme_depasse"]
        & (~clients["est_ferme"])
        & (~clients["est_perdu"])
        & (~clients["est_dormant"])
    )
    clients.loc[rupture, "priority"] = clients.loc[rupture, "priority"].apply(
        lambda p: p if p in ("Critique", "Haute") else "Haute"
    )
    clients.loc[rupture, "action"] = "Relance — rythme dépassé"

    clients["source_activite"] = source

    return clients


def build_client_scores(source="realtime"):
    """Charge l'activité puis applique le scoring (source temps réel par défaut)."""

    return _score_frame(load_client_interactions(source), source)


def _json_safe(records):
    """Remplace les NaN/NaT pandas par ``None`` pour un JSON propre.

    Plusieurs colonnes du moteur (`rythme_jours`, `silence_norme`, dates
    absentes) peuvent contenir un NaN : sans ce nettoyage, la sérialisation
    FastAPI produit des valeurs non standard. On normalise ici, au plus près
    du moteur, pour que toutes les listes exposent le même contrat.
    """

    for rec in records:
        for key, value in list(rec.items()):
            if isinstance(value, float) and pd.isna(value):
                rec[key] = None

    return records


def _normalise_rythme(records):
    """Arrondit le rythme/silence et force `rythme_depasse` en booléen.

    Le rythme est inconnu pour les comptes à une seule publication : on renvoie
    ``None`` plutôt qu'un NaN, qui ferait échouer la sérialisation JSON.
    """

    for rec in records:
        rythme = rec.get("rythme_jours")
        rec["rythme_jours"] = (
            None if pd.isna(rythme) else int(round(float(rythme)))
        )
        silence = rec.get("silence_norme")
        rec["silence_norme"] = (
            None if pd.isna(silence) else round(float(silence), 1)
        )
        rec["rythme_depasse"] = bool(rec.get("rythme_depasse", False))

    return records


def get_recommendations(source="realtime"):

    df = build_client_scores(source)

    if df.empty:
        return []

    return (
        df[(~df["est_perdu"]) & (~df["est_ferme"])][
            [
                "organisation",
                "rfm_score",
                "predicted_churn",
                "segment",
                "priority",
                "action",
                "jours_depuis_pub",
                "ca_estime",
                "ca_estime_split",
                "est_dormant"
            ]
        ]
        .sort_values(
            ["est_dormant", "predicted_churn", "ca_estime_split"],
            ascending=[False, False, False]
        )
        .to_dict(orient="records")
    )


def get_reactivation_list(source="realtime"):
    """Liste de relance à priorité unique (moteur Python).

    Remplace les anciennes vues SQL `client_reactivation_priority` et
    `client_reactivation_realtime` : la priorité et l'action viennent du même
    moteur que la fiche client et le tableau de bord. Ne cible que les comptes
    encore ouverts, silencieux depuis plus de 90 jours (les comptes fermés
    confirmés sont exclus par `est_ferme`). Les comptes seulement candidats à
    une vérification restent relançables.
    """

    df = build_client_scores(source)

    if df.empty:
        return []

    cibles = df[
        (~df["est_perdu"])
        & (~df["est_ferme"])
        & (df["jours_depuis_pub"] > 90)
    ].copy()

    for col in ("total_jobs", "total_tenders", "total_interactions"):
        cibles[col] = cibles[col].fillna(0).astype(int)

    cibles["premiere_activite"] = pd.to_datetime(
        cibles["premiere_activite"]
    ).dt.strftime("%Y-%m-%d")

    cibles["derniere_activite"] = pd.to_datetime(
        cibles["derniere_activite"]
    ).dt.strftime("%Y-%m-%d")

    cibles = cibles.sort_values(
        ["est_dormant", "predicted_churn", "ca_estime_split"],
        ascending=[False, False, False],
    )

    records = (
        cibles[
            [
                "organisation",
                "total_jobs",
                "total_tenders",
                "total_interactions",
                "premiere_activite",
                "derniere_activite",
                "jours_depuis_pub",
                "predicted_churn",
                "rfm_score",
                "segment",
                "priority",
                "action",
                "ca_estime",
                "ca_estime_split",
                "est_dormant",
                "activite_ailleurs",
                "rythme_jours",
                "silence_norme",
                "rythme_depasse",
            ]
        ]
        .rename(
            columns={
                "jours_depuis_pub": "jours_inactivite",
                "predicted_churn": "score_reactivation",
                "priority": "priorite",
            }
        )
        .to_dict(orient="records")
    )

    # Le rythme est inconnu pour les comptes à une seule publication : on le
    # renvoie null plutôt qu'un NaN, qui ferait échouer la sérialisation JSON.
    return _json_safe(_normalise_rythme(records))


def get_dormant_clients(source="realtime"):
    """Grands comptes dormants, selon la définition unique du moteur Python.

    Remplace l'ancienne vue `dormant_clients_priority` (comptes absents du
    snapshot courant) : un grand compte dormant est un compte encore ouvert,
    à forte valeur (RFM >= 9), sans publication depuis au moins 90 jours.
    """

    df = build_client_scores(source)

    if df.empty:
        return []

    dormants = df[df["est_dormant"]].copy()

    for col in ("total_jobs", "total_tenders", "total_interactions"):
        dormants[col] = dormants[col].fillna(0).astype(int)

    dormants = dormants.sort_values(
        ["predicted_churn", "ca_estime_split"],
        ascending=[False, False],
    )

    for colonne in ("premiere_activite", "derniere_activite"):
        dormants[colonne] = (
            pd.to_datetime(dormants[colonne])
            .dt.strftime("%Y-%m-%d")
        )

    records = (
        dormants[
            [
                "organisation",
                "total_jobs",
                "total_tenders",
                "total_interactions",
                "premiere_activite",
                "derniere_activite",
                "jours_depuis_pub",
                "rfm_score",
                "predicted_churn",
                "segment",
                "priority",
                "action",
                "ca_estime",
                "ca_estime_split",
                "est_dormant",
                "rythme_jours",
                "silence_norme",
                "rythme_depasse",
            ]
        ]
        .rename(columns={"priority": "priorite"})
        .to_dict(orient="records")
    )

    return _json_safe(_normalise_rythme(records))


def get_client_scores(source="realtime"):

    df = build_client_scores(source).copy()

    if df.empty:
        return []

    for colonne in ("premiere_activite", "derniere_activite"):
        df[colonne] = (
            pd.to_datetime(df[colonne])
            .dt.strftime("%Y-%m-%d")
        )

    records = (
        df[
            [
                "organisation",
                "total_jobs",
                "total_tenders",
                "total_interactions",
                "premiere_activite",
                "derniere_activite",
                "jours_depuis_pub",
                "recency_score",
                "frequency_score",
                "monetary_score",
                "rfm_score",
                "predicted_churn",
                "segment",
                "priority",
                "action",
                "ca_estime",
                "ca_estime_split",
                "est_dormant",
                "est_perdu",
                "est_ferme",
                "fermeture_candidate",
                "activite_ailleurs",
                "fermeture",
                "rythme_jours",
                "silence_norme",
                "rythme_depasse",
                "source_activite",
            ]
        ]
        .sort_values(
            "rfm_score",
            ascending=False
        )
        .to_dict(orient="records")
    )

    return _json_safe(_normalise_rythme(records))


def _open_clients(df):
    """Portefeuille encore ouvert : on écarte les comptes perdus ou fermés.

    Sans ce filtre, les 491 comptes fermés écrasent les graphiques de
    segmentation et de risque : « À reconquérir » afficherait 503 comptes alors
    que seuls 188 sont réellement actionnables.
    """

    return df[(~df["est_perdu"]) & (~df["est_ferme"])]


def get_segments(source="realtime"):

    df = build_client_scores(source)

    if df.empty:
        return []

    return (
        _open_clients(df)
        .groupby("segment")
        .size()
        .reset_index(name="total")
        .to_dict(orient="records")
    )


def get_risks(source="realtime"):

    df = build_client_scores(source)

    if df.empty:
        return []

    def risk(segment):

        if segment == "VIP":
            return "Faible"

        if segment == "Fidèle":
            return "Moyen"

        return "Élevé"

    df = _open_clients(df)
    df["risk"] = df["segment"].apply(risk)

    return (
        df.groupby("risk")
        .size()
        .reset_index(name="total")
        .to_dict(orient="records")
    )


def get_alerts(source="realtime"):

    df = build_client_scores(source)

    if df.empty:
        return []

    def alert_level(prob):

        if prob >= 80:
            return "Critique"

        if prob >= 60:
            return "Haute"

        if prob >= 30:
            return "Moyenne"

        return "Faible"

    df["alert_level"] = (
        df["predicted_churn"]
        .apply(alert_level)
    )

    # Un grand compte dormant est une alerte critique même si son RFM le classe
    # "Fidèle" : c'est précisément l'angle mort que l'on corrige.
    df.loc[df["est_dormant"], "alert_level"] = "Critique"

    # NOUVEAU : Rupture de rythme — un compte ouvert, silencieux bien au-
    # delà de son propre cycle, mérite une alerte critique indépendamment de
    # sa probabilité de churn calculée. On ne rétrograde jamais (Critique garde
    # le dessus), et on explicite l'action via le champ `action` qui sera
    # ajouté par l'appelant si besoin.
    df.loc[
        df["rythme_depasse"]
        & (~df["est_ferme"])
        & (~df["est_perdu"])
        & (~df["est_dormant"]),
        "alert_level"
    ] = "Critique"

    return (
        df[(~df["est_perdu"]) & (~df["est_ferme"])][
            [
                "organisation",
                "predicted_churn",
                "alert_level",
                "action",
                "rfm_score",
                "jours_depuis_pub",
                "ca_estime_split",
                "est_dormant",
                "rythme_jours",
                "silence_norme",
                "rythme_depasse"
            ]
        ]
        .sort_values(
            ["est_dormant", "predicted_churn", "ca_estime_split"],
            ascending=[False, False, False]
        )
        .to_dict(orient="records")
    )


def get_dormant_key_accounts(source="realtime", limit=20):
    """Grands comptes dormants classés par valeur exposée."""

    df = build_client_scores(source)

    if df.empty:
        return []

    dormant = df[df["est_dormant"]].sort_values(
        "ca_estime_split",
        ascending=False
    )

    if limit is not None:
        dormant = dormant.head(limit)

    dormant = dormant.copy()

    for colonne in ("premiere_activite", "derniere_activite"):
        dormant[colonne] = (
            pd.to_datetime(dormant[colonne])
            .dt.strftime("%Y-%m-%d")
            .fillna("")
        )

    return dormant[COLONNES_DORMANT].to_dict(orient="records")


def get_verification_queue(limit=50, offset=0, sample=None, seed=20261112):
    """Comptes candidats à une vérification humaine (silence ≥ 12 mois).

    La file n'invente aucun état : elle lit `fermeture_candidate`, qui ne
    contient que des comptes encore ouverts. Un compte en sort dès qu'une
    preuve humaine confirme une activité, une fermeture ou une perte. Un compte
    vérifié « rien trouvé » reste dans la file, avec la date de la tentative.
    """

    df = build_client_scores()

    if df.empty:
        return {
            "total": 0,
            "total_ca": 0,
            "suivis": 0,
            "rows": [],
            "limit": limit,
            "offset": offset,
            "has_more": False,
            "sample": sample,
            "seed": seed,
        }

    queue = df[df["fermeture_candidate"]].copy()

    try:
        attempts = pd.read_sql(
            text(
                """
                SELECT lower(trim(organisation)) AS cle,
                       checked_on,
                       source,
                       result
                FROM organisation_verification
                WHERE origin = 'humain'
                  AND review = 'confirme'
                """
            ),
            engine,
        )
    except Exception:
        attempts = pd.DataFrame()

    if not attempts.empty:
        aliases = confirmed_aliases(engine)
        attempts["cle"] = attempts["cle"].map(
            lambda v: canonical_key(str(v), aliases)
        )
        attempts = attempts.dropna(subset=["cle"])
        counts = (
            attempts.groupby("cle").size().rename("tentatives")
        )
        latest = (
            attempts.sort_values("checked_on")
            .groupby("cle")
            .tail(1)
            .set_index("cle")[["checked_on", "source", "result"]]
            .rename(
                columns={
                    "checked_on": "verifie_le",
                    "source": "verifie_source",
                    "result": "verifie_resultat",
                }
            )
        )
        queue = queue.merge(counts, left_on="cle", right_index=True, how="left")
        queue = queue.merge(latest, left_on="cle", right_index=True, how="left")
    else:
        queue["tentatives"] = 0
        for column in ("verifie_le", "verifie_source", "verifie_resultat"):
            queue[column] = None

    queue["tentatives"] = queue["tentatives"].fillna(0).astype(int)

    total = int(len(queue))
    total_ca = float(queue["ca_estime_split"].sum())
    suivis = int((queue["tentatives"] > 0).sum())

    if sample:
        size = max(1, min(int(sample), total))
        queue = queue.sample(n=size, random_state=seed)

    # Les plus gros enjeux d'abord ; un échantillon se lit par ordre alphabétique.
    if sample:
        queue = queue.sort_values("organisation")
    else:
        queue = queue.sort_values("ca_estime_split", ascending=False)

    page = queue.iloc[offset:offset + limit]

    def day(value):
        if value is None or pd.isna(value):
            return None
        return str(value)[:10]

    rows = [
        {
            "organisation": row["organisation"],
            "jours_silence": int(row["jours_depuis_pub"]),
            "derniere_publication": day(row["derniere_activite"]),
            "ca_estime": float(row["ca_estime_split"]),
            "tentatives": int(row["tentatives"]),
            "derniere_verification": (
                {
                    "date": day(row["verifie_le"]),
                    "source": row["verifie_source"],
                    "resultat": row["verifie_resultat"],
                }
                if row["tentatives"] > 0
                else None
            ),
        }
        for _, row in page.iterrows()
    ]

    return {
        "total": total,
        "total_ca": total_ca,
        "suivis": suivis,
        "rows": rows,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(rows) < total,
        "sample": sample,
        "seed": seed,
    }


def get_risk_summary(source="realtime"):
    """Agrégats pour les widgets de pilotage du risque."""

    df = build_client_scores(source)

    if df.empty:
        return {
            "clients_total": 0,
            "ca_total_estime": 0,
            "clients_risque": 0,
            "ca_risque": 0,
            "part_ca_risque": 0.0,
            "clients_dormants": 0,
            "ca_dormant": 0,
            "part_ca_dormant": 0.0,
            "dormants_90_179": 0,
            "dormants_180_plus": 0,
            "clients_perdus": 0,
            "ca_perdu": 0,
            "clients_fermes": 0,
            "ca_ferme": 0,
            "clients_candidats_fermeture": 0,
            "ca_candidat_fermeture": 0,
            "source_activite": source,
            "date_reference": str(_date_reference().date()),
        }

    total_ca = float(df["ca_estime_split"].sum())

    # Un compte fermé n'est ni « à risque » ni une cible : il sort des deux
    # dénominateurs, sinon les 493 comptes silencieux écrasent tout.
    ouverts = df[(~df["est_perdu"]) & (~df["est_ferme"])]
    ca_risque = float(
        ouverts.loc[
            ouverts["rfm_score"] <= 8,
            "ca_estime_split"
        ].sum()
    )
    dormant = df[df["est_dormant"]]
    ca_dormant = float(dormant["ca_estime_split"].sum())
    perdus = df[df["est_perdu"]]
    ca_perdu = float(perdus["ca_estime_split"].sum())
    # Fermetures confirmées (perte documentée ou preuve humaine `ferme`).
    fermes = df[df["est_ferme"]]
    ca_ferme = float(fermes["ca_estime_split"].sum())
    # Comptes encore ouverts, mais silencieux depuis 12 mois : la décision de
    # fermeture revient à un humain, pas au moteur.
    candidats = df[df["fermeture_candidate"]]
    ca_candidat = float(candidats["ca_estime_split"].sum())

    def pct(value, total):
        if total <= 0:
            return 0.0
        return round(100.0 * value / total, 1)

    return {
        "clients_total": int(len(df)),
        "ca_total_estime": int(round(total_ca)),
        "clients_risque": int(
            (ouverts["rfm_score"] <= 8).sum()
        ),
        "ca_risque": int(round(ca_risque)),
        "part_ca_risque": pct(ca_risque, total_ca),
        "clients_dormants": int(len(dormant)),
        "ca_dormant": int(round(ca_dormant)),
        "part_ca_dormant": pct(ca_dormant, total_ca),
        "dormants_90_179": int(
            (dormant["jours_depuis_pub"] < INACTIVITE_PLAFOND_JOURS).sum()
        ),
        "dormants_180_plus": int(
            (dormant["jours_depuis_pub"] >= INACTIVITE_PLAFOND_JOURS).sum()
        ),
        "clients_perdus": int(len(perdus)),
        "ca_perdu": int(round(ca_perdu)),
        "clients_fermes": int(len(fermes)),
        "ca_ferme": int(round(ca_ferme)),
        "clients_candidats_fermeture": int(len(candidats)),
        "ca_candidat_fermeture": int(round(ca_candidat)),
        "source_activite": source,
        "date_reference": str(_date_reference().date()),
    }


def get_structural_losses(source="realtime"):
    """Comptes sortis du pipeline, avec leur valeur historique estimée.

    Deux sources : la perte documentée à la main (`client_loss_history`) et la
    fermeture validée dans les preuves de veille (`organisation_verification`,
    résultat `ferme`). MINUSMA en est le premier cas.
    """

    pertes = pd.read_sql(
        text("""
        SELECT id, organisation, loss_date, reason
        FROM client_loss_history

        UNION ALL

        SELECT -id AS id,
               organisation,
               COALESCE(published_on, checked_on) AS loss_date,
               COALESCE(notes, 'Fermeture confirmée') AS reason
        FROM organisation_verification
        WHERE review = 'confirme' AND result = 'ferme'

        ORDER BY loss_date DESC
        """),
        engine
    )

    if pertes.empty:
        return []

    aliases = confirmed_aliases(engine)
    pertes["cle"] = pertes["organisation"].map(
        lambda v: canonical_key(str(v), aliases)
    )

    # Une organisation peut être à la fois dans l'historique de perte et dans
    # les preuves : on ne l'affiche qu'une fois, avec le motif le plus récent.
    pertes = pertes.dropna(subset=["cle"]).drop_duplicates(
        subset=["cle"], keep="first"
    )

    df = build_client_scores(source)

    valeur = pd.DataFrame({
        "cle": df["cle"],
        "total_interactions": df["total_interactions"],
        "ca_estime_split": df["ca_estime_split"],
    })

    valeur = (
        valeur.groupby("cle", as_index=False)
        .agg(
            total_interactions=("total_interactions", "sum"),
            ca_estime=("ca_estime_split", "sum")
        )
    )

    pertes = pertes.merge(valeur, on="cle", how="left")

    pertes["total_interactions"] = (
        pertes["total_interactions"].fillna(0).astype(int)
    )
    pertes["ca_estime"] = (
        pertes["ca_estime"].fillna(0).astype(int)
    )

    return (
        pertes[
            [
                "id",
                "organisation",
                "loss_date",
                "reason",
                "total_interactions",
                "ca_estime"
            ]
        ]
        .to_dict(orient="records")
    )


# ============================================================================
# Fiche client 360 — source unique de vérité pour la page /clients/:organisation
# ============================================================================


def _date_str(value):
    """Formate une date en ISO courte, sans jamais renvoyer NaT."""

    if value is None or pd.isna(value):
        return ""

    try:
        return pd.Timestamp(value).strftime("%Y-%m-%d")
    except Exception:
        return str(value)


def _fmt_fcfa(value):
    return f"{int(round(float(value))):,}".replace(",", " ") + " FCFA"


def _records(df):
    """DataFrame -> liste de dicts sérialisables en JSON."""

    if df is None or df.empty:
        return []

    out = df.copy()

    for colonne in out.columns:

        if pd.api.types.is_datetime64_any_dtype(out[colonne]):
            out[colonne] = (
                out[colonne]
                .dt.strftime("%Y-%m-%d %H:%M:%S")
                .fillna("")
            )

        elif out[colonne].dtype == object:
            out[colonne] = out[colonne].apply(
                lambda v: v.isoformat() if hasattr(v, "isoformat") else v
            )

    return out.to_dict(orient="records")


def _reason_codes(row):

    raisons = [
        f"Récence : {int(row['jours_depuis_pub'])} jours depuis la dernière publication",
        (
            f"Fréquence : {int(row['total_interactions'])} interactions "
            f"({int(row['total_jobs'])} jobs, {int(row['total_tenders'])} AO)"
        ),
        f"Valeur : {_fmt_fcfa(row['ca_estime_split'])} estimés",
    ]

    if bool(row["est_dormant"]):
        raisons.append(
            "Grand compte dormant : RFM ≥ 9 et inactivité ≥ 90 jours"
        )

    if int(row["jours_depuis_pub"]) >= INACTIVITE_PLAFOND_JOURS:
        raisons.append(
            "Inactivité ≥ 180 jours : risque plafonné à 90"
        )

    if bool(row.get("rythme_depasse", False)):
        rythme = row.get("rythme_jours")
        if pd.notna(rythme):
            raisons.append(
                f"Rythme rompu : {int(row['jours_depuis_pub'])} jours de silence "
                f"pour un cycle habituel de {int(round(float(rythme)))} jours"
            )

    if row["segment"] == "VIP":
        raisons.append("Segment VIP : compte à forte valeur")

    if bool(row["est_perdu"]):
        raisons.append("Compte déclaré perdu : sorti des relances")

    if bool(row["est_ferme"]):
        raisons.append(f"Compte fermé : {row['fermeture']}")

    if bool(row.get("fermeture_candidate", False)):
        raisons.append(
            "Candidat à vérification : silence ≥ 12 mois et aucune activité "
            "trouvée ailleurs — la fermeture reste à confirmer"
        )

    return raisons


def _build_insight(row):

    if bool(row["est_ferme"]):
        constat = (
            f"{row['organisation']} est fermé. "
            f"Motif : {str(row['fermeture']).lower()}."
        )
        cause = (
            f"Dernière publication il y a {int(row['jours_depuis_pub'])} jours ; "
            f"{int(row['total_interactions'])} interactions historiques."
        )
        recommandation = (
            "Ne pas relancer ; conserver la fiche pour référence, "
            "ou vérifier une reprise d'activité."
        )
        confiance = "Élevée"

    elif bool(row["est_perdu"]):
        constat = (
            f"{row['organisation']} est déclaré perdu. "
            f"Le compte totalise {int(row['total_interactions'])} interactions."
        )
        cause = "Une perte a été documentée dans l'historique CRM."
        recommandation = "Ne pas relancer ; conserver la fiche pour référence."
        confiance = "Élevée"

    elif bool(row.get("fermeture_candidate", False)):
        constat = (
            f"{row['organisation']} est sans publication depuis "
            f"{int(row['jours_depuis_pub'])} jours. Le compte pourrait avoir "
            f"fermé, mais aucune preuve ne le confirme."
        )
        cause = (
            "Silence de plus de 12 mois sur Malibaara et aucune activité "
            "retrouvée ailleurs. C'est un signal, pas une fermeture."
        )
        recommandation = (
            "Vérifier le compte avant de conclure (appel, site, registre). "
            "Il reste ouvert et relançable tant qu'un humain n'a pas tranché."
        )
        confiance = "Faible"

    elif bool(row["est_dormant"]):
        constat = (
            f"{row['organisation']} est un grand compte dormant : "
            f"{int(row['total_interactions'])} interactions et "
            f"{int(row['jours_depuis_pub'])} jours de silence."
        )
        cause = (
            "Forte valeur historique mais récence dégradée : "
            "le scoring RFM seul ne le remonte pas comme critique."
        )
        recommandation = row["action"]
        confiance = "Élevée"

    else:
        constat = (
            f"{row['organisation']} est dans le segment {row['segment']} "
            f"avec un indice de churn de {int(row['predicted_churn'])}/100."
        )
        cause = (
            f"Dernière activité il y a {int(row['jours_depuis_pub'])} jours ; "
            f"{int(row['total_interactions'])} interactions historiques."
        )
        recommandation = row["action"]
        confiance = (
            "Élevée"
            if int(row["total_interactions"]) >= 20
            else "Moyenne"
            if int(row["total_interactions"]) >= 5
            else "Faible"
        )

    return {
        "constat": constat,
        "cause": cause,
        "recommandation": recommandation,
        "confiance": confiance,
    }


def _load_client_crm(cle, aliases=None):
    """CRM d'un compte canonique, en incluant les noms bruts aliasés."""

    keys = {cle}
    merged = dict(CONFIRMED_ALIASES)
    merged.update(aliases or {})

    for raw, canonique in merged.items():
        raw_key = normalize_key(raw) or raw
        if canonical_key(canonique, aliases) == cle:
            keys.add(raw_key)

    keys = sorted(key for key in keys if key)

    requetes = {
        "actions": """
            SELECT action_date, channel, result, notes
            FROM client_reactivation_history
            WHERE lower(trim(organisation)) = ANY(:keys)
            ORDER BY action_date DESC
            LIMIT 50
        """,
        "notes": """
            SELECT note_date, auteur, note
            FROM client_notes
            WHERE lower(trim(organisation)) = ANY(:keys)
            ORDER BY note_date DESC
            LIMIT 50
        """,
        "campagnes": """
            SELECT send_date, campaign_name, channel, status, opened, clicked, notes
            FROM client_campaigns
            WHERE lower(trim(organisation)) = ANY(:keys)
            ORDER BY send_date DESC
            LIMIT 50
        """,
        "pertes": """
            SELECT loss_date, reason
            FROM client_loss_history
            WHERE lower(trim(organisation)) = ANY(:keys)

            UNION ALL

            SELECT COALESCE(published_on, checked_on) AS loss_date,
                   COALESCE(notes, 'Fermeture confirmée') AS reason
            FROM organisation_verification
            WHERE lower(trim(organisation)) = ANY(:keys)
              AND review = 'confirme'
              AND result = 'ferme'

            ORDER BY loss_date DESC
            LIMIT 50
        """,
    }

    resultat = {}

    for nom, requete in requetes.items():

        try:
            df = pd.read_sql(
                text(requete),
                engine,
                params={"keys": keys}
            )
            resultat[nom] = _records(df)

        except Exception:
            resultat[nom] = []

    return resultat


def _mots_cles_organisation(nom):
    """Mots significatifs d'un nom d'organisation (sans accents ni suffixes).

    Sert uniquement à rapprocher une URL d'une ligne du moteur quand les
    graphies diffèrent (« Fekola SA » vs « Mine Fekola »). On retire les
    suffixes juridiques et les mots vides pour ne garder que le noyau du nom.
    """

    decompose = unicodedata.normalize("NFKD", str(nom))
    sans_accents = "".join(
        char for char in decompose if not unicodedata.combining(char)
    )
    mots = re.split(r"[^a-z0-9]+", sans_accents.lower())
    suffixes = {"sa", "sarl", "sas", "suarl", "ltd", "limited", "cie", "et"}
    return {mot for mot in mots if len(mot) > 2 and mot not in suffixes}


def _noms_compatibles(demande, candidat):
    """Vrai si les deux jeux de mots sont emboîtés (l'un contient l'autre)."""

    if not demande or not candidat:
        return False

    return demande <= candidat or candidat <= demande


def get_client_360(organisation):
    """Fiche client agrégée : identité, scoring, valeur, relation et CRM.

    La priorité provient de `_score_frame`, c'est-à-dire exactement du même
    moteur que la liste de réactivation et le dashboard.
    """

    df = build_client_scores("realtime")

    if df.empty:
        return None

    aliases = confirmed_aliases(engine)
    cle = canonical_key(organisation, aliases) or str(organisation).strip().lower()

    lignes = df[df["cle"] == cle]

    if lignes.empty:
        lignes = df[df["cle"].str.contains(cle, regex=False)]

    # Repli tolérant : la liste des comptes (volume) et le moteur (valeur)
    # peuvent écrire le même client différemment (« Fekola SA » / « Mine
    # Fekola »). On ne résout que si un seul nom correspond, pour ne jamais
    # fusionner deux entités distinctes.
    if lignes.empty:
        demande = _mots_cles_organisation(organisation)
        if demande:
            compatibles = df[
                df["organisation"].map(
                    lambda nom: _noms_compatibles(
                        demande, _mots_cles_organisation(nom)
                    )
                )
            ]
            if compatibles["organisation"].nunique() == 1:
                lignes = compatibles

    if lignes.empty:
        return None

    # Regroupe les variantes d'orthographe d'une même organisation.
    if len(lignes) > 1:

        principale = (
            lignes
            .sort_values("total_interactions", ascending=False)
            .iloc[0]
        )

        brut = pd.DataFrame([{
            "organisation": principale["organisation"],
            "total_jobs": lignes["total_jobs"].sum(),
            "total_tenders": lignes["total_tenders"].sum(),
            "total_interactions": lignes["total_interactions"].sum(),
            "premiere_activite": lignes["premiere_activite"].min(),
            "derniere_activite": lignes["derniere_activite"].max(),
        }])

        score = _score_frame(brut, "realtime").iloc[0]

    else:
        score = lignes.iloc[0]

    crm = _load_client_crm(score["cle"], aliases)

    actions = crm["actions"]
    derniere_action = actions[0]["action_date"] if actions else ""

    jours_depuis_contact = None

    if derniere_action:
        try:
            jours_depuis_contact = int(
                (
                    _date_reference()
                    - pd.Timestamp(derniere_action).normalize()
                ).days
            )
        except Exception:
            jours_depuis_contact = None

    aujourd_hui = _date_reference()

    touches_90j = 0
    reponses = 0

    for action in actions:

        try:
            date_action = pd.Timestamp(action["action_date"]).normalize()
        except Exception:
            continue

        if (aujourd_hui - date_action).days <= 90:
            touches_90j += 1

        if action.get("result") == "Réponse positive":
            reponses += 1

    taux_reponse = (
        round(100.0 * reponses / len(actions), 1)
        if actions
        else 0.0
    )

    part_ao = (
        round(100.0 * float(score["total_tenders"]) / float(score["total_interactions"]), 1)
        if float(score["total_interactions"]) > 0
        else 0.0
    )

    rang = int(
        (df["ca_estime_split"] > score["ca_estime_split"]).sum() + 1
    )

    variantes = sorted(
        {str(v) for v in lignes["organisation"].tolist()}
    )

    return {
        "identite": {
            "organisation": score["organisation"],
            "variantes": variantes,
            "premiere_activite": _date_str(score["premiere_activite"]),
            "derniere_activite": _date_str(score["derniere_activite"]),
            "jours_inactivite": int(score["jours_depuis_pub"]),
            "source": "realtime",
            "fraicheur": str(_date_reference().date()),
        },
        "scoring": {
            "rfm_score": int(score["rfm_score"]),
            "recency_score": int(score["recency_score"]),
            "frequency_score": int(score["frequency_score"]),
            "monetary_score": int(score["monetary_score"]),
            "segment": score["segment"],
            "predicted_churn": int(score["predicted_churn"]),
            "priority": score["priority"],
            "action": score["action"],
            "est_dormant": bool(score["est_dormant"]),
            "est_perdu": bool(score["est_perdu"]),
            "est_ferme": bool(score["est_ferme"]),
            "fermeture_candidate": bool(score["fermeture_candidate"]),
            "activite_ailleurs": bool(score["activite_ailleurs"]),
            "fermeture": score["fermeture"],
            "rythme_jours": (
                int(round(float(score["rythme_jours"])))
                if pd.notna(score["rythme_jours"])
                else None
            ),
            "silence_norme": round(float(score["silence_norme"]), 1),
            "rythme_depasse": bool(score["rythme_depasse"]),
            "raisons": _reason_codes(score),
        },
        "valeur": {
            "ca_estime": int(score["ca_estime_split"]),
            "part_ao": part_ao,
            "rang_portefeuille": rang,
        },
        "volumes": {
            "total_jobs": int(score["total_jobs"]),
            "total_tenders": int(score["total_tenders"]),
            "total_interactions": int(score["total_interactions"]),
        },
        "relation": {
            "derniere_action": derniere_action,
            "jours_depuis_contact": jours_depuis_contact,
            "touches_90j": touches_90j,
            "taux_reponse": taux_reponse,
            "prochaine_action": None,
            "proprietaire": None,
            # Statut commercial lisible, dérivé des mêmes règles que la
            # priorité et les raisons. Un compte silencieux n'est pas « actif » :
            # il est à vérifier (silence ≥ 12 mois, fermeture non confirmée),
            # dormant (forte valeur), à relancer (rythme rompu ou inactivité
            # prolongée), perdu ou fermé. L'ordre traduit la hiérarchie :
            # fermé > perdu > à vérifier > dormant > à relancer > actif.
            "statut": (
                "Fermé"
                if bool(score["est_ferme"])
                else "Perdu"
                if bool(score["est_perdu"])
                else "À vérifier"
                if bool(score["fermeture_candidate"])
                else "Dormant"
                if bool(score["est_dormant"])
                else "À relancer"
                if (
                    bool(score["rythme_depasse"])
                    or int(score["jours_depuis_pub"]) >= 90
                )
                else "Actif"
            ),
        },
        "crm": crm,
        "insight": _build_insight(score),
    }
