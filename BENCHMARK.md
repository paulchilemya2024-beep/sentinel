# Verification and benchmark

The Windows workspace passed four dependency-free tests for synthetic generation, replay, failed evaluation recovery, and batch ID validation. Python compilation and Docker Compose configuration validation passed. The Docker engine did not provide its Linux API socket in this environment and the npm registry DNS lookup failed. The dependency-backed suite, full Compose workflow, dashboard build, and Kubernetes deployment have not been verified here.

Five Windows 11 / Python 3.14.3 trials each generated and JSON-serialized 5,000 events in memory. Times were 61.97, 69.34, 60.77, 60.84 and 59.87 ms. The median was **60.84 ms** (**82,182 events per second** at that median). The payload was 1,077,214 bytes.

Run `py -B benchmark_generator.py` to reproduce. These numbers cover generation and in-memory serialization. Run the Compose instructions to produce measured pipeline durations and holdout metrics in `runs/<batch>/report.json`. Run `docker compose exec api python scripts/benchmark_api.py` for a measured, sequential HTTP latency baseline within the API container.

