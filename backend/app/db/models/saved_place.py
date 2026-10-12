from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, JSON, text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base, now


class PlaceRow(Base):
    __tablename__ = "saved_places"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[UUID | None] = mapped_column()
    type: Mapped[str] = mapped_column(String(6))
    label: Mapped[str] = mapped_column(String(60))
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    formatted_address: Mapped[str] = mapped_column(String(1024))
    latitude: Mapped[float]
    longitude: Mapped[float]
    deleted: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        Index("saved_places_one_home_per_user", "user_id", unique=True,
              postgresql_where=text("type = 'HOME'"), sqlite_where=text("type = 'HOME'")),
        Index("saved_places_client_id_uq", "user_id", "client_id", unique=True),
        Index("saved_places_user_type_order", "user_id", "type", "created_at", "id"),
        CheckConstraint("type IN ('HOME','CUSTOM')"),
        CheckConstraint("type != 'HOME' OR (label = 'Home' AND deleted = false)"),
        CheckConstraint("latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180"),
        CheckConstraint("length(trim(label)) BETWEEN 1 AND 60"),
        CheckConstraint("length(trim(formatted_address)) BETWEEN 1 AND 1024"),
    )
