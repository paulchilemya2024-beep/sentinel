from sentinel.model import evaluate


def population_stability_index(reference, observed):
    if len(reference) != len(observed) or not sum(reference) or not sum(observed):
        raise ValueError("Both samples need nonempty, aligned histograms")
    from math import log

    smoothing = 0.5
    expected_total = sum(reference) + smoothing * len(reference)
    actual_total = sum(observed) + smoothing * len(observed)
    expected = [(count + smoothing) / expected_total for count in reference]
    actual = [(count + smoothing) / actual_total for count in observed]
    return sum((q - p) * log(q / p) for p, q in zip(expected, actual, strict=True))


def summarize(data):
    predictions = data["predictions"]
    thresholds = data["thresholds"]
    labels = [row["label"] for row in predictions]
    score_names = {"isolation_forest": "anomaly_score", "xgboost": "suspicious_probability"}
    performance = {
        name: evaluate(labels, [row[key] for row in predictions], thresholds[name])
        for name, key in score_names.items()
    }
    alerts = []
    for row in predictions:
        triggered = [name for name, key in score_names.items() if row[key] > thresholds[name]]
        if triggered:
            alerts.append({**{key: value for key, value in row.items() if key != "label"}, "models": triggered})
    report = {
        "rows": data["rows"],
        "thresholds": thresholds,
        "first_validation_timestamp_utc": data["first_validation_timestamp_utc"],
        "first_test_timestamp_utc": data["first_test_timestamp_utc"],
        "models": performance,
        "feature_drift_psi": {
            name: population_stability_index(counts, data["test_bins"][name])
            for name, counts in data["train_bins"].items()
        },
    }
    return report, alerts

