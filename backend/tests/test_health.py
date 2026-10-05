from fastapi.testclient import TestClient

from app.main import app


def test_health_without_external_services():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_contract_is_exposed_in_api_schema():
    assert "/v1/user/onboarding" in app.openapi()["paths"]
