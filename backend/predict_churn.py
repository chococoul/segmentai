from client_score import build_client_scores


def predict_clients():

    df = build_client_scores()

    print(
        df[
            [
                "organisation",
                "recency_score",
                "frequency_score",
                "monetary_score",
                "rfm_score",
                "predicted_churn"
            ]
        ]
        .sort_values(
            "predicted_churn",
            ascending=False
        )
    )

    print(
        df["predicted_churn"]
        .value_counts()
    )

    return df


if __name__ == "__main__":

    result = predict_clients()

    print(
        result[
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
    )
