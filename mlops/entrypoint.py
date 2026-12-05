import sys
from mlops import train, serve

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in {"train", "serve"}:
        raise SystemExit("Usage: python -m mlops.entrypoint {train|serve}")
    mode = sys.argv.pop(1)
    (train.main if mode == "train" else serve.main)()
