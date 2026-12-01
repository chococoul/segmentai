from client_score import build_client_scores


def predict_clients():

    df = build_client_scores()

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
