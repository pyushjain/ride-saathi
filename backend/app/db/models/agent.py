"""Durable agent state and outcomes; worker lease plus generation fence every commit."""

from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, now


class ConversationRow(Base):
    __tablename__ = 'voice_conversations'
    session_id: Mapped[UUID] = mapped_column(ForeignKey('voice_sessions.id'), primary_key=True)
    revision: Mapped[int] = mapped_column(default=0)
    generation: Mapped[int] = mapped_column(default=0)
    speech_sequence: Mapped[int] = mapped_column(default=0)
    current_input_id: Mapped[UUID | None]
    phase: Mapped[str] = mapped_column(String(32), default='AWAITING_DESTINATION')
    candidates: Mapped[list] = mapped_column(JSON, default=list)
    selected: Mapped[dict | None] = mapped_column(JSON)
    confirmation_id: Mapped[UUID | None]
    location: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AgentInputRow(Base):
    __tablename__ = 'voice_agent_inputs'
    # Deliberately not a FK to voice_turns: STT metadata writes are best effort and asynchronous.
    id: Mapped[UUID] = mapped_column(primary_key=True)
    session_id: Mapped[UUID] = mapped_column(ForeignKey('voice_sessions.id'), index=True)
    generation: Mapped[int]
    sequence: Mapped[int | None]
    kind: Mapped[str] = mapped_column(String(12))
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default='PENDING')
    model: Mapped[str | None] = mapped_column(String(128))
    prompt_version: Mapped[str] = mapped_column(String(32), default='ride-v1')
    error_code: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AgentResponseRow(Base):
    __tablename__ = 'voice_agent_responses'
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(ForeignKey('voice_sessions.id'))
    input_id: Mapped[UUID] = mapped_column(ForeignKey('voice_agent_inputs.id'), unique=True)
    revision: Mapped[int]
    generation: Mapped[int]
    result: Mapped[dict] = mapped_column(JSON)
    delivered: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('session_id', 'revision'),)


class HandoffRow(Base):
    __tablename__ = 'voice_handoffs'
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(ForeignKey('voice_sessions.id'), index=True)
    input_id: Mapped[UUID] = mapped_column(ForeignKey('voice_agent_inputs.id'), unique=True)
    generation: Mapped[int]
    payload: Mapped[dict] = mapped_column(JSON)
    active: Mapped[bool] = mapped_column(default=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MemoryRow(Base):
    __tablename__ = 'ride_memories'
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    label: Mapped[str] = mapped_column(String(180))
    place: Mapped[dict] = mapped_column(JSON)
    source_id: Mapped[UUID] = mapped_column(ForeignKey('voice_agent_inputs.id'))
    evidence: Mapped[int] = mapped_column(default=1)
    contradictions: Mapped[int] = mapped_column(default=0)
    confidence: Mapped[float] = mapped_column(default=0.5)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list | None] = mapped_column(Vector(1536))
    embedding_model: Mapped[str | None] = mapped_column(String(128))
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (UniqueConstraint('source_id', 'kind', 'label'),)


class LearningJobRow(Base):
    __tablename__ = 'ride_learning_jobs'
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey('voice_agent_inputs.id'), unique=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey('users.id'))
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default='PENDING')
    attempts: Mapped[int] = mapped_column(default=0)
    owner: Mapped[UUID | None]
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(40))
    __table_args__ = (Index('ride_learning_pending', 'status', 'available_at'),)
