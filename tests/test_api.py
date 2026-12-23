from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_screen_returns_allow_placeholder():
    r = client.post("/screen", json={"prompt": "hello"})
    assert r.status_code == 200
    assert r.json()["verdict"] == "allow"


def test_empty_prompt_rejected():
    r = client.post("/screen", json={"prompt": ""})
    assert r.status_code == 422


def test_playground_page_is_served():
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]


def test_playground_layer_route():
    r = client.post("/playground/screen?layer=regex&namespace=test", json={"prompt": "hello"})
    assert r.status_code == 200
    assert r.json()["active_layers"] == ["regex"]
