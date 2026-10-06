"""Durable voice sessions and worker jobs."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    # Keep DDL independent of ORM models so later model edits cannot change this migration.
    op.create_table(
        "voice_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column("location", sa.JSON(), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("transport_provider", sa.String(16), nullable=False),
        sa.Column("transport_room_name", sa.String(64), nullable=False, unique=True),
        sa.Column("transport_room_url", sa.String(2048)),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("bot_ready_at", sa.DateTime(timezone=True)),
        sa.Column("user_present", sa.Boolean(), nullable=False),
        sa.Column("disconnected_at", sa.DateTime(timezone=True)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("end_reason", sa.String(64)),
        sa.Column("terminal_status", sa.String(16)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('CREATED','STARTING','READY','ACTIVE','STOPPING','ENDED','FAILED','EXPIRED')"
        ),
        sa.CheckConstraint("language IN ('en','hi','te')"),
        sa.CheckConstraint("transport_provider = 'daily'"),
        sa.CheckConstraint("expires_at > created_at"),
        sa.CheckConstraint("started_at IS NULL OR started_at >= created_at"),
        sa.CheckConstraint("ended_at IS NULL OR ended_at >= created_at"),
        sa.CheckConstraint("(status IN ('ENDED','FAILED','EXPIRED')) = (ended_at IS NOT NULL)"),
        sa.CheckConstraint(
            "terminal_status IS NULL OR terminal_status IN ('ENDED','FAILED','EXPIRED')"
        ),
    )
    op.create_index(
        "voice_user_key_uq", "voice_sessions", ["user_id", "idempotency_key"], unique=True
    )
    op.create_index(
        "voice_one_live_user_uq",
        "voice_sessions",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status NOT IN ('ENDED','FAILED','EXPIRED')"),
    )
    op.create_table(
        "voice_jobs",
        sa.Column("session_id", sa.Uuid(), sa.ForeignKey("voice_sessions.id"), primary_key=True),
        sa.Column("owner", sa.Uuid()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True)),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("cleanup_attempts", sa.Integer(), nullable=False),
        sa.Column("launched", sa.Boolean(), nullable=False),
        sa.Column("done", sa.Boolean(), nullable=False),
    )
    op.create_index(
        "voice_jobs_pending", "voice_jobs", ["available_at"], postgresql_where=sa.text("NOT done")
    )


def downgrade():
    op.drop_table("voice_jobs")
    op.drop_table("voice_sessions")
