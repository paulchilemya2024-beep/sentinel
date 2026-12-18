import os
import secrets
from pathlib import Path
from time import perf_counter
from contextlib import asynccontextmanager

import joblib
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from prometheus_client import CollectorRegistry, Counter, Histogram, CONTENT_TYPE_LATEST, generate_latest

from sentinel.events import FEATURES, Event, feature_vector
from sentinel.storage import latest, read_json
from sentinel.model import anomaly_scores


def create_app():
    @asynccontextmanager
    async def lifespan(app):
        token = os.environ["SENTINEL_API_TOKEN"]
        if len(token) < 32:
            raise RuntimeError("SENTINEL_API_TOKEN must be at least 32 characters")
        model_path = os.environ.get("SENTINEL_MODEL")
        path = Path(model_path) if model_path else latest(Path("runs")) / "model.joblib"
        artifact = joblib.load(path)
        app.state.run_folder = path.parent
        if artifact["features"] != FEATURES:
            raise RuntimeError("Model features do not match the API feature contract")
        app.state.token = token.encode()
        app.state.artifact = artifact
        yield

    app = FastAPI(title="Sentinel", lifespan=lifespan)
    bearer = HTTPBearer(auto_error=False)
    registry = CollectorRegistry()
    latency = Histogram("sentinel_http_request_seconds", "Request latency", ["route"], registry=registry)
    requests = Counter("sentinel_http_requests", "Completed requests", ["route", "status"], registry=registry)

    @app.middleware("http")
    async def measure(request, call_next):
        started = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = getattr(request.scope.get("route"), "path", "unmatched")
            latency.labels(route).observe(perf_counter() - started)
            requests.labels(route, str(status)).inc()

    def authenticate(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        if credentials is None or not secrets.compare_digest(
            credentials.credentials.encode(), app.state.token
        ):
            raise HTTPException(401, "Invalid bearer token", headers={"WWW-Authenticate": "Bearer"})

    @app.get("/health")
    def health():
        return {"status": "ready"}

    @app.post("/v1/score", dependencies=[Depends(authenticate)])
    def score(event: Event):
        if not Event.valid_outcome(event):
            raise HTTPException(422, "Outcome is incompatible with the event kind")
        artifact = app.state.artifact
        value = float(anomaly_scores(artifact["model"], [feature_vector(event)])[0])
        result = {
            "event_id": event.event_id,
            "anomaly_score": value,
            "threshold": artifact["threshold"],
            "alert": value > artifact["threshold"],
            "model_version": artifact["version"],
        }

        if "classifier" in artifact:
            import numpy as np

            probability = float(artifact["classifier"].predict_proba(
                np.asarray([feature_vector(event)])
            )[0, 1])
            result.update(
                suspicious_probability=probability,
                classifier_threshold=artifact["classifier_threshold"],
                classifier_alert=probability > artifact["classifier_threshold"],
            )
        return result

    def batch_file(filename):
        path = app.state.run_folder / filename
        if not path.is_file():
            raise HTTPException(404, "This artifact has no batch results")
        return read_json(path)

    @app.get("/v1/report", dependencies=[Depends(authenticate)])
    def report():
        return batch_file("report.json")

    @app.get("/v1/alerts", dependencies=[Depends(authenticate)])
    def alerts(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
        rows = batch_file("alerts.json")
        return {"total": len(rows), "items": rows[offset:offset + limit]}

    @app.get("/v1/relationships", dependencies=[Depends(authenticate)])
    def relationships():
        from neo4j.exceptions import Neo4jError, ServiceUnavailable, SessionExpired
        from sentinel.graph import suspicious_relationships

        if not os.getenv("NEO4J_URI") or not os.getenv("NEO4J_PASSWORD"):
            raise HTTPException(503, "Graph service is not configured")
        try:
            return {"items": suspicious_relationships(app.state.artifact["version"])}
        except (Neo4jError, ServiceUnavailable, SessionExpired) as error:
            raise HTTPException(503, "Graph service is unavailable") from error

    @app.get("/metrics", dependencies=[Depends(authenticate)])
    def metrics():
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    return app

