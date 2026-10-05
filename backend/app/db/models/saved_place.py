from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, now


class PlaceRow(Base):
    __tablename__ = "saved_places"

    # Place Details
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(6))
    label: Mapped[str] = mapped_column(String(60))

    # Place Provider Details
    provider: Mapped[str] = mapped_column(String(32))
    provider_place_id: Mapped[str] = mapped_column(String(512))

    # Location Details
    formatted_address: Mapped[str] = mapped_column(String(1024))
    latitude: Mapped[float]
    longitude: Mapped[float]

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    __table_args__ = (
        Index(
            "saved_places_one_home_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("type = 'HOME'"),
            sqlite_where=text("type = 'HOME'"),
        ),
        Index("saved_places_user_type_order", "user_id", "type", "created_at", "id"),
        CheckConstraint("type IN ('HOME','CUSTOM')"),
        CheckConstraint("type != 'HOME' OR label = 'Home'"),
        CheckConstraint(
            "latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180"
        ),
        CheckConstraint("length(trim(label)) BETWEEN 1 AND 60"),
        CheckConstraint("length(trim(formatted_address)) BETWEEN 1 AND 1024"),
        CheckConstraint(
            "length(trim(provider_place_id)) > 0 AND length(provider_place_id) <= 512"
        ),
        CheckConstraint("provider IN ('google','ola')"),
    )
