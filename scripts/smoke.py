import os

import httpx

token = os.environ["SENTINEL_API_TOKEN"]
with httpx.Client(base_url="http://127.0.0.1:8000", headers={"Authorization": f"Bearer {token}"}) as client:
    for path in ("/health", "/v1/report", "/v1/alerts", "/metrics"):
        client.get(path).raise_for_status()
    assert set(client.get("/v1/report").json()["models"]) == {"isolation_forest", "xgboost"}
    graph = client.get("/v1/relationships")
    graph.raise_for_status()
    assert graph.json()["items"]
    response = client.post("/v1/score", json={
        "event_id": "smoke", "timestamp": "2026-01-01T12:00:00Z", "kind": "auth",
        "user_id": "smoke", "device_id": "smoke", "source_ip": "192.0.2.1",
        "bytes_out": 0, "outcome": "failure",
    })
    response.raise_for_status()
    assert 0 <= response.json()["suspicious_probability"] <= 1

