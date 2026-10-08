"""Agent decisions are proposals. Only the state reducer authorizes actions."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from app.core.schemas import Model
from app.modules.places.schemas import Attribution, Latitude, Longitude
from app.modules.voice.schemas import Location

Intent = Literal['REQUEST_DESTINATION', 'CHANGE_DESTINATION', 'SELECT_CANDIDATE',
                 'CONFIRM_DESTINATION', 'REJECT_DESTINATION', 'CANCEL_REQUEST',
                 'REPEAT', 'HELP', 'UNSUPPORTED']
Phase = Literal['AWAITING_DESTINATION', 'AWAITING_SELECTION', 'AWAITING_CONFIRMATION',
                'WAITING_FOR_LOCATION', 'HANDOFF_READY']
Code = Literal['ASK_DESTINATION', 'CHOOSE_PLACE', 'CONFIRM_PLACE', 'LOCATION_REQUIRED',
               'HANDOFF_READY', 'CANCELLED', 'HELP', 'UNSUPPORTED', 'NO_PLACES',
               'PROVIDER_UNAVAILABLE', 'PLEASE_REPEAT']


class Candidate(Model):
    ref: Annotated[str, Field(min_length=1, max_length=80)]
    provider: Literal['ola']
    provider_place_id: Annotated[str, Field(min_length=1, max_length=512)]
    name: Annotated[str, Field(min_length=1, max_length=180)]
    formatted_address: Annotated[str, Field(min_length=1, max_length=1024)]
    latitude: Latitude
    longitude: Longitude
    attributions: list[Attribution] = []
    resolved: bool = False


class Decision(Model):
    intent: Intent
    place_ref: Annotated[str, Field(max_length=80)] | None
    # Queries are not locations and cannot be substituted for provider results.
    query: Annotated[str, Field(max_length=200)] | None


class SearchArgs(Model):
    query: Annotated[str, Field(min_length=2, max_length=200)]


class DetailsArgs(Model):
    place_ref: Annotated[str, Field(min_length=1, max_length=80)]


class HandoffArgs(Model):
    pass


class Action(Model):
    action: Literal['SELECT_CANDIDATE', 'CONFIRM_DESTINATION', 'REJECT_DESTINATION', 'CANCEL_REQUEST']
    expected_revision: Annotated[int, Field(strict=True, ge=0)]
    place_ref: Annotated[str, Field(max_length=80)] | None = None


class LocationUpdate(Model):
    location: Location


class HistoryQuery(Model):
    after_revision: Annotated[int, Field(ge=0)] = 0
    limit: Annotated[int, Field(ge=1, le=100)] = 50


class Handoff(Model):
    id: UUID
    provider: Literal['uber'] = 'uber'
    app_url: str
    web_url: str
    expires_at: datetime
    pickup: Location
    destination: Candidate


class AgentResponse(Model):
    id: UUID
    input_id: UUID
    generation: int
    revision: int
    code: Code
    text: str
    candidates: list[Candidate]
    handoff: Handoff | None
    created_at: datetime


class Conversation(Model):
    session_id: UUID
    revision: int
    generation: int
    phase: Phase
    processing: bool
    selected: Candidate | None
    candidates: list[Candidate]
    responses: list[AgentResponse]
    next_after_revision: int | None
    active_handoff: Handoff | None


class ActionAccepted(Model):
    input_id: UUID
    generation: int
    revision: int


class SpeechEvent(Model):
    event: Literal['agent_started', 'agent_final', 'agent_aborted']
    turn_id: UUID
    sequence: Annotated[int, Field(strict=True, gt=0)]
    transcript: Annotated[str, Field(max_length=16000)] | None = None
