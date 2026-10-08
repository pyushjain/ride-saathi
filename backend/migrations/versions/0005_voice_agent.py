"""Durable ride-agent state, responses, handoffs, and pgvector memory."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("SELECT set_config('search_path', current_setting('search_path') || ', public', true)")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
    op.execute("""
        CREATE TABLE voice_conversations (
            session_id UUID NOT NULL,
            revision INTEGER NOT NULL,
            generation INTEGER NOT NULL,
            speech_sequence INTEGER NOT NULL,
            current_input_id UUID,
            phase VARCHAR(32) NOT NULL,
            candidates JSON NOT NULL,
            selected JSON,
            confirmation_id UUID,
            location JSON NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
            PRIMARY KEY (session_id),
            FOREIGN KEY(session_id) REFERENCES voice_sessions (id)
        )
    """)
    op.execute("""
        CREATE TABLE voice_agent_inputs (
            id UUID NOT NULL,
            session_id UUID NOT NULL,
            generation INTEGER NOT NULL,
            sequence INTEGER,
            kind VARCHAR(12) NOT NULL,
            payload JSON NOT NULL,
            status VARCHAR(16) NOT NULL,
            model VARCHAR(128),
            prompt_version VARCHAR(32) NOT NULL,
            error_code VARCHAR(40),
            created_at TIMESTAMP WITH TIME ZONE NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(session_id) REFERENCES voice_sessions (id)
        )
    """)
    op.execute('CREATE INDEX ix_voice_agent_inputs_session_id ON voice_agent_inputs (session_id)')
    op.execute("""
        CREATE TABLE voice_agent_responses (
            id UUID NOT NULL,
            session_id UUID NOT NULL,
            input_id UUID NOT NULL,
            revision INTEGER NOT NULL,
            generation INTEGER NOT NULL,
            result JSON NOT NULL,
            delivered BOOLEAN NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            UNIQUE (session_id, revision),
            FOREIGN KEY(session_id) REFERENCES voice_sessions (id),
            UNIQUE (input_id),
            FOREIGN KEY(input_id) REFERENCES voice_agent_inputs (id)
        )
    """)
    op.execute("""
        CREATE TABLE voice_handoffs (
            id UUID NOT NULL,
            session_id UUID NOT NULL,
            input_id UUID NOT NULL,
            generation INTEGER NOT NULL,
            payload JSON NOT NULL,
            active BOOLEAN NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(session_id) REFERENCES voice_sessions (id),
            UNIQUE (input_id),
            FOREIGN KEY(input_id) REFERENCES voice_agent_inputs (id)
        )
    """)
    op.execute('CREATE INDEX ix_voice_handoffs_session_id ON voice_handoffs (session_id)')
    op.execute("""
        CREATE TABLE ride_memories (
            id UUID NOT NULL,
            user_id UUID NOT NULL,
            kind VARCHAR(16) NOT NULL,
            label VARCHAR(180) NOT NULL,
            place JSON NOT NULL,
            source_id UUID NOT NULL,
            evidence INTEGER NOT NULL,
            contradictions INTEGER NOT NULL,
            confidence DOUBLE PRECISION NOT NULL,
            text TEXT NOT NULL,
            embedding VECTOR(1536),
            embedding_model VARCHAR(128),
            confirmed_at TIMESTAMP WITH TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            UNIQUE (source_id, kind, label),
            FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY(source_id) REFERENCES voice_agent_inputs (id)
        )
    """)
    op.execute('CREATE INDEX ix_ride_memories_user_id ON ride_memories (user_id)')
    op.execute("""
        CREATE TABLE ride_learning_jobs (
            id UUID NOT NULL,
            source_id UUID NOT NULL,
            user_id UUID NOT NULL,
            payload JSON NOT NULL,
            status VARCHAR(16) NOT NULL,
            attempts INTEGER NOT NULL,
            owner UUID,
            available_at TIMESTAMP WITH TIME ZONE NOT NULL,
            lease_until TIMESTAMP WITH TIME ZONE,
            error_code VARCHAR(40),
            PRIMARY KEY (id),
            UNIQUE (source_id),
            FOREIGN KEY(source_id) REFERENCES voice_agent_inputs (id),
            FOREIGN KEY(user_id) REFERENCES users (id)
        )
    """)
    op.execute('CREATE INDEX ride_learning_pending ON ride_learning_jobs (status, available_at)')


def downgrade():
    op.drop_table("ride_learning_jobs")
    op.drop_table("ride_memories")
    op.drop_table("voice_handoffs")
    op.drop_table("voice_agent_responses")
    op.drop_table("voice_agent_inputs")
    op.drop_table("voice_conversations")
