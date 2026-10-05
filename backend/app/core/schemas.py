"""Common strict wire model and shared validation primitives."""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_serializer


def trim(value):
    return value.strip() if isinstance(value, str) else value


def opaque(value):
    if isinstance(value, str) and not value.strip():
        raise ValueError("must not be blank")
    return value


Language = Literal["en", "hi", "te"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    @field_serializer("*", when_used="json")
    def utc(self, value):
        if isinstance(value, datetime):
            return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return value
