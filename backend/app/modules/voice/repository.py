from sqlalchemy import select

from app.db.models.voice_session import TERMINAL, VoiceSessionRow


def by_key(db, user_id, key):
    return db.scalar(
        select(VoiceSessionRow).where(
            VoiceSessionRow.user_id == user_id, VoiceSessionRow.idempotency_key == key
        )
    )


def live_for_user(db, user_id):
    return db.scalar(
        select(VoiceSessionRow.id).where(
            VoiceSessionRow.user_id == user_id, VoiceSessionRow.status.not_in(TERMINAL)
        )
    )


def owned(db, user_id, session_id, *, lock=False):
    query = (
        select(VoiceSessionRow)
        .where(VoiceSessionRow.user_id == user_id, VoiceSessionRow.id == session_id)
        # Polls reuse this DB session; refresh objects changed by the worker.
        .execution_options(populate_existing=True)
    )
    return db.scalar(query.with_for_update() if lock else query)
