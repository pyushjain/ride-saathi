from typing import Annotated, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, BeforeValidator, model_validator


def trim(value):
    return value.strip() if isinstance(value, str) else value


Name = Annotated[str, BeforeValidator(trim), Field(strict=True, min_length=1, max_length=80)]
Label = Annotated[str, BeforeValidator(trim), Field(strict=True, min_length=1, max_length=60)]
Address = Annotated[str, BeforeValidator(trim), Field(strict=True, min_length=1, max_length=1024)]
Language = Literal["en", "hi", "te"]
Step = Literal["profile", "home", "saved_places", "completed"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class Bootstrap(Model):
    preferred_language: Language


class Profile(Model):
    display_name: Name


class Transition(Model):
    onboarding_step: Step


class Location(Model):
    formatted_address: Address
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class CreatePlace(Location):
    client_id: UUID
    label: Label
    aliases: list[Label] = Field(default_factory=list, max_length=20)


class UpdatePlace(Model):
    label: Label | None = None
    aliases: list[Label] | None = Field(default=None, max_length=20)
    formatted_address: Address | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)

    @model_validator(mode="before")
    @classmethod
    def validate_group(cls, data):
        if not isinstance(data, dict) or not data or any(v is None for v in data.values()):
            raise ValueError("Nonempty non-null update required")
        group = {"formatted_address", "latitude", "longitude"}
        if group & data.keys() and not group <= data.keys():
            raise ValueError("Address and coordinates must be supplied together")
        return data


class LegacyPlace(CreatePlace):
    is_home: bool = False


class LegacyImport(Model):
    snapshot_id: UUID
    display_name: Name | None = None
    places: list[LegacyPlace] = Field(max_length=100)
