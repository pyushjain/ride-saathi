from fastapi import APIRouter
from app.modules.users.router import Identity, Database
from app.modules.users.schemas import Transition
from app.modules.users.service import user_json
from .service import transition

router = APIRouter(prefix="/v1/user/onboarding")


@router.put("")
def move(data: Transition, claims: Identity, db: Database):
    return user_json(transition(db, claims["uid"], data.onboarding_step))
