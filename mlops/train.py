"""Train a binary classifier with separate train/test data and a baseline."""
import argparse
import json
import os
from pathlib import Path
import joblib
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from mlops.data import FEATURE_COUNT


def train(dataset, model_dir):
    with np.load(dataset, allow_pickle=False) as data:
        x, y = data["X"], data["y"]
    if x.ndim != 2 or x.shape[1] != FEATURE_COUNT or y.shape != (len(x),):
        raise ValueError("Unexpected dataset shape")
    if not np.isfinite(x).all() or set(np.unique(y)) != {0, 1}:
        raise ValueError("Expected finite features and binary labels")
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.25, random_state=42, stratify=y)
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=42))
    model.fit(x_train, y_train)
    pred = model.predict(x_test)
    baseline = DummyClassifier(strategy="most_frequent").fit(x_train, y_train)
    metrics = {"accuracy": float(accuracy_score(y_test, pred)),
               "precision": float(precision_score(y_test, pred, zero_division=0)),
               "recall": float(recall_score(y_test, pred, zero_division=0)),
               "f1": float(f1_score(y_test, pred, zero_division=0)),
               "baseline_f1": float(f1_score(y_test, baseline.predict(x_test), zero_division=0)),
               "test_rows": len(y_test)}
    model_dir = Path(model_dir)
    model_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_dir / "model.joblib")
    (model_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics), flush=True)
    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default=str(Path(os.getenv("SM_CHANNEL_TRAIN", "/opt/ml/input/data/train")) / "dataset.npz"))
    parser.add_argument("--model-dir", default=os.getenv("SM_MODEL_DIR", "/opt/ml/model"))
    args = parser.parse_args()
    train(args.dataset, args.model_dir)
