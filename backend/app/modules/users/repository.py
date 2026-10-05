from sqlalchemy import select

from app.db.models.user import UserRow


def user_by_uid(db, uid, lock=False):
    query = select(UserRow).where(UserRow.firebase_uid == uid)
    return db.scalar(query.with_for_update() if lock else query)
