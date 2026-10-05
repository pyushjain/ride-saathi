from fastapi import APIRouter

from app.core.security import Identity
from app.db.dependencies import DB
from app.modules.onboarding import schemas as s
from app.modules.onboarding import service as services

router = APIRouter()


@router.put("/user/onboarding", response_model=s.Onboarding, operation_id="setUserOnboarding")
def onboarding(body: s.SetOnboardingRequest, claims: Identity, db: DB):
    return services.onboarding(db, claims["uid"], body.onboarding_step)
