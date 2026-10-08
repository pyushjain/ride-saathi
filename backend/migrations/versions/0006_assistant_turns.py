"""Assistant synthesis outcomes and shared TTS rate-limit counters."""
import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def replace_checks(assistant):
    # Migration 0004 used unnamed checks: discover only the three affected checks.
    checks = sa.inspect(op.get_bind()).get_check_constraints('voice_turns')
    for check in checks:
        sql = check['sqltext']
        if ('state' in sql and ('CAPTURING' in sql or 'ended_at' in sql)) or ('audio_status' in sql and 'PENDING' in sql):
            op.drop_constraint(check['name'], 'voice_turns', type_='check')
    states = "'CAPTURING','WAITING_FOR_FINAL_TRANSCRIPT','FINALIZED','FAILED','CANCELLED'"
    active = "'CAPTURING'"
    statuses = "'PENDING','UPLOADED','FAILED'"
    if assistant:
        states += ",'SYNTHESIZING','SPEAKING'"
        active += ",'SYNTHESIZING','SPEAKING'"
        statuses += ",'SKIPPED'"
    op.create_check_constraint('voice_turn_state_ck', 'voice_turns', f'state IN ({states})')
    op.create_check_constraint('voice_turn_end_ck', 'voice_turns', f'state IN ({active}) OR ended_at IS NOT NULL')
    op.create_check_constraint('voice_turn_audio_ck', 'voice_turns', f'audio_status IN ({statuses})')


def upgrade():
    op.alter_column('voice_turns', 'stt_provider', nullable=True)
    for name, kind in [('response_id', sa.Uuid()), ('generation', sa.Integer()), ('tts_provider', sa.String(32)),
                       ('tts_voice', sa.String(100)), ('tts_style', sa.String(32)), ('tts_rate', sa.Integer())]:
        op.add_column('voice_turns', sa.Column(name, kind, nullable=True))
    op.create_foreign_key('voice_turn_response_fk', 'voice_turns', 'voice_agent_responses', ['response_id'], ['id'])
    op.create_unique_constraint('voice_turn_response_uq', 'voice_turns', ['response_id'])
    replace_checks(True)
    op.create_table('voice_tts_limits', sa.Column('scope', sa.String(80), primary_key=True),
                    sa.Column('window', sa.BigInteger(), nullable=False), sa.Column('count', sa.Integer(), nullable=False))


def downgrade():
    # Downgrade is safe only before assistant history exists; never silently delete recordings.
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM voice_turns WHERE speaker = 'ASSISTANT' LIMIT 1")).first():
        raise RuntimeError('Cannot downgrade while assistant turn history exists')
    op.drop_table('voice_tts_limits')
    replace_checks(False)
    op.drop_constraint('voice_turn_response_fk', 'voice_turns', type_='foreignkey')
    op.drop_constraint('voice_turn_response_uq', 'voice_turns', type_='unique')
    for name in ('response_id', 'generation', 'tts_provider', 'tts_voice', 'tts_style', 'tts_rate'):
        op.drop_column('voice_turns', name)
    op.alter_column('voice_turns', 'stt_provider', nullable=False)
