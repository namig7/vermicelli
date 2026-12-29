"""Why a deployment check failed, kept with the check: the deployment only remembers the last one.

Revision ID: 0024
Revises: 0023
"""
from alembic import op
import sqlalchemy as sa

revision = '0024'
down_revision = '0023'
branch_labels = None
depends_on = None


def upgrade():
    columns = [column['name'] for column in sa.inspect(op.get_bind()).get_columns('deployment_checks')]
    if 'error' not in columns:
        op.add_column('deployment_checks', sa.Column('error', sa.String(length=255), nullable=True))


def downgrade():
    with op.batch_alter_table('deployment_checks') as batch:
        batch.drop_column('error')
