import json
import threading
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import joblib
import pytest
from http.server import ThreadingHTTPServer
from mlops.data import generate, SAMPLE
from mlops.train import train
from mlops.serve import predict, make_handler
from mlops.gate import validate


@pytest.fixture(scope='module')
def trained(tmp_path_factory):
    path = tmp_path_factory.mktemp('model')
    generate(path / 'data.npz')
    metrics = train(path / 'data.npz', path)
    return joblib.load(path / 'model.joblib'), metrics


def test_training(trained):
    _, metrics = trained
    validate(metrics)
    assert metrics['test_rows'] == 600


def test_prediction(trained):
    model, _ = trained
    result = predict(model, {'instances': SAMPLE})
    assert result['predictions'][0] in (0, 1)
    assert 0 <= result['probabilities'][0] <= 1


@pytest.mark.parametrize('payload', [{'instances': [[1]]}, {'instances': [[float('nan')]*8]}, {}])
def test_bad_payload(trained, payload):
    with pytest.raises((KeyError, ValueError)):
        predict(trained[0], payload)


@pytest.mark.parametrize('change', [{'f1': 0.1}, {'f1': float('nan')}, {'baseline_f1': 0.99}])
def test_gate_rejects(trained, change):
    with pytest.raises(ValueError):
        validate({**trained[1], **change})


def test_http_contract(trained):
    server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(trained[0]))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{server.server_port}'
    try:
        with urlopen(url + '/ping', timeout=5) as response:
            assert response.status == 200
        req = Request(url + '/invocations', data=json.dumps({'instances': SAMPLE}).encode(), headers={'Content-Type': 'application/json'})
        with urlopen(req, timeout=5) as response:
            assert len(json.load(response)['predictions']) == 1
        req = Request(url + '/invocations', data=b'{}', headers={'Content-Type': 'application/json'})
        with pytest.raises(HTTPError) as exc:
            urlopen(req, timeout=5)
        assert exc.value.code == 400
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
