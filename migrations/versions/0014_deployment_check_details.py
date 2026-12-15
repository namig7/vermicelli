"""Deployment checks keep how long the deployment took to answer and why a check failed.

Revision ID: 0014
Revises: 0013
"""
from alembic import op
import sqlalchemy as sa

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def _columns(table):
    return {column['name'] for column in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade():
    existing = _columns('application_deployments')
    with op.batch_alter_table('application_deployments') as batch:
        if 'response_ms' not in existing:
            batch.add_column(sa.Column('response_ms', sa.Integer(), nullable=True))
        if 'last_error' not in existing:
            batch.add_column(sa.Column('last_error', sa.String(length=255), nullable=True))
    if 'response_ms' not in _columns('deployment_checks'):
        with op.batch_alter_table('deployment_checks') as batch:
            batch.add_column(sa.Column('response_ms', sa.Integer(), nullable=True))


def downgrade():
    with op.batch_alter_table('deployment_checks') as batch:
        batch.drop_column('response_ms')
    with op.batch_alter_table('application_deployments') as batch:
        batch.drop_column('last_error')
        batch.drop_column('response_ms')
