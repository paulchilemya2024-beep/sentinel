import pytest

from sentinel.metrics import population_stability_index, summarize


def test_drift_is_zero_for_equal_distributions_and_increases_for_shift():
    assert population_stability_index([10, 10], [10, 10]) == pytest.approx(0)
    assert population_stability_index([10, 10], [20, 0]) > 0


def test_report_uses_shared_holdout_and_redacts_labels_from_alerts():
    rows = [
        {"event_id": "first", "label": 0, "anomaly_score": 0.2, "suspicious_probability": 0.8},
        {"event_id": "second", "label": 1, "anomaly_score": 0.8, "suspicious_probability": 0.2},
    ]
    report, alerts = summarize({
        "predictions": rows, "rows": {"test": 2},
        "thresholds": {"isolation_forest": 0.5, "xgboost": 0.5},
        "first_validation_timestamp_utc": "2026-01-01T12:00:00+00:00",
        "first_test_timestamp_utc": "2026-01-01T18:00:00+00:00",
        "train_bins": {"example": [10, 10]}, "test_bins": {"example": [1, 1]},
    })
    assert report["models"]["isolation_forest"]["recall"] == 1
    assert report["models"]["xgboost"]["false_positive_rate"] == 1
    assert [row["models"] for row in alerts] == [["xgboost"], ["isolation_forest"]]
    assert all("label" not in row for row in alerts)

