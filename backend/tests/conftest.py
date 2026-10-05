import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.core.security import unauthenticated
from app.main import create_app


@pytest.fixture
def factory():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip(
            "Set TEST_DATABASE_URL to a disposable PostgreSQL database for integration tests"
        )
    engine = create_engine(url)
    schema = "test_" + uuid4().hex
    with engine.begin() as db:
        db.execute(text(f'CREATE SCHEMA "{schema}"'))
    scoped = engine.execution_options(schema_translate_map={None: schema})
    with scoped.begin() as connection:
        connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
        config = Config()
        config.set_main_option("script_location", str(Path(__file__).parents[1] / "migrations"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    yield sessionmaker(scoped, expire_on_commit=False)
    with engine.begin() as db:
        db.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
    engine.dispose()


class FakeProvider:
    def __init__(self, provider):
        self.provider = provider
        self.calls = []

    async def autocomplete(self, **kwargs):
        self.calls.append(kwargs)
        return {"provider": self.provider, "suggestions": [], "attributions": []}


LOCATION = {
    "provider": "ola",
    "provider_place_id": " opaque ID ",
    "formatted_address": " Hyderabad ",
    "latitude": 17.4,
    "longitude": 78.4,
}


@pytest.fixture
def client(factory):
    def verify(token):
        if token in ("invalid", "revoked", "disabled"):
            raise unauthenticated()
        return {
            "uid": token,
            "email": token + "@example.com",
            "name": "Firebase name",
            "email_verified": True,
        }

    app = create_app(
        Settings(global_rpm=10000, ip_rpm=10000, user_rpm=10000),
        factory,
        verify,
        {"ola": FakeProvider("ola")},
    )
    with TestClient(app) as test_client:
        yield test_client


def auth(uid="alice"):
    return {"Authorization": "Bearer " + uid}


def bootstrap(client, uid="alice"):
    return client.post("/v1/user", json={"preferred_language": "te"}, headers=auth(uid))
