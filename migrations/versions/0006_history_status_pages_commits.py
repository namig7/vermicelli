"""Deployment check history, public project status pages, commit SHAs on versions, update feed marker.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def _columns(inspector, table):
    return {column['name'] for column in inspector.get_columns(table)}


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if 'deployment_checks' not in inspector.get_table_names():
        op.create_table(
            'deployment_checks',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('deployment_id', sa.Integer(), nullable=False),
            sa.Column('checked_at', sa.DateTime(), nullable=False),
            sa.Column('health_status', sa.String(length=50), nullable=False),
            sa.Column('version', sa.String(length=64), nullable=True),
            sa.ForeignKeyConstraint(['deployment_id'], ['application_deployments.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_deployment_checks_deployment_time', 'deployment_checks', ['deployment_id', 'checked_at'])
    if 'commit_sha' not in _columns(inspector, 'version'):
        with op.batch_alter_table('version') as batch_op:
            batch_op.add_column(sa.Column('commit_sha', sa.String(length=64), nullable=True))
    if 'status_token' not in _columns(inspector, 'project'):
        with op.batch_alter_table('project') as batch_op:
            batch_op.add_column(sa.Column('status_token', sa.String(length=64), nullable=True))
            batch_op.create_unique_constraint('uq_project_status_token', ['status_token'])
    if 'feed_seen_at' not in _columns(inspector, 'users'):
        with op.batch_alter_table('users') as batch_op:
            batch_op.add_column(sa.Column('feed_seen_at', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('feed_seen_at')
    with op.batch_alter_table('project') as batch_op:
        batch_op.drop_constraint('uq_project_status_token', type_='unique')
        batch_op.drop_column('status_token')
    with op.batch_alter_table('version') as batch_op:
        batch_op.drop_column('commit_sha')
    op.drop_index('ix_deployment_checks_deployment_time', table_name='deployment_checks')
    op.drop_table('deployment_checks')
