import asyncio

import httpx
from pydantic import ValidationError

from app.core.errors import ApiError
from app.modules.places.errors import unavailable, upstream
from app.modules.places.schemas import AutocompleteResponse
from app.modules.users.service import require_user


def lookup_language(db, uid, language):
    with db.begin():
        user = require_user(db, uid, lock=False)
        return language or user.preferred_language


async def lookup(registry, provider, timeout, **kwargs):
    adapter = registry.get(provider)
    if adapter is None:
        raise unavailable()
    try:
        async with asyncio.timeout(timeout):
            data = await adapter.autocomplete(**kwargs)
        if data["provider"] != provider:
            raise upstream()
        unique, seen = [], set()
        for suggestion in data["suggestions"]:
            if suggestion["provider"] != provider:
                raise upstream()
            key = suggestion["provider_place_id"]
            if key not in seen:
                seen.add(key)
                unique.append(suggestion)
        data["suggestions"] = unique[: kwargs["limit"]]
        return AutocompleteResponse.model_validate(data)
    except (TimeoutError, httpx.TimeoutException):
        raise ApiError(504, "PLACES_TIMEOUT", "Places request timed out.") from None
    except (httpx.HTTPError, ValidationError, KeyError, ValueError, TypeError, AttributeError):
        raise upstream() from None
