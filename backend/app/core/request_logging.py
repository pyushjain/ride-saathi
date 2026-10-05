"""Structured request events with an explicit allowlist of non-sensitive fields."""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from time import perf_counter
from uuid import uuid4

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
logger = logging.getLogger("ride_saathi.requests")


class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps(
            {
                "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
                "level": record.levelname,
                **record.event_fields,
            },
            ensure_ascii=True,
        )


def configure_request_logging():
    if not any(getattr(handler, "ride_saathi_json", False) for handler in logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.ride_saathi_json = True
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    # These libraries otherwise emit full URLs (including Ola's API key).
    for name in ("httpx", "httpcore", "urllib3", "requests", "cachecontrol"):
        logging.getLogger(name).setLevel(logging.CRITICAL + 1)


def event(name, *, level=logging.INFO, **fields):
    logger.log(
        level,
        name,
        extra={
            "event_fields": {
                "event": name,
                "request_id": request_id.get(),
                **fields,
            }
        },
    )


def elapsed(start):
    return round((perf_counter() - start) * 1000, 2)


class RequestLoggingMiddleware:
    """Outer ASGI middleware: includes policy failures and complete response sends."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        correlation = str(uuid4())
        scope.setdefault("state", {})["request_id"] = correlation
        token = request_id.set(correlation)
        start = perf_counter()
        status = None
        failure = None
        event("http.inbound.started", method=scope["method"])

        async def logged_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, logged_send)
        except BaseException as error:
            failure = type(error).__name__
            raise
        finally:
            # Route templates omit user-supplied IDs/paths; unknown paths are never logged.
            route = scope.get("route")
            event(
                "http.inbound.failed" if failure else "http.inbound.completed",
                level=logging.ERROR if failure or (status and status >= 500) else logging.INFO,
                method=scope["method"],
                route=getattr(route, "path", "unmatched"),
                operation=getattr(route, "operation_id", None),
                status=status,
                duration_ms=elapsed(start),
                error_type=failure,
            )
            request_id.reset(token)
