from sklearn.ensemble import RandomForestRegressor


def train_model(X,y):
    # Training data
    # [rating, review_count, experience, distance, hourly_fee]

    X = [
        [5.0, 50, 8, 1, 400],
        [4.8, 40, 6, 2, 450],
        [4.0, 10, 3, 4, 500],
        [3.5, 5, 2, 5, 600],
        [4.9, 80, 10, 1, 350],
    ]

    y = [95, 90, 65, 45, 98]

    model = RandomForestRegressor(
        n_estimators=100,
        random_state=42
    )

    model.fit(X, y)

    return model


def predict_tutor_score(
    model,
    rating,
    review_count,
    experience,
    distance,
    hourly_fee
):

    prediction = model.predict([[
        rating,
        review_count,
        experience,
        distance,
        hourly_fee
    ]])

    return round(float(prediction[0]), 2)