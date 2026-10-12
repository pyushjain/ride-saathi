import os
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.main import app
from app.auth import firebase
from app.db.base import Base
from app.db.models.user import UserRow
from app.db.models.saved_place import PlaceRow
from app.db.session import database
from app.limits import limiter

LOCATION = {"formatted_address": "Ameerpet, Hyderabad", "latitude": 17.44, "longitude": 78.44}


@pytest.fixture
def client(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        assert url.startswith("postgresql+psycopg:///lean_mvp_test?host=/tmp/ride-saathi-lean-pg-"), "Tests require an explicitly disposable lean_mvp_test database"
        engine = create_engine(url)
        Base.metadata.drop_all(engine)
    else:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    def sessions():
        with Session(engine, expire_on_commit=False) as db:
            yield db
    def verify(token):
        if token == "invalid":
            from app.errors import ApiError
            raise ApiError(401, "UNAUTHENTICATED", "Invalid token.")
        return {"uid": token, "email": token + "@example.test", "email_verified": True}
    monkeypatch.setattr(firebase, "verify_token", verify)
    app.dependency_overrides[database] = sessions
    limiter.buckets.clear()
    with TestClient(app) as result:
        result.headers["Authorization"] = "Bearer alice"
        result.engine = engine
        yield result
    app.dependency_overrides.clear()
    engine.dispose()


def bootstrap(client, language="en"):
    response = client.post("/v1/user", json={"preferred_language": language})
    assert response.status_code == 200, response.text
    return response.json()


def place(client, label="Doctor", client_id=None):
    response = client.post("/v1/user/saved-places", json={**LOCATION, "label": label, "client_id": str(client_id or uuid4()), "aliases": ["hospital"]})
    assert response.status_code == 201, response.text
    return response.json()


def test_authentication_and_ownership_fields(client):
    for header in ("", "Basic abc", "Bearer invalid", "Bearer"):
        assert client.post("/v1/user", headers={"Authorization": header}, json={"preferred_language": "en"}).status_code == 401
    assert client.post("/v1/user", json={"preferred_language": "en", "firebase_uid": "victim"}).status_code == 400
    assert bootstrap(client)["email"] == "alice@example.test"


def test_bootstrap_preserves_profile_preferences_and_uid_is_private(client):
    user = bootstrap(client)
    assert "firebase_uid" not in user
    assert client.patch("/v1/user/profile", json={"display_name": "  Asha  "}).json()["display_name"] == "Asha"
    client.patch("/v1/user/preferences", json={"preferred_language": "te"})
    restored = bootstrap(client, "hi")
    assert restored["id"] == user["id"]
    assert restored["preferred_language"] == "te"
    assert restored["display_name"] == "Asha"


def test_onboarding_prerequisites_completion_and_retries(client):
    bootstrap(client)
    move = lambda step: client.put("/v1/user/onboarding", json={"onboarding_step": step})
    assert move("home").status_code == 409
    client.patch("/v1/user/profile", json={"display_name": "Asha"})
    assert move("home").status_code == 200
    assert move("saved_places").status_code == 409
    assert client.put("/v1/user/home", json=LOCATION).status_code == 200
    assert move("saved_places").status_code == 200
    assert move("completed").status_code == 200
    before = client.get("/v1/user").json()
    assert move("completed").json()["onboarding_completed_at"] == before["onboarding_completed_at"]
    assert move("home").status_code == 409
    assert bootstrap(client)["onboarding_step"] == "completed"


def test_home_and_custom_crud_are_owned(client):
    bootstrap(client)
    home_id = client.put("/v1/user/home", json=LOCATION).json()["id"]
    assert client.put("/v1/user/home", json={**LOCATION, "latitude": 17.5}).json()["id"] == home_id
    row = place(client)
    assert row["aliases"] == ["hospital"]
    assert client.patch("/v1/user/saved-places/"+row["id"], json={"label": "Temple", "aliases": ["mandir"]}).json()["label"] == "Temple"
    assert client.delete("/v1/user/saved-places/"+home_id).status_code == 404
    client.headers["Authorization"] = "Bearer bob"
    bootstrap(client)
    assert client.get("/v1/user/home").status_code == 404
    assert client.get("/v1/user/saved-places").json() == {"places": []}
    for method in (client.patch, client.delete):
        kwargs = {"json": {"label": "Stolen"}} if method == client.patch else {}
        assert method("/v1/user/saved-places/"+row["id"], **kwargs).status_code == 404
    client.headers["Authorization"] = "Bearer alice"
    assert client.delete("/v1/user/saved-places/"+row["id"]).status_code == 204
    assert client.delete("/v1/user/saved-places/"+row["id"]).status_code == 204
    assert client.get("/v1/user/saved-places").json()["places"] == []


def test_retry_safe_create_and_deleted_create(client):
    bootstrap(client)
    key = uuid4()
    first = place(client, client_id=key)
    assert place(client, client_id=key)["id"] == first["id"]
    assert len(client.get("/v1/user/saved-places").json()["places"]) == 1
    client.delete("/v1/user/saved-places/"+first["id"])
    assert client.post("/v1/user/saved-places", json={**LOCATION, "label": "Doctor", "client_id": str(key)}).status_code == 409


@pytest.mark.parametrize("payload", [
    {"latitude": 99}, {"longitude": -181}, {"formatted_address": " "}, {"user_id": str(uuid4())},
    {"latitude": None}, {"latitude": "NaN"},
])
def test_location_validation(client, payload):
    bootstrap(client)
    assert client.put("/v1/user/home", json={**LOCATION, **payload}).status_code == 400


def test_partial_updates_invalid_and_rollback(client):
    bootstrap(client)
    row = place(client)
    for data in ({}, {"label": None}, {"latitude": 17.5}, {"label": " "}):
        assert client.patch("/v1/user/saved-places/"+row["id"], json=data).status_code == 400
    assert client.get("/v1/user/saved-places").json()["places"][0]["label"] == "Doctor"


def test_import_preserves_cloud_home_name_language_aliases_and_retry(client):
    bootstrap(client, "hi")
    client.patch("/v1/user/profile", json={"display_name": "Cloud Name"})
    cloud = client.put("/v1/user/home", json=LOCATION).json()
    data = {"snapshot_id": str(uuid4()), "display_name": "Local Name", "places": [
        {**LOCATION, "latitude": 17.6, "label": "Home", "client_id": str(uuid4()), "is_home": True},
        {**LOCATION, "label": "Doctor", "client_id": str(uuid4()), "aliases": ["hospital"]}]}
    result = client.post("/v1/user/import", json=data)
    assert result.status_code == 200, result.text
    assert result.json()["imported"] == 1
    assert result.json()["preserved"] == 1
    assert client.get("/v1/user/home").json() == cloud
    assert client.get("/v1/user").json()["display_name"] == "Cloud Name"
    assert client.get("/v1/user").json()["preferred_language"] == "hi"
    imported = client.get("/v1/user/saved-places").json()["places"][0]
    assert imported["aliases"] == ["hospital"]
    client.delete("/v1/user/saved-places/"+imported["id"])
    assert client.post("/v1/user/import", json=data).json()["already_imported"] is True
    assert client.get("/v1/user/saved-places").json()["places"] == []


def test_import_into_new_account_deduplicates_and_persists_name(client):
    bootstrap(client, "te")
    local = {**LOCATION, "label": "Home", "client_id": str(uuid4()), "is_home": True}
    data = {"snapshot_id": str(uuid4()), "display_name": "Local Name", "places": [local, local]}
    assert client.post("/v1/user/import", json=data).json()["imported"] == 1
    assert client.get("/v1/user/home").status_code == 200
    assert client.get("/v1/user").json()["display_name"] == "Local Name"
    with Session(client.engine) as db:
        assert len(list(db.scalars(select(PlaceRow)))) == 1


def test_account_rate_limit_and_health_independence(client, monkeypatch):
    monkeypatch.setenv("USER_RPM", "1")
    bootstrap(client)
    assert client.get("/v1/user").status_code == 429
    assert client.get("/health").status_code == 200


def test_only_lean_tables(client):
    assert set(inspect(client.engine).get_table_names()) - {"alembic_version"} == {"users", "saved_places"}
