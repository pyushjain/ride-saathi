import asyncio
import json

import httpx
import pytest
import requests
from fastapi.testclient import TestClient
from requests.adapters import HTTPAdapter

from app.core.request_logging import JsonFormatter, logger, request_id
from app.integrations.http_logging import LoggingTransport, instrument_requests
from app.main import create_app


@pytest.fixture
def events(caplog):
    logger.addHandler(caplog.handler)
    yield caplog
    logger.removeHandler(caplog.handler)


def fields(events):
    return [r.event_fields for r in events.records if hasattr(r, "event_fields")]


def test_inbound_failures_and_redaction(events):
    with TestClient(create_app()) as client:
        health = client.get(
            "/health?secret=private-query", headers={"Authorization": "private-token"}
        )
        missing = client.get("/private-address")
        unauthorized = client.get("/v1/user/home")
    logs = [e for e in fields(events) if e["event"] == "http.inbound.completed"]
    assert [e["status"] for e in logs] == [200, 404, 401]
    assert [e["request_id"] for e in logs] == [
        r.headers["X-Request-ID"] for r in (health, missing, unauthorized)
    ]
    assert all(e["duration_ms"] >= 0 for e in logs)
    serialized = "\n".join(
        JsonFormatter().format(r) for r in events.records if hasattr(r, "event_fields")
    )
    assert "private-" not in serialized
    assert all(json.loads(line)["timestamp"] for line in serialized.splitlines())
    assert request_id.get() is None


def test_outbound_correlation_and_body_failure(events):
    closed = []

    class BrokenBody(httpx.AsyncByteStream):
        async def aclose(self):
            closed.append(True)

        async def __aiter__(self):
            raise httpx.ReadTimeout("private-url?api_key=private-key")
            yield b""

    async def run():
        token = request_id.set("parent")
        try:

            async def handle(request):
                if request.url.path == "/fail":
                    return httpx.Response(200, stream=BrokenBody())
                return httpx.Response(429, json={"private": "body"})

            async with httpx.AsyncClient(
                transport=LoggingTransport(httpx.MockTransport(handle))
            ) as client:
                assert (
                    await client.get("https://api.olamaps.io/private-id?api_key=private-key")
                ).status_code == 429
                with pytest.raises(httpx.ReadTimeout):
                    await client.get("https://api.olamaps.io/fail")
        finally:
            request_id.reset(token)

    asyncio.run(run())
    assert closed == [True]
    logs = fields(events)
    assert [e["event"] for e in logs] == [
        "http.outbound.started",
        "http.outbound.completed",
        "http.outbound.started",
        "http.outbound.failed",
    ]
    assert all(e["request_id"] == "parent" for e in logs)
    assert logs[0]["outbound_id"] == logs[1]["outbound_id"]
    assert logs[-1]["error_type"] == "ReadTimeout"
    assert "private" not in json.dumps(logs)


def test_requests_sdk_transport_and_idempotent_instrumentation(monkeypatch, events):
    def send(self, request, *args, **kwargs):
        if request.url.endswith("/fail"):
            raise requests.ConnectionError("private-key")
        response = requests.Response()
        response.status_code = 200
        response._content = b"private-body"
        return response

    monkeypatch.setattr(HTTPAdapter, "send", send)
    instrument_requests()
    wrapped = HTTPAdapter.send
    instrument_requests()
    assert HTTPAdapter.send is wrapped
    token = request_id.set("firebase-parent")
    try:
        with requests.Session() as session:
            session.get("https://identitytoolkit.googleapis.com/private-user?key=private-key")
            with pytest.raises(requests.ConnectionError):
                session.get("https://identitytoolkit.googleapis.com/fail")
    finally:
        request_id.reset(token)
    logs = fields(events)
    assert len(logs) == 4
    assert all(e["request_id"] == "firebase-parent" for e in logs)
    assert logs[-1]["error_type"] == "ConnectionError"
    assert "private" not in json.dumps(logs)


def test_concurrent_request_correlation(events):
    app = create_app()

    @app.get("/logging-test")
    async def outbound():
        async def handle(request):
            await asyncio.sleep(0)
            return httpx.Response(200)

        async with httpx.AsyncClient(
            transport=LoggingTransport(httpx.MockTransport(handle))
        ) as client:
            await client.get("https://example.com")
        return {"ok": True}

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await asyncio.gather(*(client.get("/logging-test") for _ in range(3)))

    responses = asyncio.run(run())
    ids = {r.headers["X-Request-ID"] for r in responses}
    assert len(ids) == 3
    for correlation in ids:
        names = [e["event"] for e in fields(events) if e["request_id"] == correlation]
        assert names == [
            "http.inbound.started",
            "http.outbound.started",
            "http.outbound.completed",
            "http.inbound.completed",
        ]


def test_outbound_cancellation_is_informational_and_propagates(events):
    async def handle(request):
        raise asyncio.CancelledError('private-cancellation-context')

    async def run():
        async with httpx.AsyncClient(
            transport=LoggingTransport(httpx.MockTransport(handle))
        ) as client:
            with pytest.raises(asyncio.CancelledError):
                await client.get('https://example.com/private-path?token=private-token')

    asyncio.run(run())
    logs = fields(events)
    assert [entry['event'] for entry in logs] == [
        'http.outbound.started', 'http.outbound.cancelled'
    ]
    record = next(r for r in events.records if getattr(r, 'event_fields', {}).get('event') == 'http.outbound.cancelled')
    assert record.levelname == 'INFO'
    assert 'private' not in json.dumps(logs)
