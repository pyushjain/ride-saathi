"""No-op aware timestamped assignments shared by mutation services."""

from app.db.base import now


def assign(row, values):
    if any(getattr(row, key) != value for key, value in values.items()):
        for key, value in values.items():
            setattr(row, key, value)
        row.updated_at = now()
