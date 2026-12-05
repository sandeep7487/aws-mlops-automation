"""Generate deterministic, non-sensitive demonstration data."""
import argparse
from pathlib import Path
import numpy as np
from sklearn.datasets import make_classification

FEATURE_COUNT = 8
SAMPLE = [[0.0] * FEATURE_COUNT]


def generate(path):
    x, y = make_classification(n_samples=2400, n_features=FEATURE_COUNT,
                               n_informative=5, n_redundant=1, random_state=42)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, X=x, y=y)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="local-output/dataset.npz")
    generate(parser.parse_args().output)
