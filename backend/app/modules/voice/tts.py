"""Atomic cross-worker TTS admission; audio and provider I/O never run in this transaction."""
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert

from app.db.models.voice_turn import TTSLimitRow
from app.modules.agent import repository as repo


def admit(factory, session_id, owner, response, settings):
    with factory.begin() as db:
        repo.lease(db, session_id, owner)
        session, state = repo.state(db, session_id)
        if state.generation != response['generation']:
            return 'TTS_SUPERSEDED'
        # Lock global first, then user, consistently across workers. Fixed UTC-minute windows.
        window = db.scalar(text("SELECT floor(extract(epoch FROM clock_timestamp()) / 60)::bigint"))
        scopes = [('global', settings.tts_global_rate_limit_per_minute),
                  (str(session.user_id), settings.tts_rate_limit_per_minute)]
        rows = []
        for scope, limit in scopes:
            db.execute(insert(TTSLimitRow).values(scope=scope, window=window, count=0).on_conflict_do_nothing())
            row = db.get(TTSLimitRow, scope, with_for_update=True)
            if row.window == window and row.count >= limit:
                return 'TTS_RATE_LIMITED'
            rows.append(row)
        for row in rows:
            row.count = row.count + 1 if row.window == window else 1
            row.window = window
        return None
