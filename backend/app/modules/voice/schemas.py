from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator

from app.core.schemas import Language, Model
from app.modules.places.schemas import Latitude, Longitude

Status = Literal["CREATED", "STARTING", "READY", "ACTIVE", "STOPPING", "ENDED", "FAILED", "EXPIRED"]


class Location(Model):
    latitude: Latitude
    longitude: Longitude
    accuracy_m: Annotated[float, Field(strict=True, ge=0, le=200, allow_inf_nan=False)]
    captured_at: AwareDatetime

    @field_validator("captured_at", mode="before")
    @classmethod
    def capture_time_is_datetime(cls, value):
        # Reject numeric epochs rather than guessing Android seconds versus milliseconds.
        if not isinstance(value, (str, datetime)) or isinstance(value, str) and "T" not in value:
            raise ValueError("An ISO date-time with timezone is required")
        return value


class CreateSession(Model):
    location: Location


class EndSession(Model):
    pass


class Transport(Model):
    type: Literal["daily"] = "daily"
    room_url: str
    token: str
    expires_at: datetime


class SessionCredentials(Model):
    id: UUID
    status: Status
    transport: Transport


class SessionStatus(Model):
    """Public polling view; deliberately excludes credentials and location."""

    id: UUID
    status: Status
    language: Language
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    bot_ready_at: datetime | None
    started_at: datetime | None
    ended_at: datetime | None
    end_reason: str | None
