from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_health_is_public():
    with TestClient(app) as client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "index" in body


def test_security_headers_on_api_responses():
    with TestClient(app) as client:
        resp = client.get("/api/health")
    assert "Content-Security-Policy" in resp.headers
    assert resp.headers["X-Robots-Tag"] == "noindex, nofollow"
