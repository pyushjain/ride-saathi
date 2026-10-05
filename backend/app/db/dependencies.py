"""Request-scoped sessions; services own transaction boundaries."""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.errors import ApiError


def database(request: Request):
    factory = request.app.state.session_factory
    if factory is None:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Database unavailable.")
    with factory() as session:
        yield session


DB = Annotated[Session, Depends(database)]
