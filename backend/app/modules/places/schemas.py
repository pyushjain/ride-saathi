import re
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, field_validator

from app.core.schemas import Language, Model, opaque, trim

Address = Annotated[str, BeforeValidator(trim), Field(strict=True, min_length=1, max_length=1024)]


Provider = Literal["ola"]


PlaceID = Annotated[str, BeforeValidator(opaque), Field(strict=True, min_length=1, max_length=512)]


Latitude = Annotated[float, Field(strict=True, ge=-90, le=90, allow_inf_nan=False)]


Longitude = Annotated[float, Field(strict=True, ge=-180, le=180, allow_inf_nan=False)]


class PlaceInput(Model):
    provider: Provider
    provider_place_id: PlaceID
    formatted_address: Address
    latitude: Latitude
    longitude: Longitude


class AutocompleteQuery(Model):
    q: Annotated[str, BeforeValidator(trim), Field(min_length=2, max_length=200)]
    language: Language | None = None
    latitude: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
    longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
    radius_m: Annotated[int, Field(ge=1, le=50000)] = 50000
    limit: Annotated[int, Field(ge=1, le=5)] = 5


class Attribution(Model):
    text: Annotated[str, Field(strict=True, min_length=1, max_length=2048)]
    url: Annotated[str, Field(strict=True, max_length=2048)] | None

    @field_validator("url")
    @classmethod
    def valid_uri(cls, value):
        if value is not None and (
            not value.isascii() or not re.fullmatch(r"[A-Za-z][A-Za-z0-9+.-]*:[^\s]+", value)
        ):
            raise ValueError("absolute URI required")
        return value


class PlaceSuggestion(Model):
    provider: Provider
    provider_place_id: PlaceID
    primary_text: Annotated[str, Field(strict=True, min_length=1, max_length=1024)]
    secondary_text: Annotated[str, Field(strict=True, max_length=2048)] | None
    formatted_address: Address
    latitude: Latitude
    longitude: Longitude


class AutocompleteResponse(Model):
    provider: Provider
    suggestions: Annotated[list[PlaceSuggestion], Field(max_length=5)]
    attributions: list[Attribution]
