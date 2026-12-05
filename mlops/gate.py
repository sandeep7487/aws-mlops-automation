"""Fail closed when metrics are absent, invalid, or below thresholds."""
import math


def validate(metrics, min_f1=0.75, min_gain=0.05):
    if not 0 <= min_f1 <= 1 or not 0 <= min_gain <= 1:
        raise ValueError("Thresholds must be in [0, 1]")
    for key in ("accuracy", "precision", "recall", "f1", "baseline_f1"):
        value = metrics[key]
        if not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f"Invalid metric: {key}")
    if metrics["f1"] < min_f1 or metrics["f1"] - metrics["baseline_f1"] < min_gain:
        raise ValueError(f"Model failed quality gate: {metrics}")
