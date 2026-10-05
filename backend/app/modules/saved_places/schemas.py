from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BeforeValidator, Field, model_validator

from app.core.schemas import Model, trim
from app.modules.places.schemas import Address, Latitude, Longitude, PlaceID, PlaceInput, Provider

Label = Annotated[str, BeforeValidator(trim), Field(strict=True, min_length=1, max_length=60)]


class CreateSavedPlaceRequest(PlaceInput):
    label: Label


class UpdateSavedPlaceRequest(Model):
    label: Label | None = None
    provider: Provider | None = None
    provider_place_id: PlaceID | None = None
    formatted_address: Address | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None

    @model_validator(mode="before")
    @classmethod
    def complete_group(cls, data):
        if not isinstance(data, dict) or not data or any(v is None for v in data.values()):
            raise ValueError("nonempty fields with non-null values required")
        group = set(PlaceInput.model_fields)
        if group & data.keys() and not group <= data.keys():
            raise ValueError("all five location fields must be supplied together")
        return data


class SavedPlace(CreateSavedPlaceRequest):
    id: UUID
    created_at: datetime
    updated_at: datetime


class SavedPlaceList(Model):
    places: list[SavedPlace]
