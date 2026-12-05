"""Small HTTP inference service implementing the SageMaker container contract."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import joblib
import numpy as np
from mlops.data import FEATURE_COUNT


def predict(model, payload):
    x = np.asarray(payload["instances"], dtype=float)
    if x.ndim != 2 or x.shape[1] != FEATURE_COUNT or not 1 <= len(x) <= 1000:
        raise ValueError(f"Provide 1–1000 rows with {FEATURE_COUNT} features each")
    if not np.isfinite(x).all():
        raise ValueError("All features must be finite numbers")
    return {"predictions": model.predict(x).tolist(),
            "probabilities": model.predict_proba(x)[:, 1].tolist()}


def make_handler(model):
    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, result):
            body = json.dumps(result, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.respond(200, {"status": "ok"}) if self.path == "/ping" else self.respond(404, {"error": "Not found"})

        def do_POST(self):
            if self.path != "/invocations":
                return self.respond(404, {"error": "Not found"})
            if self.headers.get_content_type() != "application/json":
                return self.respond(415, {"error": "Expected application/json"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 1024 * 1024:
                    return self.respond(400, {"error": "Invalid payload size"})
                payload = json.loads(self.rfile.read(size))
                self.respond(200, predict(model, payload))
            except (ValueError, KeyError, TypeError, OverflowError):
                self.respond(400, {"error": "Invalid instances payload"})
    return Handler


def main():
    model = joblib.load(Path(os.getenv("SM_MODEL_DIR", "/opt/ml/model")) / "model.joblib")
    ThreadingHTTPServer(("0.0.0.0", 8080), make_handler(model)).serve_forever()
