from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from app.core.errors import ApiError, error_response


async def api_error(request, error):
    return error_response(request, error)


async def invalid(request, error):
    errors = error.errors()
    malformed = any(e["type"] == "json_invalid" for e in errors)
    details = [
        {"field": ".".join(map(str, e["loc"])) or "body", "reason": "Invalid or missing value."}
        for e in errors
    ]
    return error_response(
        request,
        ApiError(
            400 if malformed else 422,
            "INVALID_JSON" if malformed else "VALIDATION_ERROR",
            "Malformed JSON syntax." if malformed else "Request validation failed.",
            details,
        ),
    )


async def http_error(request, error):
    code = {404: "ROUTE_NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(
        error.status_code, "INTERNAL_ERROR"
    )
    return error_response(
        request,
        ApiError(
            error.status_code,
            code,
            "Route not found." if error.status_code == 404 else "Method not allowed.",
            headers=error.headers,
        ),
    )


def register_exception_handlers(app):
    app.add_exception_handler(ApiError, api_error)
    app.add_exception_handler(RequestValidationError, invalid)
    app.add_exception_handler(HTTPException, http_error)
