import random
from datetime import datetime, timedelta, timezone

def synthetic_events(count, seed=42):
    rng = random.Random(seed)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for index in range(count):
        suspicious = rng.random() < 0.06
        auth = rng.random() < 0.55
        user = rng.randrange(100)
        unusual = rng.random() < (0.72 if suspicious else 0.08)
        if auth:
            outcome = "failure" if unusual else "success"
            volume = 0
        else:
            outcome = "blocked" if unusual else "allowed"
            volume = rng.randint(50000, 800000) if unusual else rng.randint(20, 55000)
        yield {
            "event_id": f"evt-{index:08d}",
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "user_id": f"user-{user}",
            "device_id": f"device-{user}",
            "source_ip": f"192.0.2.{rng.randint(1, 254)}",
            "kind": "auth" if auth else "network",
            "outcome": outcome,
            "bytes_out": volume,
            "label": int(suspicious),
        }

