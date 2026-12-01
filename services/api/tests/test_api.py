"""JSON API tests used by the Next.js frontend."""
from fastapi.testclient import TestClient

from app.main import app

CREDS = {"email": "analyst@cidukdewa.local", "password": "cidukdewa"}


def _client_logged_in() -> TestClient:
    client = TestClient(app)
    resp = client.post("/api/v1/auth/login", json=CREDS)
    assert resp.status_code == 200, resp.text
    return client


def test_health_is_public():
    client = TestClient(app)
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_dashboard_requires_auth():
    client = TestClient(app)
    resp = client.get("/api/v1/dashboard/summary")
    assert resp.status_code == 401


def test_me_after_login():
    client = _client_logged_in()
    resp = client.get("/api/v1/me")
    assert resp.status_code == 200
    assert resp.json()["user"]["email"] == "analyst@cidukdewa.local"


def test_full_api_flow():
    client = _client_logged_in()

    resp = client.post("/api/v1/candidates", json={"url": "https://www.tokobudi.id/"})
    assert resp.status_code == 200, resp.text
    cid = resp.json()["candidate"]["id"]

    # Prepare before approval must fail (human gate).
    resp = client.post(f"/api/v1/candidates/{cid}/prepare-submission")
    assert resp.status_code == 422

    resp = client.post(
        f"/api/v1/candidates/{cid}/review",
        json={"decision": "APPROVE", "reason": "Bukti judi online terlihat"},
    )
    assert resp.status_code == 200, resp.text

    resp = client.post(f"/api/v1/candidates/{cid}/prepare-submission")
    assert resp.status_code == 200, resp.text
    submission_id = resp.json()["submission_id"]
    assert resp.json()["normalized_key"] == "tokobudi.id"

    resp = client.post(
        f"/api/v1/submissions/{submission_id}/record-result",
        json={"organizer_status": "VALID", "organizer_reference": "REF-1", "submitted": True},
    )
    assert resp.status_code == 200, resp.text

    resp = client.get("/api/v1/dashboard/summary")
    assert resp.status_code == 200
    assert resp.json()["points"] == 1


def test_ai_settings_roundtrip_masks_token():
    client = _client_logged_in()
    resp = client.put(
        "/api/v1/settings/ai",
        json={
            "provider": "openai-compatible",
            "base_url": "https://api.example.com/v1",
            "model": "some-model",
            "api_key": "super-secret-token",
            "enabled": True,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["has_api_key"] is True
    assert "api_key" not in body or body.get("api_key_masked") == "••••••••"
    assert "super-secret-token" not in resp.text

    resp = client.get("/api/v1/settings/ai")
    assert resp.status_code == 200
    assert "super-secret-token" not in resp.text
