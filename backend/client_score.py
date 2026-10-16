import pandas as pd
from sqlalchemy import text
from app.database import engine

PRIX_OFFRE_TTC = 64900


def load_client_interactions():

    query = """
    SELECT *
    FROM client_interactions
    """

    return pd.read_sql(
        text(query),
        engine
    )


def segment_client(score):

    if score >= 13:
        return "VIP"

    if score >= 9:
        return "Actif"

    if score >= 5:
        return "À risque"

    return "Churn probable"


def action_client(segment, probability):

    if probability >= 80:
        return "Appel immédiat"

    if probability >= 60:
        return "Relance commerciale"

    if segment == "VIP":
        return "Programme VIP"

    if segment == "Actif":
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


def churn_probability(score):

    if score >= 13:
        return 5

    if score >= 9:
        return 25

    if score >= 5:
        return 70

    return 90


def build_client_scores():

    clients = load_client_interactions()

    if clients.empty:
        return pd.DataFrame()

    today = pd.Timestamp.today()

    clients["derniere_activite"] = pd.to_datetime(
        clients["derniere_activite"]
    )

    clients["jours_depuis_pub"] = (
        today - clients["derniere_activite"]
    ).dt.days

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

    clients["ca_estime"] = (
        clients["total_interactions"]
        * PRIX_OFFRE_TTC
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

    # =====================
    # RFM
    # =====================

    clients["rfm_score"] = (
        clients["recency_score"]
        + clients["frequency_score"]
        + clients["monetary_score"]
    )

    clients["predicted_churn"] = (
        clients["rfm_score"]
        .apply(churn_probability)
    )

    clients["segment"] = (
        clients["rfm_score"]
        .apply(segment_client)
    )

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

    return clients

def get_recommendations():

    df = build_client_scores()

    return (
        df[
            [
                "organisation",
                "rfm_score",
                "predicted_churn",
                "segment",
                "priority",
                "action"
            ]
        ]
        .sort_values(
            "predicted_churn",
            ascending=False
        )
        .to_dict(orient="records")
    )

def get_client_scores():

    df = build_client_scores()

    return (
        df[
            [
                "organisation",
                "total_interactions",
                "jours_depuis_pub",
                "rfm_score",
                "segment",
                "priority",
                "action"
            ]
        ]
        .sort_values(
            "rfm_score",
            ascending=False
        )
        .to_dict(orient="records")
    )

def get_segments():

    df = build_client_scores()

    return (
        df.groupby("segment")
        .size()
        .reset_index(name="total")
        .to_dict(orient="records")
    )

def get_risks():

    df = build_client_scores()

    def risk(segment):

        if segment == "VIP":
            return "Faible"

        if segment == "Actif":
            return "Moyen"

        return "Élevé"

    df["risk"] = df["segment"].apply(risk)

    return (
        df.groupby("risk")
        .size()
        .reset_index(name="total")
        .to_dict(orient="records")
    )

def get_alerts():

    df = build_client_scores()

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

    return (
        df[
            [
                "organisation",
                "predicted_churn",
                "alert_level",
                "action"
            ]
        ]
        .sort_values(
            "predicted_churn",
            ascending=False
        )
        .to_dict(orient="records")
    )