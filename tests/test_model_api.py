from datetime import datetime, timedelta, timezone

import joblib
import pytest
from fastapi.testclient import TestClient

from sentinel.api import create_app
from sentinel.events import FEATURES
from sentinel.model import chronological_split, evaluate, fit, validation_threshold
from sentinel.synthetic import synthetic_events


def test_split_keeps_identical_timestamps_together():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = [{"timestamp": start + timedelta(minutes=i // 2)} for i in range(22)]
    train, validation, test = chronological_split(rows[::-1])
    assert train[-1]["timestamp"] < validation[0]["timestamp"]
    assert validation[-1]["timestamp"] < test[0]["timestamp"]
    assert len(train) + len(validation) + len(test) == len(rows)


def test_evaluation_uses_a_strict_threshold():
    assert validation_threshold([0.1, 0.2, 0.3, 0.4], 0.25) == 0.3
    metrics = evaluate([0, 0, 1, 1], [0.1, 0.4, 0.3, 0.9], 0.3)
    assert metrics["false_positive_rate"] == 0.5
    assert metrics["recall"] == 0.5
    assert metrics["precision"] == 0.5


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = tmp_path / "model.joblib"
    model = fit([[0, 0, 0, 12], [1, 0, 0, 13], [0, 0, 25, 14]], seed=42)
    joblib.dump({"model": model, "version": "test", "threshold": 0.5, "features": FEATURES}, path)
    monkeypatch.setenv("SENTINEL_API_TOKEN", "a" * 32)
    monkeypatch.setenv("SENTINEL_MODEL", str(path))
    with TestClient(create_app()) as test_client:
        yield test_client


def test_score_authentication_validation_and_response(client):
    event = next(synthetic_events(1))
    event.pop("label")
    assert client.post("/v1/score", json=event).status_code == 401
    assert client.post("/v1/score", json=event, headers={"Authorization": "Bearer wrong"}).status_code == 401
    headers = {"Authorization": "Bearer " + "a" * 32}
    assert client.post("/v1/score", json={**event, "bytes_out": -1}, headers=headers).status_code == 422
    wrong_outcome = "allowed" if event["kind"] == "auth" else "success"
    assert client.post("/v1/score", json={**event, "outcome": wrong_outcome}, headers=headers).status_code == 422
    response = client.post("/v1/score", json=event, headers=headers)
    assert response.status_code == 200
    result = response.json()
    assert result["event_id"] == event["event_id"]
    assert result["model_version"] == "test"
    assert result["alert"] == (result["anomaly_score"] > result["threshold"])

