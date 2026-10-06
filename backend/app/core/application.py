"""Application factory and dependency wiring only."""

from fastapi import FastAPI

from app.api.openapi import register_openapi
from app.api.router import register_routes
from app.core.config import Settings
from app.core.exception_handlers import register_exception_handlers
from app.core.lifespan import lifespan
from app.core.limits import Limiter
from app.core.middleware import policy
from app.core.request_logging import RequestLoggingMiddleware, configure_request_logging
from app.db.session import session_factory
from app.integrations.firebase import verify_firebase
from app.integrations.http_logging import instrument_requests


def create_app(
    settings=None, factory=None, verify_token=None, providers=None, daily=None
):
    configure_request_logging()
    instrument_requests()
    settings = settings or Settings()
    app = FastAPI(title="Ride Saathi API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.session_factory = factory or (
        session_factory(settings.database_url) if settings.database_url else None
    )
    app.state.verify_token = verify_token or verify_firebase
    app.state.provider_overrides = providers
    app.state.daily_override = daily
    app.state.limiter = Limiter()
    register_routes(app)
    app.middleware("http")(policy)
    app.add_middleware(RequestLoggingMiddleware)
    register_exception_handlers(app)
    register_openapi(app)
    return app
