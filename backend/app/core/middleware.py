"""Request policy, early rate limits, request IDs, and last-resort error sanitization."""

import json
import re

from fastapi import Request
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as DatabaseTimeout
from starlette.routing import Match

from app.core.errors import ApiError, error_response


async def policy(request: Request, call_next):
    app = request.app
    settings = app.state.settings
    try:
        if request.url.path.startswith("/v1"):
            app.state.limiter.check("global", settings.global_rpm)
            app.state.limiter.check(
                "ip:" + (request.client.host if request.client else "unknown"), settings.ip_rpm
            )
            # Apply body/query rules to known operations only; preserve framework 404/405.
            known = any(route.matches(request.scope)[0] == Match.FULL for route in app.routes)
            if known:
                body = await request.body()
                if request.method in ("GET", "DELETE") and body:
                    raise ApiError(
                        422,
                        "VALIDATION_ERROR",
                        "Request body is not accepted.",
                        [{"field": "body", "reason": "must be absent"}],
                    )
                if request.method in ("POST", "PUT", "PATCH"):
                    if (
                        request.headers.get("content-type", "").split(";")[0].strip().lower()
                        != "application/json"
                    ):
                        raise ApiError(
                            415, "UNSUPPORTED_MEDIA_TYPE", "JSON writes require application/json."
                        )
                    if body:
                        try:
                            json.loads(
                                body, parse_constant=lambda _: (_ for _ in ()).throw(ValueError())
                            )
                        except (ValueError, UnicodeDecodeError):
                            raise ApiError(400, "INVALID_JSON", "Malformed JSON syntax.") from None
                # These operations validate allowed keys with strict Pydantic query models.
                accepts_query = request.url.path.startswith("/v1/places/") or (
                    request.method == "GET"
                    and re.fullmatch(r"/v1/voice/sessions/[^/]+/(?:turns|conversation)", request.url.path)
                )
                if not accepts_query and request.query_params:
                    raise ApiError(
                        422,
                        "VALIDATION_ERROR",
                        "Unknown query parameter.",
                        [
                            {"field": "query." + key, "reason": "not permitted"}
                            for key in request.query_params
                        ],
                    )
        response = await call_next(request)
    except ApiError as error:
        response = error_response(request, error)
    except (OperationalError, DatabaseTimeout):
        response = error_response(
            request, ApiError(503, "SERVICE_UNAVAILABLE", "Database unavailable.")
        )
    except Exception:
        response = error_response(
            request, ApiError(500, "INTERNAL_ERROR", "Unexpected application error.")
        )
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["Cache-Control"] = "no-store"
    return response
