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
