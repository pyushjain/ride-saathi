"""Initial V1 users, owned saved places, and provider session bindings."""
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    for statement in Path(__file__).with_name("0001.sql").read_text().split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade():
    op.drop_table("place_sessions")
    op.drop_table("saved_places")
    op.drop_table("users")
