"""Lifetime of shared HTTP and database resources."""

from contextlib import asynccontextmanager

import httpx

from app.integrations.daily import DailyClient
from app.integrations.http_logging import LoggingTransport
from app.integrations.places.registry import create_providers


@asynccontextmanager
async def lifespan(app):
    settings = app.state.settings
    async with httpx.AsyncClient(
        timeout=settings.places_timeout, follow_redirects=False, transport=LoggingTransport()
    ) as client:
        app.state.providers = (
            app.state.provider_overrides
            if app.state.provider_overrides is not None
            else create_providers(settings, client)
        )
        app.state.daily = app.state.daily_override or (
            DailyClient(settings.daily_key, client) if settings.daily_key else None
        )
        yield
    if app.state.session_factory:
        app.state.session_factory.kw["bind"].dispose()
