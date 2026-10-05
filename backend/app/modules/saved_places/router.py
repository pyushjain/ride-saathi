from uuid import UUID

from fastapi import APIRouter, Response

from app.core.security import Identity
from app.db.dependencies import DB
from app.modules.places.schemas import PlaceInput
from app.modules.saved_places import schemas as s
from app.modules.saved_places import service as services

router = APIRouter()


@router.get("/user/home", response_model=s.SavedPlace, operation_id="getUserHome")
def home(claims: Identity, db: DB):
    return services.read_places(db, claims["uid"], is_home=True)


@router.put("/user/home", response_model=s.SavedPlace, operation_id="putUserHome")
def put_home(body: PlaceInput, response: Response, claims: Identity, db: DB):
    row, created = services.put_home(db, claims["uid"], body.model_dump())
    response.status_code = 201 if created else 200
    return row


@router.get("/user/saved-places", response_model=s.SavedPlaceList, operation_id="listSavedPlaces")
def saved_places(claims: Identity, db: DB):
    return {"places": services.read_places(db, claims["uid"])}


@router.post(
    "/user/saved-places",
    response_model=s.SavedPlace,
    status_code=201,
    operation_id="createSavedPlace",
)
def create_place(body: s.CreateSavedPlaceRequest, claims: Identity, db: DB):
    return services.mutate_custom(db, claims["uid"], body.model_dump())


@router.patch(
    "/user/saved-places/{id}", response_model=s.SavedPlace, operation_id="updateSavedPlace"
)
def update_place(id: UUID, body: s.UpdateSavedPlaceRequest, claims: Identity, db: DB):
    return services.mutate_custom(db, claims["uid"], body.model_dump(exclude_unset=True), id)


@router.delete("/user/saved-places/{id}", status_code=204, operation_id="deleteSavedPlace")
def delete_place(id: UUID, claims: Identity, db: DB):
    services.mutate_custom(db, claims["uid"], place_id=id, delete=True)
    return Response(status_code=204)
