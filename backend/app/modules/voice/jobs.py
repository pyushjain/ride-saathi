"""Short, fenced transactions for the worker. External calls belong outside these."""

from datetime import timedelta
from uuid import uuid4

from sqlalchemy import or_, select

from app.db.base import now
from app.db.models.voice_session import TERMINAL, VoiceJobRow, VoiceSessionRow
from app.modules.voice.service import request_stop

LEASE_SECONDS = 20


class LeaseLost(Exception):
    pass


def sweep(factory):
    """Deadlines also apply to queued sessions when every bot slot is occupied."""
    with factory.begin() as db:
        rows = db.scalars(
            select(VoiceSessionRow)
            .where(VoiceSessionRow.status.not_in(TERMINAL))
            .with_for_update(skip_locked=True)
        )
        stamp = now()
        for row in rows:
            enforce_deadlines(row, stamp)


def claim(factory):
    stamp = now()
    with factory.begin() as db:
        job = db.scalar(
            select(VoiceJobRow)
            .where(
                ~VoiceJobRow.done,
                VoiceJobRow.available_at <= stamp,
                or_(
                    VoiceJobRow.lease_until.is_(None), VoiceJobRow.lease_until <= stamp
                ),
            )
            .order_by(VoiceJobRow.available_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if job is None:
            return None
        # Each claim gets a new ownership token; stale workers cannot update this job.
        job.owner = uuid4()
        job.lease_until = stamp + timedelta(seconds=LEASE_SECONDS)
        job.heartbeat_at = stamp
        job.attempts += 1
        row = db.get(VoiceSessionRow, job.session_id, with_for_update=True)
        # A previous child may still exist. Reclaim for cleanup, never restart the conversation.
        if job.launched:
            from app.modules.voice.turns import reconcile

            reconcile(db, row.id)
            from app.modules.agent.repository import cancel_session
            cancel_session(db, row.id)
            if row.status not in TERMINAL and row.status != "STOPPING":
                request_stop(row, "WORKER_LOST")
        return job.session_id, job.owner


def update(factory, session_id, owner, operation=None, *, renew=False):
    with factory.begin() as db:
        job = db.get(VoiceJobRow, session_id, with_for_update=True)
        stamp = now()
        # Check ownership and expiry under the row lock before every worker mutation.
        if job is None or job.owner != owner or job.done or job.lease_until <= stamp:
            raise LeaseLost()
        if renew:
            job.heartbeat_at = stamp
            job.lease_until = stamp + timedelta(seconds=LEASE_SECONDS)
        row = db.get(VoiceSessionRow, session_id, with_for_update=True)
        enforce_deadlines(row, stamp)
        if operation:
            operation(row, job)
        return row


def enforce_deadlines(row, stamp):
    if row.status in TERMINAL:
        return
    if stamp >= row.expires_at:
        request_stop(row, "MAX_DURATION", "EXPIRED")
        # Daily enforces this deadline independently, even during provider outages.
        finish(row, row.terminal_status or "EXPIRED")
    elif row.status in ("CREATED", "STARTING") and stamp >= row.created_at + timedelta(
        seconds=60
    ):
        request_stop(row, "STARTUP_TIMEOUT")
    elif row.status == "READY" and stamp >= row.bot_ready_at + timedelta(seconds=60):
        request_stop(row, "USER_NO_SHOW", "ENDED")
    elif (
        row.status == "ACTIVE"
        and row.disconnected_at
        and stamp >= row.disconnected_at + timedelta(seconds=30)
    ):
        request_stop(row, "USER_DISCONNECTED", "ENDED")


def finish(row, terminal=None):
    if row.status not in TERMINAL:
        row.status = terminal or row.terminal_status or "ENDED"
        row.ended_at = now()
        row.updated_at = row.ended_at
        row.user_present = False


def provisioned(url):
    def apply(row, job):
        if row.status == "CREATED":
            row.transport_room_url = url
            row.status = "STARTING"
            row.updated_at = now()

    return apply


def mark_launched(row, job):
    if row.status == "STARTING":
        if job.launched:
            raise LeaseLost()
        # Persist before spawning: a crash in between fails safely instead of duplicating bots.
        job.launched = True


def bot_event(kind):
    def apply(row, job):
        if row.status in TERMINAL or row.status == "STOPPING":
            return
        stamp = now()
        if kind == "ready" and row.bot_ready_at is None:
            row.bot_ready_at = stamp
            row.status = "READY"
        elif kind == "user_joined":
            row.user_present = True
            row.disconnected_at = None
        elif kind == "user_left":
            row.user_present = False
            row.disconnected_at = row.disconnected_at or stamp
        elif kind == "failed":
            request_stop(row, "BOT_FAILED")
        # Join callbacks can arrive in either order; ACTIVE requires both bot and user.
        if (
            row.bot_ready_at
            and row.user_present
            and row.status in ("STARTING", "READY", "ACTIVE")
        ):
            row.status = "ACTIVE"
            row.started_at = row.started_at or stamp
        row.updated_at = stamp

    return apply


def stop(reason, terminal="FAILED"):
    return lambda row, job: request_stop(row, reason, terminal)


def retry(row, job):
    job.owner = None
    job.lease_until = None
    job.available_at = now() + timedelta(seconds=min(2 ** min(job.attempts, 6), 30))


def cleanup_retry(row, job):
    job.cleanup_attempts += 1
    retry(row, job)


def cleaned(row, job):
    from sqlalchemy.orm import object_session

    from app.modules.voice.turns import reconcile

    reconcile(object_session(row), row.id)
    from app.modules.agent.repository import cancel_session
    cancel_session(object_session(row), row.id)
    finish(row)
    job.done = True
    job.owner = None
    job.lease_until = None
