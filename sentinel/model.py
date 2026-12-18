import math

from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, confusion_matrix, precision_recall_fscore_support


def chronological_split(rows):
    ordered = sorted(rows, key=lambda row: row["timestamp"])
    if len(ordered) < 10:
        raise ValueError("At least 10 unique events are required")
    first = ordered[len(ordered) * 6 // 10]["timestamp"]
    second = ordered[len(ordered) * 8 // 10]["timestamp"]
    train = [row for row in ordered if row["timestamp"] < first]
    validation = [row for row in ordered if first <= row["timestamp"] < second]
    test = [row for row in ordered if row["timestamp"] >= second]
    if not train or not validation or not test:
        raise ValueError("Three nonempty time ranges are required")
    return train, validation, test


def anomaly_scores(model, vectors):
    return -model.score_samples(vectors)


def validation_threshold(scores, alert_fraction=0.05):
    ordered = sorted(scores)
    return float(ordered[math.ceil((1 - alert_fraction) * len(ordered)) - 1])


def evaluate(labels, scores, threshold):
    if set(labels) != {0, 1}:
        raise ValueError("Evaluation requires both classes")
    predictions = [int(score > threshold) for score in scores]
    tn, fp, fn, tp = confusion_matrix(labels, predictions, labels=[0, 1]).ravel()
    precision, recall, f1, _ = precision_recall_fscore_support(
        labels, predictions, average="binary", zero_division=0
    )
    return {
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "pr_auc_average_precision": float(average_precision_score(labels, scores)),
        "false_positive_rate": float(fp / (fp + tn)),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


def fit(vectors, seed):
    return IsolationForest(n_estimators=100, random_state=seed, n_jobs=1).fit(vectors)

