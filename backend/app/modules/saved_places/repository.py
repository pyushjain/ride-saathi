"""All saved-place queries are scoped to owner and resource type."""

from sqlalchemy import delete, select

from app.db.models.saved_place import PlaceRow


def home(db, user_id):
    return db.scalar(select(PlaceRow).where(PlaceRow.user_id == user_id, PlaceRow.type == "HOME"))


def custom(db, user_id, place_id):
    return db.scalar(
        select(PlaceRow)
        .where(PlaceRow.id == place_id, PlaceRow.user_id == user_id, PlaceRow.type == "CUSTOM")
        .with_for_update()
    )


def customs(db, user_id):
    return db.scalars(
        select(PlaceRow)
        .where(PlaceRow.user_id == user_id, PlaceRow.type == "CUSTOM")
        .order_by(PlaceRow.created_at, PlaceRow.id)
    ).all()


def delete_custom(db, user_id, place_id):
    return db.scalar(
        delete(PlaceRow)
        .where(PlaceRow.id == place_id, PlaceRow.user_id == user_id, PlaceRow.type == "CUSTOM")
        .returning(PlaceRow.id)
    )
