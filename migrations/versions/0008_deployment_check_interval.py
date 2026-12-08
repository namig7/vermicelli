"""Each deployment may have its own check interval; empty means the instance default.

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if 'application_deployments' not in inspector.get_table_names():
        return
    columns = {column['name'] for column in inspector.get_columns('application_deployments')}
    if 'check_interval' not in columns:
        with op.batch_alter_table('application_deployments') as batch_op:
            batch_op.add_column(sa.Column('check_interval', sa.Integer(), nullable=True))


def downgrade():
    with op.batch_alter_table('application_deployments') as batch_op:
        batch_op.drop_column('check_interval')
