"""In-process API tests against the throwaway database that check.sh starts."""
from fastapi.testclient import TestClient

from app.main import API_PREFIX, app

client = TestClient(app, raise_server_exceptions=False)


def test_health_reports_database():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


def test_unknown_route_uses_error_envelope():
    r = client.get(f"{API_PREFIX}/does-not-exist")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "http_error"
