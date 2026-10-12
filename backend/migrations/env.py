from alembic import context
from app.db.session import engine
from app.db.base import Base
from app.db.models.user import UserRow
from app.db.models.saved_place import PlaceRow

if context.is_offline_mode():
    import os
    url = os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+psycopg://", 1)
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine().connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
