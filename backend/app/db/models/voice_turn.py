"""Turn outcomes and recording metadata; partial hypotheses are never persisted."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, now

TURN_TERMINAL = frozenset({"FINALIZED", "FAILED", "CANCELLED"})


class VoiceTurnRow(Base):
    __tablename__ = "voice_turns"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("voice_sessions.id"))
    sequence: Mapped[int] = mapped_column()
    speaker: Mapped[str] = mapped_column(String(9), default="USER")
    state: Mapped[str] = mapped_column(String(32))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    transcript: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(2))
    end_reason: Mapped[str | None] = mapped_column(String(40))
    error_code: Mapped[str | None] = mapped_column(String(40))
    audio_status: Mapped[str] = mapped_column(String(12), default="PENDING")
    audio_storage_key: Mapped[str | None] = mapped_column(String(512))
    audio_storage_provider: Mapped[str | None] = mapped_column(String(32))
    audio_storage_bucket: Mapped[str | None] = mapped_column(String(128))
    audio_duration_ms: Mapped[int] = mapped_column(default=0)
    stt_provider: Mapped[str | None] = mapped_column(String(32))
    stt_confidence: Mapped[float | None] = mapped_column(Float)
    response_id: Mapped[UUID | None] = mapped_column(ForeignKey("voice_agent_responses.id"), unique=True)
    generation: Mapped[int | None] = mapped_column()
    tts_provider: Mapped[str | None] = mapped_column(String(32))
    tts_voice: Mapped[str | None] = mapped_column(String(100))
    tts_style: Mapped[str | None] = mapped_column(String(32))
    tts_rate: Mapped[int | None] = mapped_column()
    # Full snapshots carry increasing revisions so retries cannot undo newer outcomes.
    revision: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    __table_args__ = (
        Index("voice_turn_sequence_uq", "session_id", "sequence", unique=True),
        CheckConstraint("sequence > 0 AND revision > 0"),
        CheckConstraint("speaker IN ('USER','ASSISTANT')"),
        CheckConstraint("state IN ('CAPTURING','WAITING_FOR_FINAL_TRANSCRIPT','SYNTHESIZING','SPEAKING','FINALIZED','FAILED','CANCELLED')"),
        CheckConstraint("language IN ('en','hi','te')"),
        CheckConstraint("ended_at IS NULL OR ended_at >= started_at"),
        CheckConstraint("state IN ('CAPTURING','SYNTHESIZING','SPEAKING') OR ended_at IS NOT NULL"),
        CheckConstraint("audio_duration_ms >= 0 AND audio_duration_ms <= 60300"),
        CheckConstraint("stt_confidence IS NULL OR (stt_confidence >= 0 AND stt_confidence <= 1)"),
        CheckConstraint("audio_status IN ('PENDING','UPLOADED','FAILED','SKIPPED')"),
        CheckConstraint("(audio_status = 'UPLOADED') = (audio_storage_key IS NOT NULL)"),
    )


class TTSLimitRow(Base):
    __tablename__ = 'voice_tts_limits'
    scope: Mapped[str] = mapped_column(String(80), primary_key=True)
    window: Mapped[int] = mapped_column(BigInteger)
    count: Mapped[int] = mapped_column()
