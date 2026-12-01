from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_registry_endpoint_lists_all_indicators():
    body = client.get("/api/registry").json()
    assert body["country"]["code"] == "ES"
    assert len(body["indicators"]) == 14
    assert {"why", "source_url"} <= set(body["indicators"][0])
