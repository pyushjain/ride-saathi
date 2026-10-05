from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import pytest

from tests.conftest import LOCATION, auth, bootstrap


def test_bootstrap_refresh_and_concurrency(client):
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(lambda _: bootstrap(client), range(6)))
    assert sorted(r.status_code for r in responses) == [200] * 5 + [201]
    assert len({r.json()["id"] for r in responses}) == 1
    client.patch("/v1/user/profile", json={"display_name": "  తెలుగు  "}, headers=auth())
    client.patch("/v1/user/preferences", json={"preferred_language": "hi"}, headers=auth())
    client.put("/v1/user/onboarding", json={"onboarding_step": "home"}, headers=auth())
    user = bootstrap(client).json()
    assert (user["display_name"], user["preferred_language"], user["onboarding_step"]) == (
        "తెలుగు",
        "hi",
        "home",
    )
    assert user["last_seen_at"].endswith("Z")
    assert "firebase_uid" not in user


@pytest.mark.parametrize("token", [None, "invalid", "revoked", "disabled"])
def test_authentication(client, token):
    response = client.get("/v1/user/home", headers=auth(token) if token else {})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_unbootstrapped(client):
    response = client.get("/v1/user/home", headers=auth())
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "USER_NOT_FOUND"


def test_state_and_idempotency(client):
    bootstrap(client)

    def step(value):
        return client.put("/v1/user/onboarding", json={"onboarding_step": value}, headers=auth())

    assert step("home").status_code == 200
    assert step("profile").status_code == 200
    assert step("completed").status_code == 409
    with ThreadPoolExecutor(max_workers=5) as pool:
        responses = list(
            pool.map(lambda _: client.put("/v1/user/home", json=LOCATION, headers=auth()), range(5))
        )
    assert sorted(r.status_code for r in responses) == [200] * 4 + [201]
    assert len({r.json()["id"] for r in responses}) == 1
    assert len({r.json()["updated_at"] for r in responses}) == 1
    assert bootstrap(client).json()["onboarding_step"] == "profile"
    assert step("saved_places").status_code == 200
    completed = step("completed").json()
    assert completed["onboarding_completed_at"].endswith("Z")
    assert step("completed").json() == completed
    assert step("home").json()["error"]["code"] == "ONBOARDING_ALREADY_COMPLETED"
    client.patch("/v1/user/profile", json={"display_name": "New"}, headers=auth())
    client.put("/v1/user/home", json={**LOCATION, "latitude": 18}, headers=auth())
    assert (
        bootstrap(client).json()["onboarding_completed_at"] == completed["onboarding_completed_at"]
    )


def test_custom_ownership_and_updates(client):
    bootstrap(client)
    bootstrap(client, "bob")
    body = {**LOCATION, "label": " Doctor "}
    first = client.post("/v1/user/saved-places", json=body, headers=auth())
    second = client.post("/v1/user/saved-places", json=body, headers=auth())
    assert first.status_code == second.status_code == 201
    place = first.json()
    UUID(place["id"])
    assert place["id"] != second.json()["id"]
    assert place["label"] == "Doctor"
    assert place["provider_place_id"] == LOCATION["provider_place_id"]
    url = "/v1/user/saved-places/" + place["id"]
    assert client.patch(url, json={"label": "Doctor"}, headers=auth()).json() == place
    for owner in ("bob",):
        assert client.patch(url, json={"label": "Other"}, headers=auth(owner)).status_code == 404
        assert client.delete(url, headers=auth(owner)).status_code == 404
        assert client.get("/v1/user/saved-places", headers=auth(owner)).json() == {"places": []}
    assert (
        client.patch(url, json={**LOCATION, "latitude": 12}, headers=auth()).json()["latitude"]
        == 12
    )
    assert client.patch(url, json={"label": "Family"}, headers=auth()).json()["label"] == "Family"
    home = client.put("/v1/user/home", json=LOCATION, headers=auth()).json()
    for id in (home["id"], str(uuid4())):
        assert (
            client.patch(
                "/v1/user/saved-places/" + id, json={"label": "X"}, headers=auth()
            ).status_code
            == 404
        )
        assert client.delete("/v1/user/saved-places/" + id, headers=auth()).status_code == 404
    assert len(client.get("/v1/user/saved-places", headers=auth()).json()["places"]) == 2
    assert bootstrap(client).json()["onboarding_step"] == "profile"
    assert client.delete(url, headers=auth()).content == b""
    assert client.delete(url, headers=auth()).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"label": None},
        {"latitude": 12},
        {"id": "x"},
        {"user_id": "x"},
        {"type": "CUSTOM"},
        {"label": " "},
        {**LOCATION, "latitude": "12"},
        {**LOCATION, "latitude": True},
    ],
)
def test_invalid_patch(client, body):
    bootstrap(client)
    response = client.patch("/v1/user/saved-places/" + str(uuid4()), json=body, headers=auth())
    assert response.status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"q": "a"},
        {"q": "abc", "latitude": 12},
        {"q": "abc", "radius_m": 1},
        {"q": "abc", "limit": 6},
        {"q": "abc", "wat": 1},
        {"q": "abc", "unused_session_token": "value"},
        {"q": "abc", "latitude": "nan", "longitude": 1},
    ],
)
def test_invalid_query(client, params):
    bootstrap(client)
    assert client.get("/v1/places/autocomplete", params=params, headers=auth()).status_code == 422


