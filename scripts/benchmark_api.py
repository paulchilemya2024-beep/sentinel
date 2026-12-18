import argparse
import json
import os
from statistics import median, quantiles
from time import perf_counter

import httpx

parser = argparse.ArgumentParser()
parser.add_argument("--url", default="http://127.0.0.1:8000")
parser.add_argument("--requests", type=int, default=200)
args = parser.parse_args()
if args.requests < 20:
    parser.error("--requests must be at least 20")

event = {
    "event_id": "benchmark", "timestamp": "2026-01-01T12:00:00Z", "kind": "auth",
    "user_id": "benchmark", "device_id": "benchmark", "source_ip": "192.0.2.1",
    "bytes_out": 0, "outcome": "failure",
}
headers = {"Authorization": "Bearer " + os.environ["SENTINEL_API_TOKEN"]}
samples = []
with httpx.Client(base_url=args.url, headers=headers) as client:
    for _ in range(10):
        client.post("/v1/score", json=event).raise_for_status()
    for _ in range(args.requests):
        start = perf_counter()
        client.post("/v1/score", json=event).raise_for_status()
        samples.append(perf_counter() - start)

print(json.dumps({
    "scope": "Sequential HTTP scoring after 10 warmups",
    "requests": len(samples),
    "p50_ms": 1000 * median(samples),
    "p95_ms": 1000 * quantiles(samples, n=100, method="inclusive")[94],
    "requests_per_second": len(samples) / sum(samples),
}, indent=2))

