"""Validated child snapshots, fenced persistence, and public turn history."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator
from sqlalchemy import select, text

from app.core.errors import ApiError
from app.core.schemas import Language, Model
from app.db.base import now
from app.db.models.voice_session import VoiceJobRow, VoiceSessionRow
from app.db.models.voice_turn import TURN_TERMINAL, VoiceTurnRow
from app.modules.users.service import require_user
from app.modules.voice.jobs import LeaseLost

TurnState = Literal["CAPTURING", "WAITING_FOR_FINAL_TRANSCRIPT", "SYNTHESIZING", "SPEAKING", "FINALIZED", "FAILED", "CANCELLED"]
AudioStatus = Literal["PENDING", "UPLOADED", "FAILED", "SKIPPED"]
Code = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,39}$")]


class TurnSnapshot(Model):
    id: UUID
    session_id: UUID
    sequence: Annotated[int, Field(strict=True, gt=0)]
    revision: Annotated[int, Field(strict=True, gt=0)]
    speaker: Literal["USER", "ASSISTANT"] = "USER"
    state: TurnState
    started_at: AwareDatetime
    ended_at: AwareDatetime | None = None
    transcript: Annotated[str, Field(max_length=16000)] | None = None
    language: Language
    end_reason: Code | None = None
    error_code: Code | None = None
    audio_status: AudioStatus = "PENDING"
    audio_storage_key: Annotated[str, Field(max_length=512)] | None = None
    audio_storage_provider: Annotated[str, Field(max_length=32)] | None = None
    audio_storage_bucket: Annotated[str, Field(max_length=128)] | None = None
    audio_duration_ms: Annotated[int, Field(strict=True, ge=0, le=60300)] = 0
    stt_provider: Annotated[str, Field(pattern=r"^[a-z0-9_-]{1,32}$")] | None = None
    stt_confidence: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)] | None = None

    response_id: UUID | None = None
    generation: int | None = None
    tts_provider: Annotated[str, Field(max_length=32)] | None = None
    tts_voice: Annotated[str, Field(max_length=100)] | None = None
    tts_style: Annotated[str, Field(max_length=32)] | None = None
    tts_rate: int | None = None

    @model_validator(mode="after")
    def consistent(self):
        if self.ended_at and self.ended_at < self.started_at:
            raise ValueError("Invalid capture interval")
        if self.state not in {"CAPTURING", "SYNTHESIZING", "SPEAKING"} and self.ended_at is None:
            raise ValueError("Closed capture needs an end time")
        if (self.audio_status == "UPLOADED") != (self.audio_storage_key is not None):
            raise ValueError("Only uploaded audio has a storage key")
        if self.audio_status == "UPLOADED" and not (
            self.audio_storage_provider and self.audio_storage_bucket
        ):
            raise ValueError("Uploaded audio needs a storage location")
        if self.speaker == "USER" and self.state != "FINALIZED" and self.transcript is not None:
            raise ValueError("Only final transcripts are persisted")
        if self.speaker == "USER":
            if not self.stt_provider or self.response_id or self.tts_provider or self.state in {"SYNTHESIZING", "SPEAKING"}:
                raise ValueError("Invalid user turn metadata")
        elif (not self.response_id or self.generation is None or not self.tts_provider
              or not self.tts_voice or self.stt_provider is not None
              or self.state in {"CAPTURING", "WAITING_FOR_FINAL_TRANSCRIPT"}):
            raise ValueError("Invalid assistant turn metadata")
        return self


class TurnView(Model):
    id: UUID
    session_id: UUID
    sequence: int
    revision: int
    speaker: Literal["USER", "ASSISTANT"]
    state: TurnState
    started_at: datetime
    ended_at: datetime | None
    transcript: str | None
    language: Language
    end_reason: str | None
    error_code: str | None
    audio_status: AudioStatus
    audio_duration_ms: int
    stt_provider: str | None
    response_id: UUID | None = None
    generation: int | None = None
    tts_provider: Annotated[str, Field(max_length=32)] | None = None
    tts_voice: Annotated[str, Field(max_length=100)] | None = None
    tts_style: Annotated[str, Field(max_length=32)] | None = None
    tts_rate: int | None = None
    stt_confidence: float | None
    created_at: datetime
    updated_at: datetime


class TurnQuery(Model):
    after_sequence: Annotated[int, Field(ge=0)] = 0
    limit: Annotated[int, Field(ge=1, le=100)] = 50


class TurnPage(Model):
    turns: list[TurnView]
    next_after_sequence: int | None


def save(factory, session_id, owner, snapshot):
    """A whole snapshot makes audio/transcript completion order immaterial."""
    with factory.begin() as db:
        db.execute(text("SET LOCAL statement_timeout = '3s'"))
        db.execute(text("SET LOCAL lock_timeout = '1s'"))
        # Match the worker's lock order. Turn writes cannot outlive its ownership.
        job = db.get(VoiceJobRow, session_id, with_for_update=True)
        if not job or job.done or job.owner != owner or job.lease_until <= now():
            raise LeaseLost()
        session = db.get(VoiceSessionRow, session_id)
        if snapshot.session_id != session_id or snapshot.language != session.language:
            raise ValueError("Snapshot does not belong to this session")
        if snapshot.audio_storage_key and snapshot.audio_storage_key != (
            f"voice/{session.user_id}/{session_id}/{snapshot.speaker.lower()}/{snapshot.id}.opus"
        ):
            raise ValueError("Invalid audio key")
        if snapshot.speaker == 'ASSISTANT':
            from app.db.models.agent import AgentResponseRow
            response = db.get(AgentResponseRow, snapshot.response_id)
            if (not response or response.session_id != session_id or response.generation != snapshot.generation
                    or response.result['text'] != snapshot.transcript):
                raise ValueError('Assistant turn must reference its committed response')
        row = db.get(VoiceTurnRow, snapshot.id)
        if row and (row.session_id != session_id or row.sequence != snapshot.sequence or row.speaker != snapshot.speaker or row.response_id != snapshot.response_id):
            raise ValueError("Turn identity changed")
        if row and row.revision >= snapshot.revision:
            return
        if row and row.state in TURN_TERMINAL and snapshot.state != row.state:
            raise ValueError("Terminal turn cannot reopen")
        values = snapshot.model_dump()
        if row is None:
            db.add(VoiceTurnRow(**values))
        else:
            for key, value in values.items():
                setattr(row, key, value)
            row.updated_at = now()


def reconcile(db, session_id):
    """Memory-only work cannot be recovered after child shutdown or lease takeover."""
    for row in db.scalars(select(VoiceTurnRow).where(VoiceTurnRow.session_id == session_id)):
        changed = False
        if row.state not in TURN_TERMINAL:
            row.state, row.error_code = "CANCELLED", "WORKER_LOST"
            row.end_reason = row.end_reason or "WORKER_LOST"
            row.ended_at = row.ended_at or now()
            changed = True
        if row.audio_status == "PENDING":
            row.audio_status = "FAILED"
            changed = True
        if changed:
            row.revision += 1
            row.updated_at = now()


def history(db, uid, session_id, after_sequence, limit):
    with db.begin():
        user = require_user(db, uid)
        owned = db.scalar(select(VoiceSessionRow.id).where(
            VoiceSessionRow.id == session_id, VoiceSessionRow.user_id == user.id
        ))
        if owned is None:
            raise ApiError(404, "VOICE_SESSION_NOT_FOUND", "Voice session not found.")
        rows = list(db.scalars(select(VoiceTurnRow).where(
            VoiceTurnRow.session_id == session_id, VoiceTurnRow.sequence > after_sequence
        ).order_by(VoiceTurnRow.sequence).limit(limit + 1)))
        return TurnPage(
            turns=[TurnView.model_validate(row) for row in rows[:limit]],
            next_after_sequence=rows[limit - 1].sequence if len(rows) > limit else None,
        )