def test_lookup_language_and_coordinates(client):
    bootstrap(client)
    params = {"q": "  abc  ", "latitude": 12, "longitude": 23}
    first = client.get("/v1/places/autocomplete", params=params, headers=auth())
    assert first.status_code == 200, first.text
    assert first.json() == {"provider": "ola", "suggestions": [], "attributions": []}
    call = client.app.state.providers["ola"].calls[0]
    assert (call["query"], call["language"], call["bias"]) == ("abc", "te", (12, 23, 50000))
    assert (
        client.get(
            "/v1/places/details",
            params={"provider": "ola", "provider_place_id": "id"},
            headers=auth(),
        ).status_code
        == 404
    )


def test_policy_and_envelopes(client):
    bootstrap(client)
    cases = [
        client.post(
            "/v1/user", content="{", headers={**auth(), "Content-Type": "application/json"}
        ),
        client.post("/v1/user", content="{}", headers={**auth(), "Content-Type": "text/plain"}),
        client.request("GET", "/v1/user/home", content="{}", headers=auth()),
        client.get("/v1/user/home?unknown=x", headers=auth()),
        client.get("/v1/missing", headers=auth()),
        client.put("/v1/user/saved-places", json={}, headers=auth()),
    ]
    assert [r.status_code for r in cases] == [400, 415, 422, 422, 404, 405]
    for r in cases:
        assert r.headers["X-Request-ID"] == r.json()["error"]["request_id"]
        assert r.headers["Cache-Control"] == "no-store"
    assert "Allow" in cases[-1].headers
    client.app.state.settings.ip_rpm = 1
    limited = client.get("/v1/user/home", headers=auth())
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) > 0


def test_missing_claims_prerequisites_and_noop_state(client):
    client.app.state.verify_token = lambda _: {
        "uid": "no-claims",
        "name": " " * 90,
        "picture": "not a URI",
    }
    user = bootstrap(client).json()
    assert user["display_name"] is user["email"] is user["photo_url"] is None
    assert user["email_verified"] is False
    response = client.put(
        "/v1/user/onboarding", json={"onboarding_step": "completed"}, headers=auth()
    )
    assert response.status_code == 409
    assert {d["field"] for d in response.json()["error"]["details"]} == {"home", "display_name"}
    client.put("/v1/user/onboarding", json={"onboarding_step": "profile"}, headers=auth())
    assert bootstrap(client).json()["updated_at"] == user["updated_at"]


def test_request_managed_fields_rejected(client):
    bootstrap(client)
    for field in ("id", "user_id", "type", "created_at", "firebase_uid"):
        response = client.post(
            "/v1/user/saved-places", json={**LOCATION, "label": "X", field: "x"}, headers=auth()
        )
        assert response.status_code == 422
    assert client.post("/v1/user/onboarding/complete", json={}, headers=auth()).status_code == 404


def test_unregistered_places_route_and_google_place_input_rejected(client):
    bootstrap(client)
    assert client.get("/v1/places/details", headers=auth()).status_code == 404
    response = client.put("/v1/user/home", json={**LOCATION, "provider": "google"}, headers=auth())
    assert response.status_code == 422
