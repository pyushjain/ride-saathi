from uuid import UUID
from fastapi import APIRouter, Response
from app.errors import ApiError
from app.modules.users.router import Identity, Database
from app.modules.users.schemas import CreatePlace, UpdatePlace, Location
from app.modules.users.service import require_user
from . import service

router = APIRouter(prefix="/v1/user")


@router.get("/home")
def home(claims: Identity, db: Database):
    with db.begin():
        user = require_user(db, claims["uid"])
        row = service.home(db, user.id)
        if row is None:
            raise ApiError(404, "HOME_NOT_FOUND", "Home has not been saved.")
        return service.place_json(row)


@router.put("/home")
def put_home(data: Location, claims: Identity, db: Database):
    return service.place_json(service.save_home(db, claims["uid"], data))


@router.get("/saved-places")
def list_places(claims: Identity, db: Database):
    with db.begin():
        user = require_user(db, claims["uid"])
        return {"places": [service.place_json(row) for row in service.rows(db, user.id) if row.type == "CUSTOM"]}


@router.post("/saved-places", status_code=201)
def create(data: CreatePlace, claims: Identity, db: Database):
    return service.place_json(service.create(db, claims["uid"], data))


@router.patch("/saved-places/{place_id}")
def update(place_id: UUID, data: UpdatePlace, claims: Identity, db: Database):
    return service.place_json(service.update(db, claims["uid"], place_id, data))


@router.delete("/saved-places/{place_id}", status_code=204)
def delete(place_id: UUID, claims: Identity, db: Database):
    service.delete(db, claims["uid"], place_id)
    return Response(status_code=204)
