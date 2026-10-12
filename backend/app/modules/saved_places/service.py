from datetime import datetime, UTC
from sqlalchemy import select
from app.db.base import now
from app.db.models.saved_place import PlaceRow
from app.errors import ApiError
from app.modules.users.service import require_user


def rows(db, user_id):
    return list(db.scalars(select(PlaceRow).where(PlaceRow.user_id == user_id, PlaceRow.deleted == False)
                           .order_by(PlaceRow.created_at, PlaceRow.id)))


def home(db, user_id):
    return db.scalar(select(PlaceRow).where(PlaceRow.user_id == user_id, PlaceRow.type == "HOME"))


def owned(db, user_id, place_id):
    row = db.scalar(select(PlaceRow).where(PlaceRow.id == place_id, PlaceRow.user_id == user_id, PlaceRow.deleted == False))
    if row is None or row.type == "HOME":
        raise ApiError(404, "PLACE_NOT_FOUND", "Saved place not found.")
    return row


def place_json(row):
    return {key: ((value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)) if isinstance(value := getattr(row, key), datetime) else value) for key in ("id", "client_id", "label", "aliases", "formatted_address", "latitude", "longitude", "created_at", "updated_at")}


def create(db, uid, data):
    with db.begin():
        user = require_user(db, uid)
        previous = db.scalar(select(PlaceRow).where(PlaceRow.user_id == user.id, PlaceRow.client_id == data.client_id))
        if previous is not None:
            if previous.type != "CUSTOM":
                raise ApiError(409, "CLIENT_ID_CONFLICT", "This creation identifier is already in use.")
            if previous.deleted:
                raise ApiError(409, "PLACE_DELETED", "This creation was already deleted.")
            return previous
        row = PlaceRow(user_id=user.id, type="CUSTOM", **data.model_dump())
        db.add(row)
        db.flush()
        return row


def save_home(db, uid, data):
    with db.begin():
        user = require_user(db, uid)
        row = home(db, user.id)
        if row is None:
            row = PlaceRow(user_id=user.id, type="HOME", label="Home", **data.model_dump())
            db.add(row)
        else:
            for key, value in data.model_dump().items():
                setattr(row, key, value)
            row.updated_at = now()
        db.flush()
        return row


def update(db, uid, place_id, data):
    with db.begin():
        user = require_user(db, uid)
        row = owned(db, user.id, place_id)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(row, key, value)
        row.updated_at = now()
        db.flush()
        return row


def delete(db, uid, place_id):
    with db.begin():
        user = require_user(db, uid)
        row = db.scalar(select(PlaceRow).where(PlaceRow.id == place_id, PlaceRow.user_id == user.id))
        if row is None or row.type == "HOME":
            raise ApiError(404, "PLACE_NOT_FOUND", "Saved place not found.")
        # Tombstone retains client_id to stop an ambiguous create retry resurrecting it.
        row.deleted = True
        row.updated_at = now()


def import_legacy(db, uid, data):
    with db.begin():
        user = require_user(db, uid)
        snapshot = str(data.snapshot_id)
        if snapshot in user.imported_snapshots:
            return {"imported": 0, "preserved": 0, "already_imported": True}
        existing = rows(db, user.id)
        imported = preserved = 0
        if not user.display_name and data.display_name:
            user.display_name = data.display_name
        for item in data.places:
            # Never replace cloud Home or duplicate an existing named location.
            conflict = any((item.is_home and row.type == "HOME") or
                           (row.formatted_address == item.formatted_address and
                            row.latitude == item.latitude and row.longitude == item.longitude and
                            row.label.casefold() == item.label.casefold()) for row in existing)
            retry = db.scalar(select(PlaceRow).where(PlaceRow.user_id == user.id, PlaceRow.client_id == item.client_id))
            if conflict or retry is not None:
                preserved += 1
                continue
            values = item.model_dump(exclude={"is_home"})
            if item.is_home:
                values["label"] = "Home"
            row = PlaceRow(user_id=user.id, type="HOME" if item.is_home else "CUSTOM", **values)
            db.add(row)
            db.flush()
            existing.append(row)
            imported += 1
        user.imported_snapshots = [*user.imported_snapshots, snapshot]
        user.updated_at = now()
        db.flush()
        return {"imported": imported, "preserved": preserved, "already_imported": False}
