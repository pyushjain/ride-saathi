import asyncio
import json
from datetime import timedelta

import httpx
import pytest

from app.db.base import now
from app.integrations.daily import DailyClient, DailyError


def run(handler, operation):
    async def perform():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await operation(DailyClient("secret-key", http))

    return asyncio.run(perform())


def test_private_room_and_ambiguous_creation_recovery():
    expiry = now() + timedelta(minutes=10)
    requests = []

    def handler(request):
        requests.append(request)
        if request.method == "POST":
            payload = json.loads(request.content)
            assert payload["privacy"] == "private"
            assert payload["properties"]["permissions"]["canSend"] == ["audio"]
            assert payload["properties"]["eject_at_room_exp"]
            assert payload["properties"]["max_participants"] == 2
            raise httpx.ReadTimeout("sensitive-provider-details")
        return httpx.Response(
            200,
            json={
                "name": "test",
                "privacy": "private",
                "url": "https://example.daily.co/test",
                "config": {"exp": int(expiry.timestamp())},
            },
        )

    assert (
        run(handler, lambda daily: daily.ensure_room("test", expiry))
        == "https://example.daily.co/test"
    )
    assert [request.method for request in requests] == ["POST", "GET"]


def test_non_owner_room_scoped_token():
    expiry = now() + timedelta(minutes=10)

    def handler(request):
        props = json.loads(request.content)["properties"]
        assert props["room_name"] == "test"
        assert props["exp"] == int(expiry.timestamp())
        assert props["user_id"] == "user-test"
        assert not props["is_owner"] and props["eject_at_token_exp"]
        assert props["permissions"] == {"canSend": ["audio"], "canAdmin": False}
        assert not props["auto_start_transcription"]
        return httpx.Response(200, json={"token": "user-token"})

    assert run(handler, lambda daily: daily.token("test", expiry, "user-test")) == "user-token"


def test_new_room_requires_only_create_request():
    expiry = now() + timedelta(minutes=10)
    def handler(request):
        assert request.method == 'POST' and request.url.path == '/v1/rooms'
        return httpx.Response(200, json={'name': 'test', 'privacy': 'private',
            'url': 'https://example.daily.co/test', 'config': {'exp': int(expiry.timestamp())}})
    assert run(handler, lambda daily: daily.ensure_room('test', expiry)) == 'https://example.daily.co/test'


@pytest.mark.parametrize("status,retryable", [(401, False), (403, False), (429, True), (500, True)])
def test_provider_errors_are_sanitized(status, retryable):
    with pytest.raises(DailyError) as caught:
        run(
            lambda _: httpx.Response(status, json={"error": "SECRET"}),
            lambda daily: daily.token("test", now(), "user"),
        )
    assert caught.value.retryable is retryable
    assert "SECRET" not in str(caught.value)


@pytest.mark.parametrize("payload", [[], {}, {"token": None}, {"token": 7}, {"token": ""}])
def test_malformed_token_response(payload):
    with pytest.raises(DailyError):
        run(
            lambda _: httpx.Response(200, json=payload),
            lambda daily: daily.token("test", now(), "user"),
        )


def test_room_collision_is_not_adopted():
    with pytest.raises(DailyError) as caught:
        run(
            lambda _: httpx.Response(
                200,
                json={
                    "name": "test",
                    "privacy": "public",
                    "url": "https://example.daily.co/test",
                    "config": {"exp": 1},
                },
            ),
            lambda daily: daily.ensure_room("test", now()),
        )
    assert not caught.value.retryable


@pytest.mark.parametrize("url", ["https://example.daily.co:bad/test", "https://[bad/test"])
def test_malformed_room_url_is_a_provider_failure(url):
    expiry = now() + timedelta(minutes=10)
    with pytest.raises(DailyError):
        DailyClient.room_url(
            {
                "name": "test",
                "privacy": "private",
                "url": url,
                "config": {"exp": int(expiry.timestamp())},
            },
            "test",
            expiry,
        )


def test_cleanup_bans_before_deleting_and_accepts_already_missing():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path))
        if request.url.path.endswith("/presence"):
            return httpx.Response(200, json={"total_count": 1, "data": []})
        if request.url.path.endswith("/eject"):
            assert json.loads(request.content) == {"user_ids": ["user", "bot"], "ban": True}
        elif request.method == "POST":
            assert json.loads(request.content)["properties"]["eject_at_room_exp"]
        return httpx.Response(200, json={"config": {"exp": int(now().timestamp()) + 10}})

    run(handler, lambda daily: daily.cleanup("test", ["user", "bot"]))
    assert seen == [
        ("GET", "/v1/rooms/test"),
        ("POST", "/v1/rooms/test"),
        ("GET", "/v1/rooms/test/presence"),
        ("POST", "/v1/rooms/test/eject"),
        ("DELETE", "/v1/rooms/test"),
    ]
    run(lambda _: httpx.Response(404), lambda daily: daily.cleanup("test", ["user", "bot"]))


@pytest.mark.parametrize("presence_status,presence", [(200, {"total_count": 0}), (404, {})])
def test_cleanup_skips_eject_when_no_active_participants(presence_status, presence):
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path))
        if request.url.path.endswith("/presence"):
            return httpx.Response(presence_status, json=presence)
        return httpx.Response(200, json={"config": {"exp": int(now().timestamp()) - 1}})

    run(handler, lambda daily: daily.cleanup("test", ["user", "bot"]))
    assert seen == [
        ("GET", "/v1/rooms/test"),
        ("GET", "/v1/rooms/test/presence"),
        ("DELETE", "/v1/rooms/test"),
    ]


@pytest.mark.parametrize("eject_status", [404, 500])
def test_cleanup_handles_departure_race_but_retries_real_ejection_failure(eject_status):
    deleted = []

    def handler(request):
        if request.url.path.endswith("/presence"):
            return httpx.Response(200, json={"total_count": 1})
        if request.url.path.endswith("/eject"):
            return httpx.Response(eject_status, json={})
        if request.method == "DELETE":
            deleted.append(True)
        return httpx.Response(200, json={"config": {"exp": int(now().timestamp()) - 1}})

    if eject_status == 404:
        run(handler, lambda daily: daily.cleanup("test", ["user", "bot"]))
        assert deleted == [True]
    else:
        with pytest.raises(DailyError):
            run(handler, lambda daily: daily.cleanup("test", ["user", "bot"]))
        assert deleted == []


def test_cleanup_does_not_assume_malformed_presence_means_empty():
    def handler(request):
        assert request.method != "DELETE"
        if request.url.path.endswith("/presence"):
            return httpx.Response(200, json={})
        return httpx.Response(200, json={"config": {"exp": int(now().timestamp()) - 1}})

    with pytest.raises(DailyError):
        run(handler, lambda daily: daily.cleanup("test", ["user", "bot"]))
