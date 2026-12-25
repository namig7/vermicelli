"""Checks keep the commit a deployment reported; a release keeps whether that commit was confirmed.

Revision ID: 0018
Revises: 0017
"""
from alembic import op
import sqlalchemy as sa

revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None


def _columns(table):
    return {column['name'] for column in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade():
    if 'commit_sha' not in _columns('deployment_checks'):
        with op.batch_alter_table('deployment_checks') as batch:
            batch.add_column(sa.Column('commit_sha', sa.String(length=64), nullable=True))
    if 'verified_commit' not in _columns('version'):
        with op.batch_alter_table('version') as batch:
            batch.add_column(sa.Column('verified_commit', sa.Boolean(), nullable=True))


def downgrade():
    with op.batch_alter_table('version') as batch:
        batch.drop_column('verified_commit')
    with op.batch_alter_table('deployment_checks') as batch:
        batch.drop_column('commit_sha')
