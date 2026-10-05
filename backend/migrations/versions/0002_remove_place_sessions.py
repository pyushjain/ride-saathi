"""Remove unused provider session storage."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_index("ix_place_sessions_expires_at", table_name="place_sessions")
    op.drop_table("place_sessions")


def downgrade():
    op.create_table(
        "place_sessions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "token"),
    )
    op.create_index("ix_place_sessions_expires_at", "place_sessions", ["expires_at"])
