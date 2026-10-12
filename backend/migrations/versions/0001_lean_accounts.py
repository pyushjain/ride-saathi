"""Lean account schema only: users and saved_places. Independent of V1 history."""
from alembic import op
import sqlalchemy as sa

revision = "0001_lean_accounts"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("firebase_uid", sa.String(128), nullable=False),
        sa.Column("email", sa.String(320)), sa.Column("email_verified", sa.Boolean(), nullable=False),
        sa.Column("display_name", sa.String(80)), sa.Column("photo_url", sa.String(2048)),
        sa.Column("preferred_language", sa.String(2), nullable=False),
        sa.Column("onboarding_step", sa.String(12), nullable=False),
        sa.Column("onboarding_completed_at", sa.DateTime(timezone=True)),
        sa.Column("imported_snapshots", sa.JSON(), nullable=False),
        *[sa.Column(k, sa.DateTime(timezone=True), nullable=False) for k in ("created_at", "updated_at", "last_seen_at")],
        sa.CheckConstraint("preferred_language IN ('en','hi','te')"),
        sa.CheckConstraint("onboarding_step IN ('profile','home','saved_places','completed')"),
        sa.CheckConstraint("(onboarding_step = 'completed') = (onboarding_completed_at IS NOT NULL)"),
        sa.CheckConstraint("display_name IS NULL OR (length(trim(display_name)) BETWEEN 1 AND 80)"))
    op.create_index("users_firebase_uid_uq", "users", ["firebase_uid"], unique=True)
    op.create_table("saved_places",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Uuid()), sa.Column("type", sa.String(6), nullable=False),
        sa.Column("label", sa.String(60), nullable=False), sa.Column("aliases", sa.JSON(), nullable=False),
        sa.Column("formatted_address", sa.String(1024), nullable=False),
        sa.Column("latitude", sa.Double(), nullable=False), sa.Column("longitude", sa.Double(), nullable=False),
        sa.Column("deleted", sa.Boolean(), nullable=False),
        *[sa.Column(k, sa.DateTime(timezone=True), nullable=False) for k in ("created_at", "updated_at")],
        sa.CheckConstraint("type IN ('HOME','CUSTOM')"),
        sa.CheckConstraint("type != 'HOME' OR (label = 'Home' AND deleted = false)"),
        sa.CheckConstraint("latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180"),
        sa.CheckConstraint("length(trim(label)) BETWEEN 1 AND 60"),
        sa.CheckConstraint("length(trim(formatted_address)) BETWEEN 1 AND 1024"))
    op.create_index("saved_places_one_home_per_user", "saved_places", ["user_id"], unique=True,
                    postgresql_where=sa.text("type = 'HOME'"), sqlite_where=sa.text("type = 'HOME'"))
    op.create_index("saved_places_client_id_uq", "saved_places", ["user_id", "client_id"], unique=True)
    op.create_index("saved_places_user_type_order", "saved_places", ["user_id", "type", "created_at", "id"])


def downgrade():
    op.drop_table("saved_places")
    op.drop_table("users")
