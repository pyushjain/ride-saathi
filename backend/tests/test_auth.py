import pytest
from firebase_admin import auth

from app.core.errors import ApiError
from app.integrations.firebase import verify_firebase


@pytest.mark.parametrize("exception,status", [
    (auth.InvalidIdTokenError("invalid"), 401),
    (auth.RevokedIdTokenError("revoked"), 401),
    (auth.UserDisabledError("disabled"), 401),
    (auth.CertificateFetchError("offline", RuntimeError("offline")), 503),
    (RuntimeError("infrastructure detail must stay private"), 503),
])
def test_firebase_verification_mapping(monkeypatch, exception, status):
    monkeypatch.setattr("firebase_admin.get_app", lambda: object())
    def verify(token, check_revoked):
        assert check_revoked is True
        raise exception
    monkeypatch.setattr(auth, "verify_id_token", verify)
    with pytest.raises(ApiError) as error:
        verify_firebase("private token")
    assert error.value.status == status
    assert "private" not in error.value.message


def test_verified_claims_are_returned(monkeypatch):
    monkeypatch.setattr("firebase_admin.get_app", lambda: object())
    monkeypatch.setattr(auth, "verify_id_token", lambda token, check_revoked: {"uid": "verified"})
    assert verify_firebase("token") == {"uid": "verified"}


def test_firebase_credentials_from_injected_json(monkeypatch):
    import json

    account = {"type": "service_account", "project_id": "test-project", "private_key": "private"}
    monkeypatch.setenv("FIREBASE_SERVICE_ACCOUNT_JSON", json.dumps(account))
    def missing_app():
        raise ValueError("not initialized")
    monkeypatch.setattr("firebase_admin.get_app", missing_app)
    credential = object()
    def certificate(value):
        assert value == account
        return credential
    monkeypatch.setattr("app.integrations.firebase.credentials.Certificate", certificate)
    initialized = []
    monkeypatch.setattr("firebase_admin.initialize_app", lambda **kwargs: initialized.append(kwargs))
    monkeypatch.setattr(auth, "verify_id_token", lambda token, check_revoked: {"uid": "verified"})
    assert verify_firebase("token") == {"uid": "verified"}
    assert initialized == [{"credential": credential}]


def test_invalid_injected_credentials_fail_closed(monkeypatch):
    monkeypatch.setenv("FIREBASE_SERVICE_ACCOUNT_JSON", "private invalid JSON")
    def missing_app():
        raise ValueError("not initialized")
    monkeypatch.setattr("firebase_admin.get_app", missing_app)
    with pytest.raises(ApiError) as error:
        verify_firebase("token")
    assert error.value.status == 503
    assert "private" not in error.value.message


def test_firebase_defaults_to_adc(monkeypatch):
    monkeypatch.delenv("FIREBASE_SERVICE_ACCOUNT_JSON", raising=False)
    def missing_app():
        raise ValueError("not initialized")
    monkeypatch.setattr("firebase_admin.get_app", missing_app)
    initialized = []
    monkeypatch.setattr("firebase_admin.initialize_app", lambda **kwargs: initialized.append(kwargs))
    monkeypatch.setattr(auth, "verify_id_token", lambda token, check_revoked: {"uid": "verified"})
    verify_firebase("token")
    assert initialized == [{"credential": None}]
