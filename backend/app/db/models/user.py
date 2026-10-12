from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Index, String, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, now


class UserRow(Base):
    __tablename__ = "users"

    # User Identity Details
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    firebase_uid: Mapped[str] = mapped_column(String(128), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320))
    email_verified: Mapped[bool] = mapped_column(default=False)
    display_name: Mapped[str | None] = mapped_column(String(80))
    photo_url: Mapped[str | None] = mapped_column(String(2048))

    # Preferred Language
    preferred_language: Mapped[str] = mapped_column(String(2))

    # Onboarding State
    onboarding_step: Mapped[str] = mapped_column(String(12), default="profile")
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    imported_snapshots: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    __table_args__ = (
        Index("users_firebase_uid_uq", "firebase_uid", unique=True),
        CheckConstraint("preferred_language IN ('en','hi','te')"),
        CheckConstraint(
            "onboarding_step IN ('profile','home','saved_places','completed')"
        ),
        CheckConstraint(
            "(onboarding_step = 'completed') = (onboarding_completed_at IS NOT NULL)"
        ),
        CheckConstraint(
            "display_name IS NULL OR (length(trim(display_name)) BETWEEN 1 AND 80)"
        ),
    )
