import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from .errors import ApiError, error_response
from .modules.users.router import router as user_router
from .modules.onboarding.router import router as onboarding_router
from .modules.saved_places.router import router as saved_places_router

from .routes.places import router as places_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("ride-saathi")

app = FastAPI(title="Ride Saathi API", version="1", docs_url=None, redoc_url=None)


@app.middleware("http")
async def request_context(request: Request, call_next):
    """Attach and echo a request id and log only operational data.

    User addresses, coordinates, and search queries are intentionally not
    logged; upstream credentials never appear in logs.
    """
    request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:16]
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.info(
            "request path=%s status=500 latency_ms=%d request_id=%s",
            request.url.path, round((time.perf_counter() - start) * 1000), request_id,
        )
        raise
    response.headers["X-Request-Id"] = request_id
    logger.info(
        "request path=%s status=%d latency_ms=%d request_id=%s",
        request.url.path, response.status_code, round((time.perf_counter() - start) * 1000), request_id,
    )
    return response


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(places_router)

@app.exception_handler(ApiError)
async def api_error(request, error):
    return error_response(error)


@app.exception_handler(RequestValidationError)
async def validation_error(request, error):
    # No submitted values/tokens are echoed back in validation errors.
    return error_response(ApiError(400, "INVALID_REQUEST", "Invalid request."))


app.include_router(user_router)
app.include_router(onboarding_router)
app.include_router(saved_places_router)
