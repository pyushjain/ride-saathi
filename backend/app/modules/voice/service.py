import hashlib
import json
from datetime import timedelta
from uuid import uuid4

from app.core.errors import ApiError
from app.db.base import now
from app.db.models.voice_session import TERMINAL, VoiceJobRow, VoiceSessionRow
from app.modules.users.service import require_user
from app.modules.voice import repository as repo


def closed():
    return ApiError(
        409,
        "VOICE_SESSION_CLOSED",
        "Session closed. Start again with a fresh location and key.",
    )


def admit(db, uid, key, body):
    location = body.location.model_dump(mode="json")
    # Normalize numeric equivalents before hashing (e.g. 0 and -0.0).
    for field in ("latitude", "longitude", "accuracy_m"):
        location[field] = float(location[field]) or 0.0
    digest = hashlib.sha256(
        json.dumps(location, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    with db.begin():
        # Serialize admission per user so concurrent keys cannot create two live sessions.
        user = require_user(db, uid, lock=True)
        if user.onboarding_completed_at is None:
            raise ApiError(
                409,
                "ONBOARDING_INCOMPLETE",
                "Complete onboarding before starting voice.",
            )
        # Resolve retries before checking location age: an accepted snapshot stays valid.
        row = repo.by_key(db, user.id, key)
        if row:
            if row.request_hash != digest:
                raise ApiError(
                    409,
                    "IDEMPOTENCY_CONFLICT",
                    "This key belongs to a different request.",
                )
            if (
                row.status in TERMINAL
                or row.status == "STOPPING"
                or row.expires_at <= now()
            ):
                raise closed()
            return row, False
        if repo.live_for_user(db, user.id):
            raise ApiError(
                409,
                "VOICE_SESSION_ALREADY_ACTIVE",
                "End the existing voice session first.",
            )
        stamp = now()
        age = (stamp - body.location.captured_at).total_seconds()
        if not -30 <= age <= 120:
            raise ApiError(
                422,
                "VALIDATION_ERROR",
                "A fresh device location is required.",
                [
                    {
                        "field": "body.location.captured_at",
                        "reason": "Outside the permitted time window.",
                    }
                ],
            )
        session_id = uuid4()
        # Snapshot language and location once; retries must not change the bot context.
        row = VoiceSessionRow(
            id=session_id,
            user_id=user.id,
            language=user.preferred_language,
            location=location,
            idempotency_key=key,
            request_hash=digest,
            transport_room_name="rs-" + session_id.hex,
            expires_at=stamp + timedelta(minutes=10),
            created_at=stamp,
            updated_at=stamp,
        )
        db.add(row)
        db.flush()
        # Commit the session and job together so accepted work survives an API crash.
        db.add(VoiceJobRow(session_id=row.id))
        return row, True


def get_owned(db, uid, session_id, *, end=False):
    with db.begin():
        user = require_user(db, uid)
        row = repo.owned(db, user.id, session_id, lock=end)
        if row is None:
            raise ApiError(404, "VOICE_SESSION_NOT_FOUND", "Voice session not found.")
        if end:
            request_stop(row, "USER_ENDED", "ENDED")
            finish(row)
        return row


def request_stop(row, reason, terminal="FAILED"):
    # Preserve the first stop reason; cleanup or hard expiry finalizes the session.
    if row.status not in TERMINAL and row.status != "STOPPING":
        row.status = "STOPPING"
        row.terminal_status = terminal
        row.end_reason = reason
        row.updated_at = now()


def finish(row, terminal=None):
    # Session admission is independent of the durable provider-cleanup job.
    if row.status not in TERMINAL:
        row.status = terminal or row.terminal_status or "ENDED"
        row.ended_at = now()
        row.updated_at = row.ended_at
        row.user_present = False
