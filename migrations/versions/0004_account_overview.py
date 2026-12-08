"""Account preferences, active sessions, favourites and deployment version history.

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

USER_COLUMNS = (
    ('language', sa.String(length=8)),
    ('start_page', sa.String(length=32)),
    ('table_density', sa.String(length=16)),
)


def upgrade():
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    existing = {column['name'] for column in inspector.get_columns('users')}
    missing = [(name, type_) for name, type_ in USER_COLUMNS if name not in existing]
    if missing:
        with op.batch_alter_table('users') as batch_op:
            for name, type_ in missing:
                batch_op.add_column(sa.Column(name, type_, nullable=True))

    if 'user_sessions' not in tables:
        op.create_table(
            'user_sessions',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('token_hash', sa.String(length=64), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('last_seen_at', sa.DateTime(), nullable=False),
            sa.Column('ip_address', sa.String(length=64), nullable=True),
            sa.Column('user_agent', sa.String(length=255), nullable=True),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('token_hash', name='uq_user_sessions_token_hash'),
        )
        op.create_index('ix_user_sessions_user_id', 'user_sessions', ['user_id'])

    if 'user_favorites' not in tables:
        op.create_table(
            'user_favorites',
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('application_id', sa.Integer(), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['application_id'], ['application.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('user_id', 'application_id'),
        )

    if 'deployment_version_events' not in tables:
        op.create_table(
            'deployment_version_events',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('deployment_id', sa.Integer(), nullable=False),
            sa.Column('application_id', sa.Integer(), nullable=False),
            sa.Column('deployment_type', sa.String(length=50), nullable=False),
            sa.Column('version', sa.String(length=64), nullable=False),
            sa.Column('observed_at', sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(['deployment_id'], ['application_deployments.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['application_id'], ['application.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_deployment_version_events_application_id', 'deployment_version_events', ['application_id'])


def downgrade():
    op.drop_index('ix_deployment_version_events_application_id', table_name='deployment_version_events')
    op.drop_table('deployment_version_events')
    op.drop_table('user_favorites')
    op.drop_index('ix_user_sessions_user_id', table_name='user_sessions')
    op.drop_table('user_sessions')
    with op.batch_alter_table('users') as batch_op:
        for name, _ in reversed(USER_COLUMNS):
            batch_op.drop_column(name)
