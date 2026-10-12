from app.db.base import now
from app.errors import ApiError
from app.modules.saved_places.service import home
from app.modules.users.service import require_user


def transition(db, uid, target):
    with db.begin():
        user = require_user(db, uid)
        if user.onboarding_step == "completed" and target != "completed":
            raise ApiError(409, "ONBOARDING_ALREADY_COMPLETED", "Completed onboarding cannot reopen.")
        if target != "profile" and not (user.display_name or "").strip():
            raise ApiError(409, "ONBOARDING_PREREQUISITE_MISSING", "A saved name is required.")
        if target in ("saved_places", "completed") and home(db, user.id) is None:
            raise ApiError(409, "ONBOARDING_PREREQUISITE_MISSING", "A saved Home is required.")
        user.onboarding_step = target
        user.updated_at = now()
        if target == "completed" and user.onboarding_completed_at is None:
            user.onboarding_completed_at = now()
        db.flush()
        return user
