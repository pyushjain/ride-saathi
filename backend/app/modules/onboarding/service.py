"""Only this service transitions existing onboarding state."""

from app.core.errors import ApiError
from app.db.base import now
from app.modules.saved_places import repository as repo
from app.modules.users.service import require_user


def onboarding(db, uid, target):
    with db.begin():
        user = require_user(db, uid, lock=True)
        if user.onboarding_step == "completed":
            if target != "completed":
                raise ApiError(
                    409, "ONBOARDING_ALREADY_COMPLETED", "Completed onboarding cannot reopen."
                )
            return user
        missing = []
        if target != "profile" and not (user.display_name or "").strip():
            missing.append({"field": "display_name", "reason": "A saved name is required."})
        if target in ("saved_places", "completed") and repo.home(db, user.id) is None:
            missing.append({"field": "home", "reason": "A saved Home is required."})
        if missing:
            raise ApiError(
                409, "ONBOARDING_PREREQUISITE_MISSING", "Onboarding prerequisites missing.", missing
            )
        if target != user.onboarding_step:
            user.onboarding_step = target
            user.updated_at = now()
            if target == "completed":
                user.onboarding_completed_at = user.updated_at
        return user
