from typing import Annotated
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.auth.firebase import identity
from app.db.session import database
from . import schemas, service
from app.modules.saved_places import service as places

Identity = Annotated[dict, Depends(identity)]
Database = Annotated[Session, Depends(database)]
router = APIRouter(prefix="/v1/user")


@router.post("")
def bootstrap(data: schemas.Bootstrap, claims: Identity, db: Database):
    return service.user_json(service.bootstrap(db, claims, data.preferred_language))


@router.get("")
def read(claims: Identity, db: Database):
    with db.begin():
        return service.user_json(service.require_user(db, claims["uid"]))


@router.patch("/profile")
def profile(data: schemas.Profile, claims: Identity, db: Database):
    return service.user_json(service.update(db, claims["uid"], data.model_dump()))


@router.patch("/preferences")
def preferences(data: schemas.Bootstrap, claims: Identity, db: Database):
    return service.user_json(service.update(db, claims["uid"], data.model_dump()))


@router.post("/import")
def import_legacy(data: schemas.LegacyImport, claims: Identity, db: Database):
    return places.import_legacy(db, claims["uid"], data)
