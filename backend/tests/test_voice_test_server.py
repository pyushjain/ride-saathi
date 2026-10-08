"""The dev helper must not become an unauthenticated Firebase/API gateway."""

import subprocess

import httpx
from fastapi.testclient import TestClient

from scripts.voice_test_server import TEST_UID, certificate, create_app


class Identity:
    async def get(self, client):
        return "server-only-firebase-token"


def harness(handler):
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return TestClient(create_app("http://backend", "pair-code", identity=Identity(), client=http))


def pair(client):
    return client.post("/dev/pair", json={"code": "pair-code"})


def test_pairing_proxy_scope_and_credentials():
    calls = []

    def upstream(request):
        calls.append(request)
        return httpx.Response(201, json={"id": "session", "status": "STARTING"})

    with harness(upstream) as client:
        assert client.get("/").status_code == 200
        assert client.get("/assets/app.js").status_code == 200
        assert client.get("/assets/playback.mjs").status_code == 200
        assert client.get("/assets/state.mjs").headers["content-type"].startswith("text/javascript")
        assert client.get("/assets/voice_test_server.py").status_code == 404
        assert client.post("/api/v1/voice/sessions", json={}).status_code == 401
        assert client.post("/dev/pair", json={"code": "wrong"}).status_code == 403
        response = pair(client)
        assert response.status_code == 200 and "httponly" in response.headers["set-cookie"].lower()
        assert "firebase-token" not in response.text
        assert client.post("/dev/prepare", headers={"Origin": "https://other.example"}, json={}).status_code == 403
        assert client.get("/api/v1/user").status_code == 404
        assert client.get("/api/https://other.example").status_code == 404
        assert client.get("/api/v1/voice/sessions").status_code == 405
        response = client.post("/api/v1/voice/sessions", json={"location": {}}, headers={"Idempotency-Key": "stable"})
        assert response.status_code == 201
        assert calls[-1].headers["Authorization"] == "Bearer server-only-firebase-token"
        assert calls[-1].headers["Idempotency-Key"] == "stable"
        assert "voice_test" not in calls[-1].headers.get("cookie", "")
        assert response.headers["cache-control"] == "no-store"


def test_prepare_uses_real_onboarding_endpoints_for_test_account():
    calls = []

    def upstream(request):
        calls.append((request.method, request.url.path))
        return httpx.Response(200, json={})

    with harness(upstream) as client:
        pair(client)
        response = client.post("/dev/prepare", json={"language": "hi", "location": {
            "latitude": 17.4, "longitude": 78.4, "accuracy_m": 10,
            "captured_at": "2026-10-07T12:00:00Z",
        }})
        assert response.status_code == 200 and response.json()["test_uid"] == TEST_UID
        assert calls == [("POST", "/v1/user"), ("PATCH", "/v1/user/profile"),
                         ("PATCH", "/v1/user/preferences"), ("PUT", "/v1/user/home"),
                         ("PUT", "/v1/user/onboarding")]


def test_proxy_preserves_pending_session_details_and_retry_header():
    def upstream(request):
        return httpx.Response(503, json={"error": {"code": "VOICE_SESSION_PENDING", "details": {"session_id": "id"}}}, headers={"Retry-After": "2"})

    with harness(upstream) as client:
        pair(client)
        response = client.post("/api/v1/voice/sessions", json={})
        assert response.status_code == 503 and response.headers["Retry-After"] == "2"
        assert response.json()["error"]["details"]["session_id"] == "id"


def test_generated_certificate_is_valid_for_lan_ip_and_ca_key_is_private(tmp_path):
    cert, key, ca = certificate(tmp_path, "192.168.1.20")
    subprocess.run(["openssl", "verify", "-CAfile", str(ca), "-verify_ip", "192.168.1.20", str(cert)], check=True, capture_output=True)
    assert key.stat().st_mode & 0o777 == 0o600
    assert (tmp_path / "dev-ca.key").stat().st_mode & 0o777 == 0o600
