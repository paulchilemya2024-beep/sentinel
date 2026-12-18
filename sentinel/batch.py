import argparse
import json
import os
from datetime import timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from sentinel.storage import batch_name, read_json, write_json
from sentinel.synthetic import synthetic_events

STEPS = ("ingest", "transform", "train", "evaluate", "graph", "publish")


def ingest(folder, count, seed):
    if not 500 <= count <= 100000:
        raise ValueError("Choose 500 to 100,000 events")
    settings = {"count": count, "seed": seed}
    manifest = folder / "input.json"
    if manifest.exists():
        if read_json(manifest) != settings:
            raise ValueError("Batch ID already belongs to different inputs")
        return {"input_events": count}
    source = folder / "events.jsonl"
    temp = folder / f".input-{uuid4().hex}"
    with temp.open("w", encoding="utf-8") as stream:
        for event in synthetic_events(count, seed):
            stream.write(json.dumps(event) + "\n")
    os.replace(temp, source)
    write_json(manifest, settings)
    return {"input_events": count}


def transform_batch(folder):
    from sentinel.etl import spark_session, transform

    spark = spark_session()
    target = folder / "events_delta"
    temporary = folder / f".delta-{uuid4().hex}"
    try:
        transform(spark, folder / "events.jsonl").write.format("delta").save(str(temporary))
        if not target.exists():
            temporary.rename(target)
    finally:
        spark.stop()
    return {}


def read_features(folder):
    from sentinel.etl import spark_session
    from sentinel.events import FEATURES

    spark = spark_session()
    try:
        rows = spark.read.format("delta").load(str(folder / "events_delta")).select(
            "timestamp", "label", "event_id", "user_id", "device_id", "source_ip", *FEATURES
        ).collect()
        return [row.asDict() for row in rows]
    finally:
        spark.stop()


def train_batch(folder):
    import joblib
    import numpy as np
    import sklearn
    import xgboost
    from xgboost import XGBClassifier

    from sentinel.events import FEATURES
    from sentinel.model import anomaly_scores, chronological_split, fit, validation_threshold

    def vectors(rows):
        return np.asarray([[row[name] for name in FEATURES] for row in rows])

    rows = read_features(folder)
    train, validation, test = chronological_split(rows)
    seed = read_json(folder / "input.json")["seed"]
    labels = np.asarray([row["label"] for row in train])
    if set(labels) != {0, 1}:
        raise ValueError("Training needs examples from both classes")
    isolation = fit(vectors(train), seed)
    classifier = XGBClassifier(
        n_estimators=100, max_depth=3, n_jobs=1, random_state=seed,
        tree_method="hist", eval_metric="logloss", device="cpu",
    )
    classifier.fit(vectors(train), labels)
    valid_vectors = vectors(validation)
    artifact = {
        "model": isolation,
        "classifier": classifier,
        "threshold": validation_threshold(anomaly_scores(isolation, valid_vectors)),
        "classifier_threshold": validation_threshold(classifier.predict_proba(valid_vectors)[:, 1]),
        "version": folder.name,
        "features": FEATURES,
        "dependencies": {"scikit_learn": sklearn.__version__, "xgboost": xgboost.__version__},
    }
    temporary = folder / f".model-{uuid4().hex}"
    joblib.dump(artifact, temporary)
    os.replace(temporary, folder / "model.joblib")

    # Both models score the same newest rows, with thresholds fixed on validation.
    test_vectors = vectors(test)
    scores = anomaly_scores(isolation, test_vectors)
    probabilities = classifier.predict_proba(test_vectors)[:, 1]
    predictions = []
    train_vectors = vectors(train)
    train_bins = []
    test_bins = []
    for index, name in enumerate(FEATURES):
        cuts = np.unique(np.quantile(train_vectors[:, index], [0.25, 0.5, 0.75]))
        # Use half-integer boundaries for integer features, including binary flags.
        cuts = np.unique(np.floor(cuts) + 0.5)
        edges = [-np.inf, *cuts, np.inf]
        train_bins.append(np.histogram(train_vectors[:, index], bins=edges)[0].tolist())
        test_bins.append(np.histogram(test_vectors[:, index], bins=edges)[0].tolist())
    for row, score, probability in zip(test, scores, probabilities, strict=True):
        predictions.append({
            "event_id": row["event_id"], "label": row["label"], "user_id": row["user_id"],
            "device_id": row["device_id"], "source_ip": row["source_ip"],
            "timestamp": row["timestamp"].replace(tzinfo=timezone.utc).isoformat(),
            "anomaly_score": float(score), "suspicious_probability": float(probability),
        })
    write_json(folder / "predictions.json", {
        "rows": {"train": len(train), "validation": len(validation), "test": len(test)},
        "thresholds": {"isolation_forest": artifact["threshold"], "xgboost": artifact["classifier_threshold"]},
        "first_validation_timestamp_utc": validation[0]["timestamp"].replace(tzinfo=timezone.utc).isoformat(),
        "first_test_timestamp_utc": predictions[0]["timestamp"],
        "train_bins": dict(zip(FEATURES, train_bins, strict=True)),
        "test_bins": dict(zip(FEATURES, test_bins, strict=True)),
        "predictions": predictions,
    })
    return {}


def evaluate_batch(folder):
    from sentinel.metrics import summarize

    predictions = read_json(folder / "predictions.json")
    report, alerts = summarize(predictions)
    report["model_version"] = folder.name
    report["input"] = read_json(folder / "input.json")
    report["stages"] = {
        step: read_json(folder / f"{step}.done.json") for step in ("ingest", "transform", "train")
    }
    report["pipeline_events_per_second"] = (
        report["stages"]["ingest"]["input_events"]
        / sum(stage["seconds"] for stage in report["stages"].values())
    )
    write_json(folder / "report.json", report)
    write_json(folder / "alerts.json", alerts)
    return {"alerts": len(alerts)}


def run_step(root, batch, step, count, seed):
    batch_name(batch)
    root = root.resolve()
    folder = root / batch
    folder.mkdir(parents=True, exist_ok=True)
    marker = folder / f"{step}.done.json"
    started = perf_counter()
    if step == "ingest":
        details = ingest(folder, count, seed)
    elif step == "publish":
        if not (folder / "evaluate.done.json").exists():
            raise ValueError("Evaluation must succeed before publication")
        write_json(root / "latest.json", {"batch": batch})
        return
    elif marker.exists():
        return
    elif step == "transform":
        transform_batch(folder)
        details = {}
    elif step == "train":
        details = train_batch(folder)
    elif step == "evaluate":
        details = evaluate_batch(folder)
    elif step == "graph":
        from sentinel.graph import load_batch

        details = load_batch(folder)
    else:
        raise ValueError(f"Unexpected step {step}")
    if not marker.exists():
        write_json(marker, {"seconds": perf_counter() - started, **details})


def main():
    from filelock import FileLock

    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=(*STEPS, "all"))
    parser.add_argument("--output", type=Path, default=Path("runs"))
    parser.add_argument("--batch", default="demo")
    parser.add_argument("--events", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    steps = ("ingest", "transform", "train", "evaluate", "publish") if args.step == "all" else (args.step,)
    batch_name(args.batch)
    args.output.mkdir(parents=True, exist_ok=True)
    with FileLock(args.output / f".{args.batch}.lock", timeout=60):
        for step in steps:
            run_step(args.output, args.batch, step, args.events, args.seed)
    if "publish" in steps:
        print((args.output / args.batch / "report.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()

