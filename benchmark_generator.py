import json
import platform
from statistics import median
from time import perf_counter

from sentinel.synthetic import synthetic_events


def main():
    count = 5000
    samples = []
    for _ in range(5):
        start = perf_counter()
        payload = "\n".join(json.dumps(event) for event in synthetic_events(count))
        samples.append(perf_counter() - start)
    print(json.dumps({
        "scope": "Synthetic generation and in-memory JSON serialization",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "events_per_trial": count,
        "serialized_bytes": len(payload.encode("utf-8")),
        "seconds_by_trial": samples,
        "median_seconds": median(samples),
        "events_per_second_at_median": count / median(samples),
    }, indent=2))


if __name__ == "__main__":
    main()

