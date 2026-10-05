from fastapi import APIRouter, Response

from app.core.security import Identity
from app.db.dependencies import DB
from app.modules.users import schemas as s
from app.modules.users import service as services

router = APIRouter()


@router.post("/user", response_model=s.User, operation_id="bootstrapUser")
def bootstrap(body: s.BootstrapUserRequest, response: Response, claims: Identity, db: DB):
    user, created = services.bootstrap(db, claims, body.preferred_language)
    response.status_code = 201 if created else 200
    return user


@router.patch("/user/profile", response_model=s.User, operation_id="updateUserProfile")
def profile(body: s.UpdateProfileRequest, claims: Identity, db: DB):
    return services.update_user(db, claims["uid"], body.model_dump())


@router.patch("/user/preferences", response_model=s.User, operation_id="updateUserPreferences")
def preferences(body: s.UpdatePreferencesRequest, claims: Identity, db: DB):
    return services.update_user(db, claims["uid"], body.model_dump())
