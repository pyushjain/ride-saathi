"""Persist turn outcomes and independently completed recordings."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "voice_turns",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("session_id", sa.Uuid(), sa.ForeignKey("voice_sessions.id"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.String(9), nullable=False),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("transcript", sa.Text()),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column("end_reason", sa.String(40)),
        sa.Column("error_code", sa.String(40)),
        sa.Column("audio_status", sa.String(12), nullable=False),
        sa.Column("audio_storage_key", sa.String(512)),
        sa.Column("audio_storage_provider", sa.String(32)),
        sa.Column("audio_storage_bucket", sa.String(128)),
        sa.Column("audio_duration_ms", sa.Integer(), nullable=False),
        sa.Column("stt_provider", sa.String(32), nullable=False),
        sa.Column("stt_confidence", sa.Float()),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("sequence > 0 AND revision > 0"),
        sa.CheckConstraint("speaker IN ('USER','ASSISTANT')"),
        sa.CheckConstraint("state IN ('CAPTURING','WAITING_FOR_FINAL_TRANSCRIPT','FINALIZED','FAILED','CANCELLED')"),
        sa.CheckConstraint("language IN ('en','hi','te')"),
        sa.CheckConstraint("ended_at IS NULL OR ended_at >= started_at"),
        sa.CheckConstraint("state = 'CAPTURING' OR ended_at IS NOT NULL"),
        sa.CheckConstraint("audio_duration_ms >= 0 AND audio_duration_ms <= 60300"),
        sa.CheckConstraint("stt_confidence IS NULL OR (stt_confidence >= 0 AND stt_confidence <= 1)"),
        sa.CheckConstraint("audio_status IN ('PENDING','UPLOADED','FAILED')"),
        sa.CheckConstraint("(audio_status = 'UPLOADED') = (audio_storage_key IS NOT NULL)"),
    )
    op.create_index("voice_turn_sequence_uq", "voice_turns", ["session_id", "sequence"], unique=True)


def downgrade():
    op.drop_table("voice_turns")
