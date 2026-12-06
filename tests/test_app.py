from app.main import app


def test_index():
    client = app.test_client()
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"

def test_health():
    client = app.test_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "healthy"

def test_hello():
    client = app.test_client()
    resp = client.get("/api/hello")
    assert resp.status_code == 200
    assert resp.get_json() == {"hello": "world"}

def test_status():
    client = app.test_client()
    resp = client.get("/api/status")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"


def test_echo():
    client = app.test_client()
    resp = client.post("/api/echo", json={"key": "value"})
    assert resp.status_code == 200
    assert resp.get_json()["echo"] == {"key": "value"}


def test_404():
    client = app.test_client()
    resp = client.get("/nonexistent")
    assert resp.status_code == 404
