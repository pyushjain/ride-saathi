import os
from functools import lru_cache
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from app.errors import ApiError


@lru_cache(maxsize=1)
def engine():
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise ApiError(503, "NOT_CONFIGURED", "Account database is not configured.")
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return create_engine(url, pool_pre_ping=True)


def database():
    try:
        with Session(engine(), expire_on_commit=False) as db:
            yield db
    except SQLAlchemyError:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Account database temporarily unavailable.") from None
