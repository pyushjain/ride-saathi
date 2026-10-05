from datetime import datetime
from typing import Literal

from app.core.schemas import Model

Step = Literal["profile", "home", "saved_places", "completed"]


class SetOnboardingRequest(Model):
    onboarding_step: Step


class Onboarding(SetOnboardingRequest):
    onboarding_completed_at: datetime | None
