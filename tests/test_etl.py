import json

import pytest

from sentinel.etl import spark_session, transform
from sentinel.events import FEATURES, Event, feature_vector
from sentinel.synthetic import synthetic_events


def test_etl_delta_round_trip_deduplicates_and_matches_serving_features(tmp_path):
    event = next(synthetic_events(1))
    event["timestamp"] = "2026-01-01T23:00:00-05:00"
    source = tmp_path / "input.jsonl"
    source.write_text((json.dumps(event) + "\n") * 2, encoding="utf-8")
    spark = spark_session()
    try:
        destination = str(tmp_path / "events_delta")
        transform(spark, source).write.format("delta").save(destination)
        rows = spark.read.format("delta").load(destination).select(*FEATURES).collect()
        assert len(rows) == 1
        assert list(rows[0]) == feature_vector(Event.model_validate(
            {name: value for name, value in event.items() if name != "label"}
        ))
        conflict = {**event, "bytes_out": event["bytes_out"] + 1}
        source.write_text(json.dumps(event) + "\n" + json.dumps(conflict), encoding="utf-8")
        with pytest.raises(ValueError, match="Conflicting"):
            transform(spark, source)
    finally:
        spark.stop()

