# Sentinel

Sentinel is a local-first security analytics portfolio project. It processes synthetic authentication and network logs, compares two detectors on future events, and shows alerts and shared-IP relationships in a browser.

```mermaid
flowchart LR
    A["Synthetic logs"] --> B["Spark ETL"]
    B --> C["Delta Lake"]
    C --> D["Train and evaluate"]
    D --> E["Versioned batch"]
    A --> G["Neo4j"]
    E --> F["FastAPI"]
    G --> F
    F --> H["React dashboard"]
```

Airflow runs ingestion, transformation, training, evaluation, graph loading, and publication as separate stages. Spark uses two local threads. Both models train on the CPU. The GTX 1650 is optional.

## Run on Windows

Use Docker Desktop in Linux containers mode, Docker Compose v2, and PowerShell. Internet access is required for image builds and the first Spark run. Run the pipeline before starting the UI. Starting Airflow alongside the API, Neo4j, and Spark uses more memory, so begin with the Compose demo below.

From the project root, create local credentials once. Keep the generated `.env` for subsequent runs because Neo4j stores its credentials in the persistent graph volume.

```powershell
$sentinelToken = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$sentinelGraphPassword = [guid]::NewGuid().ToString('N')
@("SENTINEL_API_TOKEN=$sentinelToken", "NEO4J_PASSWORD=$sentinelGraphPassword") | Set-Content -Encoding ascii .env
docker compose build pipeline dashboard
docker compose run --rm pipeline python -m sentinel.batch all
docker compose up -d --wait neo4j
docker compose run --rm pipeline python -m sentinel.batch graph
docker compose up -d api dashboard
```

Open [the dashboard](http://localhost:8080) and enter the token from `.env`. The dashboard proxies same-origin API calls. [Swagger UI](http://localhost:8000/docs) shows the scoring and reporting APIs. The score response contains both detector outputs. The persisted alerts come from the held-out batch, and the relationships come from authentication events across that batch.

Run tests and benchmark the API with the same images.

```powershell
docker compose run --rm pipeline python -m pytest -q
docker compose exec api python scripts/smoke.py
docker compose exec api python scripts/benchmark_api.py
```

Without Docker or external dependencies, the generator and storage/replay tests run directly on Windows.

```powershell
py -B -m unittest discover -s tests -p "test_synthetic.py"
py -B -m unittest discover -s tests -p "test_batch_offline.py"
py -B benchmark_generator.py
```

## Schedule with Airflow

Build the pipeline image first with the Compose demo command. Start Airflow and get the generated admin password from the container.

```powershell
docker compose --profile orchestration build airflow
docker compose --profile orchestration up -d airflow
docker compose exec airflow cat /opt/airflow/standalone_admin_password.txt
```

At [the Airflow UI](http://localhost:8081), sign in as `admin`, unpause `sentinel_security_analytics`, and trigger it. It is configured to run daily with two retries per task, one active DAG run, and no catch-up. The graph stage publishes only after a successful load. After a new run publishes, `docker compose restart api` loads the selected version on startup. Inspect task history and logs for retries and failures.

Stable logical batches reuse completed outputs. Identical rows collapse inside a batch and conflicting event IDs fail validation. A per-batch filesystem lock serializes CLI writers. Attempts create new temporary outputs and publish only completed stages. Neo4j uses constraint-backed MERGE so retrying graph writes does not duplicate nodes or edges. Use a new batch ID to change the seed, data size, or model code. To replay graph writes into a fresh Neo4j volume, use a new batch ID. The local lock and latest pointer are scoped to one shared filesystem; cross-batch deduplication and distributed writer coordination would need a persistent event key and transaction strategy.

## Local Kubernetes

The optional manifests deploy the dashboard and API with a training init container. This deployment uses local images and an ephemeral demo artifact volume. The full Airflow and Neo4j demo runs through Compose. On a single-node Docker Desktop cluster that can see your Docker images, run the following after building the API image and setting the token above.

```powershell
docker build -t sentinel-dashboard:local dashboard
kubectl create namespace sentinel
kubectl -n sentinel create secret generic sentinel-local --from-literal="SENTINEL_API_TOKEN=$sentinelToken"
kubectl -n sentinel apply -f k8s/local.yaml
kubectl -n sentinel rollout status deployment/sentinel-api --timeout=15m
kubectl -n sentinel port-forward service/sentinel-dashboard 8080:80
```

Stop the Compose dashboard before forwarding the same local port. Clusters with a separate image store need the two images imported first. The initial training job needs Maven access.

## Repository map

| Path | Responsibility |
| --- | --- |
| `sentinel/synthetic.py`, `etl.py`, `events.py` | Seeded events, Spark/Delta quality and features, matching online feature contract |
| `sentinel/batch.py`, `storage.py` | Staged jobs, checkpoints, bounded driver collection, atomic publication |
| `sentinel/model.py`, `metrics.py` | Isolation Forest, chronological split, thresholds, holdout metrics and feature drift |
| `sentinel/graph.py`, `api.py` | Neo4j import and shared-IP query, authenticated scoring and reporting |
| `dashboard/`, `airflow/`, `k8s/` | React/TypeScript, scheduled DAG, local deployment |
| `tests/`, `scripts/`, `.github/workflows/` | Automated tests, smoke checks and CI |

## Interview notes

- **Why both models?** Isolation Forest trains without labels and ranks unusual events. XGBoost trains on labeled examples. Both use the earliest 60% for training, the next 20% to set independent alert thresholds, and the same newest 20% for evaluation. The validation alert fraction is nominal and tied scores can yield fewer alerts. The report uses average precision as its PR-AUC summary.
- **Where do Spark and Delta help?** Spark validates and transforms the logs, and Delta persists typed features with a transaction log. Training collects the bounded matrix to one process. To scale, move Delta to shared object storage, keep large feature calculations on executors, and sample or distribute model training.
- **What does the graph add?** The same IP can connect failed authentications for several distinct users and devices. The rule is a triage signal. A shared gateway or NAT can also produce these relationships.
- **What can you monitor?** Authenticated `/metrics` exposes HTTP request counts and latency histograms. Each report records stage timings, events per second, confusion counts, and feature Population Stability Index between training and holdout. Airflow records task outcomes. PSI measures changes in the features and requires labels later to measure actual degradation in quality. See BENCHMARK.md for run status.
- **What remains for a shared deployment?** Use TLS, individual identities and managed secrets, durable artifact and alert storage, an external metrics collector, and measured load limits. Only load trusted Joblib artifacts. The included API token and service credentials are intended for a loopback-bound demo.

## Put it on GitHub

Create an empty repository, then run these commands from the extracted project root. The included ignore rules exclude local secrets and generated runs.

```powershell
git init -b main
git add .
git diff --cached --stat
git commit -m "Build Sentinel security analytics MVP"
git remote add origin https://github.com/YOUR-USERNAME/sentinel.git
git push -u origin main
```

Check the **Actions** tab for the integration workflow. It builds the images, runs the Python suite and batch, loads Neo4j, smoke-tests the API and dashboard proxy, and checks that Airflow can discover the DAG.

## Next steps

After the first green run, add historical per-user and per-IP activity features using only prior events. Compare performance across multiple rolling holdouts, then move the pipeline to shared storage and separately benchmark throughput, processing lag and API latency.

