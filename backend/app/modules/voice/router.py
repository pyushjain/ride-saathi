import asyncio
from time import monotonic
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from app.core.errors import ApiError
from app.core.security import Identity
from app.db.base import now
from app.db.dependencies import DB
from app.db.models.voice_session import TERMINAL
from app.integrations.daily import DailyError
from app.modules.voice import schemas as s
from app.modules.voice import service, turns

router = APIRouter(prefix="/voice/sessions", tags=["Voice"])


@router.post("", response_model=s.SessionCredentials, operation_id="createVoiceSession")
async def create(
    body: s.CreateSession,
    claims: Identity,
    db: DB,
    request: Request,
    response: Response,
    idempotency_key: Annotated[UUID, Header()],
):
    daily = request.app.state.daily
    if daily is None:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Voice is not configured.")
    row, created = await run_in_threadpool(
        service.admit, db, claims["uid"], idempotency_key, body
    )
    # Admission is already committed. Wait only for the room; the bot joins asynchronously.
    deadline = monotonic() + request.app.state.settings.voice_provision_wait
    while True:
        row = await run_in_threadpool(service.get_owned, db, claims["uid"], row.id)
        if (
            row.status in TERMINAL
            or row.status == "STOPPING"
            or row.expires_at <= now()
        ):
            raise service.closed()
        if row.transport_room_url:
            break
        # A timeout leaves the durable job running; the same key resumes this session.
        if monotonic() >= deadline:
            raise ApiError(
                503,
                "VOICE_SESSION_PENDING",
                "Session accepted; retry with the same key.",
                {"session_id": str(row.id)},
                {"Retry-After": "2"},
            )
        await asyncio.sleep(0.1)
    # Replays mint a fresh user token without extending the original session expiry.
    try:
        token = await daily.token(
            row.transport_room_name, row.expires_at, "user-" + row.id.hex
        )
    except DailyError:
        raise ApiError(
            503,
            "SERVICE_UNAVAILABLE",
            "Meeting credentials unavailable; retry the same key.",
            {"session_id": str(row.id)},
            {"Retry-After": "2"},
        ) from None
    # Ending or expiry may race with the provider call; recheck before returning credentials.
    row = await run_in_threadpool(service.get_owned, db, claims["uid"], row.id)
    if row.status in TERMINAL or row.status == "STOPPING" or row.expires_at <= now():
        raise service.closed()
    response.status_code = 201 if created else 200
    return s.SessionCredentials(
        id=row.id,
        status=row.status,
        transport=s.Transport(
            room_url=row.transport_room_url, token=token, expires_at=row.expires_at
        ),
    )


@router.get(
    "/{session_id}", response_model=s.SessionStatus, operation_id="getVoiceSession"
)
def get(session_id: UUID, claims: Identity, db: DB):
    return service.get_owned(db, claims["uid"], session_id)


@router.post(
    "/{session_id}/end", response_model=s.SessionStatus, operation_id="endVoiceSession"
)
def end(
    session_id: UUID, body: s.EndSession, claims: Identity, db: DB, response: Response
):
    row = service.get_owned(db, claims["uid"], session_id, end=True)
    response.status_code = 200 if row.status in TERMINAL else 202
    return row


@router.get(
    "/{session_id}/turns", response_model=turns.TurnPage, operation_id="listVoiceTurns"
)
def list_turns(
    session_id: UUID,
    claims: Identity,
    db: DB,
    query: Annotated[turns.TurnQuery, Query()],
):
    return turns.history(
        db, claims["uid"], session_id, query.after_sequence, query.limit
    )


# Agent endpoints share the voice session's Firebase ownership boundary.
from app.modules.agent import repository as agent_repo  # noqa: E402
from app.modules.agent import schemas as agent_schemas  # noqa: E402


def require_agent(request):
    if not request.app.state.settings.voice_agent_enabled:
        raise ApiError(503, 'AGENT_DISABLED', 'The ride agent is not enabled.')


@router.put('/{session_id}/location', response_model=agent_schemas.ActionAccepted,
            operation_id='updateVoiceLocation')
def update_location(session_id: UUID, body: agent_schemas.LocationUpdate, claims: Identity,
                    db: DB, request: Request):
    require_agent(request)
    return agent_repo.update_location(db, claims['uid'], session_id, body)


@router.get('/{session_id}/conversation', response_model=agent_schemas.Conversation,
            operation_id='getVoiceConversation')
def conversation(session_id: UUID, claims: Identity, db: DB, request: Request,
                 query: Annotated[agent_schemas.HistoryQuery, Query()]):
    require_agent(request)
    return agent_repo.history(db, claims['uid'], session_id, query)


@router.post('/{session_id}/actions', response_model=agent_schemas.ActionAccepted,
             operation_id='submitVoiceAction', status_code=202)
def submit_action(session_id: UUID, body: agent_schemas.Action, claims: Identity, db: DB,
                  request: Request, idempotency_key: Annotated[UUID, Header()]):
    require_agent(request)
    return agent_repo.action(db, claims['uid'], session_id, idempotency_key, body)
