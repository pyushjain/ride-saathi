"""Voice lifecycle and durable worker ownership. Credentials are never stored."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, now

TERMINAL = frozenset({"ENDED", "FAILED", "EXPIRED"})


class VoiceSessionRow(Base):
    __tablename__ = "voice_sessions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # Language and location are the admission snapshot passed to the bot.
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="CREATED")
    language: Mapped[str] = mapped_column(String(2))
    location: Mapped[dict] = mapped_column(JSON)

    idempotency_key: Mapped[UUID] = mapped_column(nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64))

    # The deterministic room name lets provisioning recover after a lost Daily response.
    transport_provider: Mapped[str] = mapped_column(String(16), default="daily")
    transport_room_name: Mapped[str] = mapped_column(String(64), unique=True)
    transport_room_url: Mapped[str | None] = mapped_column(String(2048))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    bot_ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_present: Mapped[bool] = mapped_column(default=False)
    disconnected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_reason: Mapped[str | None] = mapped_column(String(64))
    # Intended outcome while STOPPING; status becomes terminal after cleanup or hard expiry.
    terminal_status: Mapped[str | None] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    __table_args__ = (
        Index("voice_user_key_uq", "user_id", "idempotency_key", unique=True),
        # STOPPING still reserves the user until cleanup succeeds or hard expiry is reached.
        Index(
            "voice_one_live_user_uq",
            "user_id",
            unique=True,
            postgresql_where=text("status NOT IN ('ENDED','FAILED','EXPIRED')"),
        ),
        CheckConstraint(
            "status IN ('CREATED','STARTING','READY','ACTIVE','STOPPING','ENDED','FAILED','EXPIRED')"
        ),
        CheckConstraint("language IN ('en','hi','te')"),
        CheckConstraint("transport_provider = 'daily'"),
        CheckConstraint("expires_at > created_at"),
        CheckConstraint("started_at IS NULL OR started_at >= created_at"),
        CheckConstraint("ended_at IS NULL OR ended_at >= created_at"),
        CheckConstraint("(status IN ('ENDED','FAILED','EXPIRED')) = (ended_at IS NOT NULL)"),
        CheckConstraint(
            "terminal_status IS NULL OR terminal_status IN ('ENDED','FAILED','EXPIRED')"
        ),
    )


class VoiceJobRow(Base):
    __tablename__ = "voice_jobs"

    session_id: Mapped[UUID] = mapped_column(ForeignKey("voice_sessions.id"), primary_key=True)
    # A fresh token per claim fences out a supervisor whose lease has expired.
    owner: Mapped[UUID | None] = mapped_column()
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    attempts: Mapped[int] = mapped_column(default=0)
    cleanup_attempts: Mapped[int] = mapped_column(default=0)
    # This survives lease turnover and prevents a replacement worker spawning another bot.
    launched: Mapped[bool] = mapped_column(default=False)
    done: Mapped[bool] = mapped_column(default=False)

    __table_args__ = (
        Index("voice_jobs_pending", "available_at", postgresql_where=text("NOT done")),
    )
