from app.core.errors import ApiError
from app.db.models.saved_place import PlaceRow
from app.db.updates import assign
from app.modules.saved_places import repository as repo
from app.modules.users.service import require_user


def put_home(db, uid, values):
    with db.begin():
        user = require_user(db, uid, lock=True)
        row = repo.home(db, user.id)
        created = row is None
        if created:
            row = PlaceRow(user_id=user.id, type="HOME", label="Home", **values)
            db.add(row)
        else:
            assign(row, values)
        db.flush()
        return row, created


def read_places(db, uid, is_home=False):
    with db.begin():
        user = require_user(db, uid)
        if is_home:
            row = repo.home(db, user.id)
            if row is None:
                raise ApiError(404, "HOME_NOT_FOUND", "Home not found.")
            return row
        return repo.customs(db, user.id)


def mutate_custom(db, uid, values=None, place_id=None, delete=False):
    with db.begin():
        user = require_user(db, uid)
        if delete:
            if repo.delete_custom(db, user.id, place_id) is None:
                raise place_missing()
            return None
        if place_id is None:
            row = PlaceRow(user_id=user.id, type="CUSTOM", **values)
            db.add(row)
        else:
            row = repo.custom(db, user.id, place_id)
            if row is None:
                raise place_missing()
            assign(row, values)
        db.flush()
        return row


def place_missing():
    return ApiError(404, "SAVED_PLACE_NOT_FOUND", "Saved place not found.")
