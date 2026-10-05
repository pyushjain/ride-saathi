from fastapi import Request
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, status, code, message, details=None, headers=None):
        self.status, self.code, self.message = status, code, message
        self.details, self.headers = details, headers or {}


def error_response(request: Request, error: ApiError):
    body = {
        "code": error.code,
        "message": error.message,
        "request_id": request.state.request_id,
    }
    if error.details is not None:
        body["details"] = error.details
    return JSONResponse(
        {"error": body},
        status_code=error.status,
        headers={
            **error.headers,
            "X-Request-ID": request.state.request_id,
            "Cache-Control": "no-store",
        },
    )
