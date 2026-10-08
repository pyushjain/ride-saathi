"""Outbound HTTP logging for the shared HTTPX client and Firebase's Requests transport."""

import asyncio
import logging
from contextlib import suppress
from functools import wraps
from time import perf_counter
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from requests.adapters import HTTPAdapter

from app.core.request_logging import elapsed, event


def target(method, url):
    parsed = urlsplit(str(url))
    # Only the host is safe for arbitrary SDK URLs; paths may contain UIDs or tokens.
    return {"method": method, "host": parsed.hostname, "outbound_id": str(uuid4())}


def completed(fields, start, status):
    event("http.outbound.completed", **fields, status=status, duration_ms=elapsed(start))


def failed(fields, start, error):
    # Never include exception messages: HTTP errors often embed URLs or credentials.
    # Superseded voice turns and shutdown cancel requests intentionally. Preserve
    # cancellation propagation, but do not report it as a provider failure.
    cancelled = isinstance(error, asyncio.CancelledError)
    event(
        "http.outbound.cancelled" if cancelled else "http.outbound.failed",
        level=logging.INFO if cancelled else logging.ERROR,
        **fields,
        duration_ms=elapsed(start),
        error_type=type(error).__name__,
    )


class LoggingTransport(httpx.AsyncBaseTransport):
    def __init__(self, transport=None):
        self.transport = transport or httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request):
        fields = target(request.method, request.url)
        start = perf_counter()
        event("http.outbound.started", **fields)
        response = None
        try:
            response = await self.transport.handle_async_request(request)
            # These API calls are buffered JSON; include response-body transfer failures/timing.
            await response.aread()
        except BaseException as error:
            if response is not None:
                with suppress(Exception):
                    await response.aclose()
            failed(fields, start, error)
            raise
        completed(fields, start, response.status_code)
        return response

    async def aclose(self):
        await self.transport.aclose()


def instrument_requests():
    """Install once per process; includes SDK-owned sessions without private Firebase APIs.

    HTTPAdapter is the Requests network boundary. Its built-in connection retries
    are reported as one call; redirects produce separate calls. Cache hits do not
    reach this boundary and therefore do not emit outbound network events.
    """
    original = HTTPAdapter.send
    if getattr(original, "ride_saathi_logged", False):
        return

    @wraps(original)
    def send(self, request, *args, **kwargs):
        fields = target(request.method, request.url)
        start = perf_counter()
        event("http.outbound.started", **fields)
        try:
            response = original(self, request, *args, **kwargs)
            # Firebase uses buffered requests; include the body transfer in these logs.
            if not kwargs.get("stream", args[0] if args else False):
                _ = response.content
        except BaseException as error:
            failed(fields, start, error)
            raise
        completed(fields, start, response.status_code)
        return response

    send.ride_saathi_logged = True
    HTTPAdapter.send = send
