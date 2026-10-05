from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BeforeValidator, Field

from app.core.schemas import Language, Model, trim
from app.modules.onboarding.schemas import Onboarding

Name = Annotated[str, BeforeValidator(trim), Field(strict=True, min_length=1, max_length=80)]


class BootstrapUserRequest(Model):
    preferred_language: Language


class UpdateProfileRequest(Model):
    display_name: Name


class UpdatePreferencesRequest(BootstrapUserRequest):
    pass


class User(Onboarding):
    id: UUID
    email: str | None
    email_verified: bool
    display_name: str | None
    photo_url: str | None
    preferred_language: Language
    created_at: datetime
    updated_at: datetime
    last_seen_at: datetime
