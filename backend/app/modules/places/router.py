from typing import Annotated

from fastapi import APIRouter, Query, Request
from starlette.concurrency import run_in_threadpool

from app.core.security import Identity
from app.db.dependencies import DB
from app.modules.places import schemas as s
from app.modules.places import service as services

router = APIRouter()


@router.get(
    "/places/autocomplete", response_model=s.AutocompleteResponse, operation_id="autocompletePlaces"
)
async def autocomplete(
    request: Request, query: Annotated[s.AutocompleteQuery, Query()], claims: Identity, db: DB
):
    state = request.app.state
    language = await run_in_threadpool(services.lookup_language, db, claims["uid"], query.language)
    bias = (query.latitude, query.longitude, query.radius_m)
    return await services.lookup(
        state.providers,
        "ola",
        state.settings.places_timeout,
        query=query.q,
        language=language,
        bias=bias,
        limit=query.limit,
    )
