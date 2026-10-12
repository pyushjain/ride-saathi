from alembic.config import Config
from alembic import command
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session
from app.db.session import engine
from app.modules.users.service import bootstrap


def test_upgrade_downgrade_and_schema(tmp_path, monkeypatch):
    url = "sqlite:///" + str(tmp_path / "migration.sqlite")
    monkeypatch.setenv("DATABASE_URL", url)
    engine.cache_clear()
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    db_engine = create_engine(url)
    assert set(inspect(db_engine).get_table_names()) == {"users", "saved_places", "alembic_version"}
    assert not {"provider", "provider_place_id"} & {c["name"] for c in inspect(db_engine).get_columns("saved_places")}
    with Session(db_engine, expire_on_commit=False) as db:
        assert bootstrap(db, {"uid": "migrated"}, "en").onboarding_step == "profile"
    command.check(config)
    command.downgrade(config, "base")
    assert inspect(db_engine).get_table_names() == ["alembic_version"]
    command.upgrade(config, "head")
    db_engine.dispose()
    engine.cache_clear()
