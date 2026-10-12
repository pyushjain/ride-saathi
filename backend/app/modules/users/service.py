from datetime import datetime, UTC
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.db.base import now
from app.db.models.user import UserRow
from app.errors import ApiError
from .claims import trusted_claims


def require_user(db, uid):
    user = db.scalar(select(UserRow).where(UserRow.firebase_uid == uid).with_for_update())
    if user is None:
        raise ApiError(404, "USER_NOT_FOUND", "Bootstrap required.")
    return user


def bootstrap(db, claims, language):
    with db.begin():
        row = db.scalar(select(UserRow).where(UserRow.firebase_uid == claims["uid"]).with_for_update())
        if row is None:
            try:
                with db.begin_nested():
                    row = UserRow(firebase_uid=claims["uid"], preferred_language=language, **trusted_claims(claims))
                    db.add(row)
                    db.flush()
            except IntegrityError:
                row = require_user(db, claims["uid"])
        else:
            for key, value in trusted_claims(claims).items():
                setattr(row, key, value)
            row.last_seen_at = now()
        db.flush()
        return row


def update(db, uid, values):
    with db.begin():
        user = require_user(db, uid)
        for key, value in values.items():
            setattr(user, key, value)
        user.updated_at = now()
        db.flush()
        return user


def user_json(row):
    return {key: ((value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)) if isinstance(value := getattr(row, key), datetime) else value) for key in (
        "id", "email", "email_verified", "display_name", "photo_url", "preferred_language",
        "onboarding_step", "onboarding_completed_at", "created_at", "updated_at", "last_seen_at")}
