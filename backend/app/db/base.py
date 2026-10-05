"""Shared ORM metadata and backend clock."""

from datetime import UTC, datetime

from sqlalchemy.orm import DeclarativeBase


def now():
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass
