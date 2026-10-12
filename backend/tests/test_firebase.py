import pytest
from app.auth import firebase
from app.errors import ApiError


@pytest.fixture(autouse=True)
def initialized(monkeypatch):
    monkeypatch.setattr(firebase.firebase_admin, "get_app", lambda: object())


def test_verifies_revocation_and_returns_claims(monkeypatch):
    seen = []
    monkeypatch.setattr(firebase.auth, "verify_id_token", lambda token, check_revoked: seen.append((token, check_revoked)) or {"uid": "verified"})
    assert firebase.verify_token("test-token") == {"uid": "verified"}
    assert seen == [("test-token", True)]


def test_invalid_token_and_provider_failure_are_distinct(monkeypatch):
    def invalid(*args, **kwargs):
        raise firebase.auth.InvalidIdTokenError("sensitive details")
    monkeypatch.setattr(firebase.auth, "verify_id_token", invalid)
    with pytest.raises(ApiError) as error:
        firebase.verify_token("invalid")
    assert error.value.status == 401
    assert "sensitive" not in error.value.message
    def unavailable(*args, **kwargs):
        raise RuntimeError("secret")
    monkeypatch.setattr(firebase.auth, "verify_id_token", unavailable)
    with pytest.raises(ApiError) as error:
        firebase.verify_token("token")
    assert error.value.status == 503


def test_missing_config_fails_closed(monkeypatch):
    def missing(): raise ValueError()
    monkeypatch.setattr(firebase.firebase_admin, "get_app", missing)
    monkeypatch.delenv("FIREBASE_PROJECT_ID", raising=False)
    with pytest.raises(ApiError) as error:
        firebase.verify_token("anything")
    assert error.value.code == "NOT_CONFIGURED"


def test_unconfigured_database_and_sql_failure_are_safe(monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.pool import StaticPool
    from app.main import app
    from app.db import session
    monkeypatch.setattr(firebase, "verify_token", lambda token: {"uid": "isolated"})
    monkeypatch.setenv("DATABASE_URL", "")
    session.engine.cache_clear()
    client = TestClient(app)
    headers = {"Authorization": "Bearer private-fixture"}
    response = client.post("/v1/user", headers=headers, json={"preferred_language": "en"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "NOT_CONFIGURED"
    broken = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    monkeypatch.setattr(session, "engine", lambda: broken)
    response = client.post("/v1/user", headers=headers, json={"preferred_language": "en"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert "private-fixture" not in response.text
    assert "sqlite" not in response.text
    assert client.get("/health").status_code == 200
    broken.dispose()
