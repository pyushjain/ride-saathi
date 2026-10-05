from sqlalchemy.exc import IntegrityError

from app.core.errors import ApiError
from app.db.base import now
from app.db.models.user import UserRow
from app.db.updates import assign
from app.modules.users import repository as repo
from app.modules.users.claims import optional_text, trusted_claims


def bootstrap(db, claims, language):
    with db.begin():
        row = repo.user_by_uid(db, claims["uid"], lock=True)
        created = False
        if row is None:
            try:
                with db.begin_nested():
                    row = UserRow(
                        firebase_uid=claims["uid"],
                        preferred_language=language,
                        display_name=optional_text(claims.get("name"), 80, strip=True),
                        **trusted_claims(claims),
                    )
                    db.add(row)
                    db.flush()
                created = True
            except IntegrityError:
                row = repo.user_by_uid(db, claims["uid"], lock=True)
                if row is None:
                    raise
        if not created:
            assign(row, trusted_claims(claims))
            row.last_seen_at = now()
        db.flush()
        return row, created


def require_user(db, uid, lock=False):
    row = repo.user_by_uid(db, uid, lock)
    if row is None:
        raise ApiError(404, "USER_NOT_FOUND", "Bootstrap required.")
    return row


def update_user(db, uid, values):
    with db.begin():
        user = require_user(db, uid, lock=True)
        assign(user, values)
        return user
