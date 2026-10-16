import pandas as pd

from client_score import build_client_scores


def build_training_dataset():

    df = build_client_scores()

    # Variable cible (simulation initiale)
    df["churn"] = (
        df["churn_probability"] >= 60
    ).astype(int)

    dataset = df[
        [
            "recency_score",
            "frequency_score",
            "monetary_score",
            "rfm_score",
            "churn"
        ]
    ]

    return dataset


if __name__ == "__main__":

    dataset = build_training_dataset()

    print(dataset.head())

    dataset.to_csv(
        "training_dataset.csv",
        index=False
    )

    print(
        f"{len(dataset)} lignes sauvegardées ✅"
    )